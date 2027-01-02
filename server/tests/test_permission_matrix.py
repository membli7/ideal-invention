"""Require explicit access expectations for every URL, including nested routes."""

from collections.abc import Iterable, Iterator
from typing import Literal, NamedTuple
from uuid import uuid4

from django.test import Client, SimpleTestCase, override_settings
from django.urls import URLPattern, URLResolver, get_resolver, include, path, resolve

from accounts import android_web, web
from accounts.sms import MemorySmsProvider
from catalog.change_web import archive_product, edit_product
from catalog.photo_web import product_photo
from catalog.preview_web import confirm_products, preview_products
from catalog.web import products
from config.urls import health
from customers.web import customers
from ledger import web as ledger_web
from purchases import post_web
from purchases.web import deliveries, history, stock, suppliers
from sales import web as sales_web
from shops.web import audit_history, memberships, shops


class Endpoint(NamedTuple):
    route: str
    view: object
    methods: Literal["GET", "POST", "GET, POST"]
    anonymous: int = 401

    @property
    def url(self) -> str:
        return "/" + self.route.replace("<uuid:product_id>", str(uuid4())).replace(
            "<uuid:device_id>", str(uuid4())
        ).replace("<uuid:shop_id>", str(uuid4())).replace(
            "<uuid:sale_id>", str(uuid4())
        )


# Public OTP routes must validate the empty request, never issue credentials.
# Device and session ownership is account-wide. The database-backed account
# tests exercise valid credentials, foreign devices and revoked credentials.
MATRIX = (
    Endpoint("health", health, "GET", 200),
    Endpoint("shops", shops, "GET, POST"),
    Endpoint("shops/<uuid:shop_id>/memberships", memberships, "GET, POST"),
    Endpoint("shops/<uuid:shop_id>/audit", audit_history, "GET"),
    Endpoint("shops/<uuid:shop_id>/products/import/preview", preview_products, "POST"),
    Endpoint("shops/<uuid:shop_id>/products/import/confirm", confirm_products, "POST"),
    Endpoint("shops/<uuid:shop_id>/products", products, "GET, POST"),
    Endpoint("shops/<uuid:shop_id>/suppliers", suppliers, "GET, POST"),
    Endpoint("shops/<uuid:shop_id>/purchases", post_web.purchases, "POST"),
    Endpoint("shops/<uuid:shop_id>/delivery-assignments", post_web.assignments, "POST"),
    Endpoint("shops/<uuid:shop_id>/receipts-of-stock", post_web.receipts, "POST"),
    Endpoint("shops/<uuid:shop_id>/receipt-reversals", post_web.reversals, "POST"),
    Endpoint("shops/<uuid:shop_id>/adjustments", post_web.adjustments, "POST"),
    Endpoint("shops/<uuid:shop_id>/deliveries", deliveries, "GET"),
    Endpoint("shops/<uuid:shop_id>/purchase-history", history, "GET"),
    Endpoint("shops/<uuid:shop_id>/stock", stock, "GET"),
    Endpoint("shops/<uuid:shop_id>/opening-balances", ledger_web.openings, "GET, POST"),
    Endpoint("shops/<uuid:shop_id>/opening-reversals", ledger_web.reversals, "POST"),
    Endpoint("shops/<uuid:shop_id>/customers", customers, "GET, POST"),
    Endpoint("shops/<uuid:shop_id>/sales/amount", sales_web.amount, "POST"),
    Endpoint("shops/<uuid:shop_id>/sales/items", sales_web.items, "POST"),
    Endpoint("shops/<uuid:shop_id>/sales/returns", sales_web.returns, "POST"),
    Endpoint(
        "shops/<uuid:shop_id>/sales/receipts/<uuid:sale_id>/return-preview/<uuid:product_id>",
        sales_web.return_preview,
        "GET",
    ),
    Endpoint(
        "shops/<uuid:shop_id>/sales/receipts/<uuid:sale_id>",
        sales_web.read_receipt,
        "GET",
    ),
    Endpoint(
        "shops/<uuid:shop_id>/products/<uuid:product_id>/photo",
        product_photo,
        "GET, POST",
    ),
    Endpoint(
        "shops/<uuid:shop_id>/products/<uuid:product_id>/edit", edit_product, "POST"
    ),
    Endpoint(
        "shops/<uuid:shop_id>/products/<uuid:product_id>/archive",
        archive_product,
        "POST",
    ),
    Endpoint("auth/csrf", web.csrf_cookie, "GET", 204),
    Endpoint("auth/otp/request", web.otp_request, "POST", 400),
    Endpoint("auth/otp/verify", web.otp_verify, "POST", 400),
    Endpoint("auth/android/verify", android_web.verify, "POST", 400),
    Endpoint("auth/android/refresh", android_web.refresh, "POST"),
    Endpoint("auth/android/logout", android_web.logout, "POST"),
    Endpoint("auth/logout", web.sign_out, "POST"),
    Endpoint("auth/devices", web.own_devices, "GET"),
    Endpoint("auth/devices/<uuid:device_id>/revoke", web.revoke_own_device, "POST"),
)


def routes(
    patterns: Iterable[URLPattern | URLResolver], prefix: str = ""
) -> Iterator[tuple[str, object]]:
    for pattern in patterns:
        route = prefix + str(pattern.pattern)
        if isinstance(pattern, URLResolver):
            yield from routes(pattern.url_patterns, route)
        else:
            yield route, pattern.callback


class PermissionMatrixTests(SimpleTestCase):
    def test_nested_alias_needs_its_own_entry(self) -> None:
        alias = path("nested/", include([path("alias", health)]))
        self.assertCountEqual(routes([alias]), [("nested/alias", health)])

    def test_every_route_has_one_matrix_entry(self) -> None:
        self.assertCountEqual(
            routes(get_resolver().url_patterns),
            [(entry.route, entry.view) for entry in MATRIX],
        )

    def test_anonymous_access_and_disallowed_methods(self) -> None:
        sms = MemorySmsProvider()
        self.enterContext(override_settings(LOGIN_SMS_PROVIDER=sms))
        for entry in MATRIX:
            url = entry.url
            with self.subTest(route=entry.route):
                self.assertIs(resolve(url).func, entry.view)
                browser = Client(enforce_csrf_checks=True)
                browser.get("/auth/csrf", secure=True)
                for method in (
                    "GET",
                    "HEAD",
                    "POST",
                    "PUT",
                    "PATCH",
                    "DELETE",
                    "OPTIONS",
                    "TRACE",
                ):
                    with self.subTest(method=method):
                        response = browser.generic(
                            method,
                            url,
                            data="{}" if method == "POST" else "",
                            content_type="application/json",
                            secure=True,
                            HTTP_ORIGIN="https://testserver",
                            HTTP_X_CSRFTOKEN=browser.cookies["csrftoken"].value,
                        )
                        if method in entry.methods.split(", "):
                            self.assertEqual(response.status_code, entry.anonymous)
                        else:
                            self.assertEqual(response.status_code, 405)
                            self.assertEqual(response["Allow"], entry.methods)
        self.assertFalse(sms.messages)

    def test_writes_require_csrf_even_before_authentication(self) -> None:
        for entry in MATRIX:
            if "POST" in entry.methods.split(", "):
                with self.subTest(route=entry.route):
                    response = Client(enforce_csrf_checks=True).post(
                        entry.url,
                        {},
                        content_type="application/json",
                        secure=True,
                        HTTP_ORIGIN="https://testserver",
                    )
                    self.assertEqual(response.status_code, 403)
