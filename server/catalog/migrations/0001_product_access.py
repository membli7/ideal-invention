from decimal import Decimal

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = (("shops", "0004_staffchange"),)

    operations = (
        migrations.CreateModel(
            name="Product",
            fields=[
                (
                    "id",
                    models.UUIDField(editable=False, primary_key=True, serialize=False),
                ),
                ("name_en", models.CharField(max_length=120)),
                ("name_sw", models.CharField(max_length=120)),
                ("unit", models.CharField(max_length=32)),
                (
                    "barcode",
                    models.CharField(
                        blank=True, db_collation="C", max_length=128, null=True
                    ),
                ),
                ("sell_price_cents", models.BigIntegerField()),
                ("reorder_level", models.DecimalField(decimal_places=3, max_digits=16)),
                ("is_archived", models.BooleanField(default=False)),
                (
                    "shop",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, to="shops.shop"
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("shop", "barcode"), name="catalog_shop_barcode"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("name_en__regex", "\\S"),
                            ("name_sw__regex", "\\S"),
                            ("unit__regex", "\\S"),
                        ),
                        name="catalog_has_labels",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("barcode__isnull", True),
                            ("barcode__regex", "^[!-~]+$"),
                            _connector="OR",
                        ),
                        name="catalog_barcode_format",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("sell_price_cents__range", (1, 9007199254740991))
                        ),
                        name="catalog_price_bounds",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "reorder_level__range",
                                (Decimal(0), Decimal("9007199254740.991")),
                            )
                        ),
                        name="catalog_reorder_bounds",
                    ),
                ],
            },
        ),
        migrations.RunSQL(
            sql="""
                ALTER TABLE catalog_product ENABLE ROW LEVEL SECURITY;
                ALTER TABLE catalog_product FORCE ROW LEVEL SECURITY;
                CREATE POLICY read_selected_products ON catalog_product
                FOR SELECT TO shop_app USING (
                    shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND EXISTS (
                        SELECT 1 FROM shops_membership m
                        WHERE m.shop_id = catalog_product.shop_id AND m.is_active
                        AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                        AND (NOT catalog_product.is_archived OR m.role = 'owner')
                    )
                );
                CREATE POLICY add_selected_product ON catalog_product
                FOR INSERT TO shop_app WITH CHECK (
                    shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND (SELECT public.is_selected_shop_owner())
                );
                GRANT SELECT, INSERT ON catalog_product TO shop_app;
            """,
            reverse_sql="""
                REVOKE SELECT, INSERT ON catalog_product FROM shop_app;
                DROP POLICY add_selected_product ON catalog_product;
                DROP POLICY read_selected_products ON catalog_product;
            """,
        ),
    )
