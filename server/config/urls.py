from django.http import HttpRequest, JsonResponse
from django.urls import path
from django.views.decorators.http import require_GET

from accounts import android_web, web
from catalog.change_web import archive_product, edit_product
from catalog.photo_web import product_photo
from catalog.preview_web import confirm_products, preview_products
from catalog.web import products
from customers.web import customers
from ledger import web as ledger_web
from purchases import post_web
from purchases.web import deliveries, history, stock, suppliers
from sales import web as sales_web
from shops.web import audit_history, memberships, shops


@require_GET
def health(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("health", health),
    path("shops", shops),
    path("shops/<uuid:shop_id>/memberships", memberships),
    path("shops/<uuid:shop_id>/audit", audit_history),
    path("shops/<uuid:shop_id>/products/import/confirm", confirm_products),
    path("shops/<uuid:shop_id>/products", products),
    path("shops/<uuid:shop_id>/suppliers", suppliers),
    path("shops/<uuid:shop_id>/purchases", post_web.purchases),
    path("shops/<uuid:shop_id>/delivery-assignments", post_web.assignments),
    path("shops/<uuid:shop_id>/receipts-of-stock", post_web.receipts),
    path("shops/<uuid:shop_id>/receipt-reversals", post_web.reversals),
    path("shops/<uuid:shop_id>/adjustments", post_web.adjustments),
    path("shops/<uuid:shop_id>/deliveries", deliveries),
    path("shops/<uuid:shop_id>/purchase-history", history),
    path("shops/<uuid:shop_id>/stock", stock),
    path("shops/<uuid:shop_id>/opening-balances", ledger_web.openings),
    path("shops/<uuid:shop_id>/opening-reversals", ledger_web.reversals),
    path("shops/<uuid:shop_id>/customers", customers),
    path("shops/<uuid:shop_id>/sales/amount", sales_web.amount),
    path("shops/<uuid:shop_id>/sales/items", sales_web.items),
    path("shops/<uuid:shop_id>/sales/returns", sales_web.returns),
    path(
        "shops/<uuid:shop_id>/sales/receipts/<uuid:sale_id>/return-preview/<uuid:product_id>",
        sales_web.return_preview,
    ),
    path("shops/<uuid:shop_id>/sales/receipts/<uuid:sale_id>", sales_web.read_receipt),
    path("shops/<uuid:shop_id>/products/import/preview", preview_products),
    path("shops/<uuid:shop_id>/products/<uuid:product_id>/photo", product_photo),
    path("shops/<uuid:shop_id>/products/<uuid:product_id>/edit", edit_product),
    path("shops/<uuid:shop_id>/products/<uuid:product_id>/archive", archive_product),
    path("auth/csrf", web.csrf_cookie),
    path("auth/otp/request", web.otp_request),
    path("auth/otp/verify", web.otp_verify),
    path("auth/logout", web.sign_out),
    path("auth/android/verify", android_web.verify),
    path("auth/android/refresh", android_web.refresh),
    path("auth/android/logout", android_web.logout),
    path("auth/devices", web.own_devices),
    path("auth/devices/<uuid:device_id>/revoke", web.revoke_own_device),
]
