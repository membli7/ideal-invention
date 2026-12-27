import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (
        ("audit", "0007_product_changes"),
        ("catalog", "0002_creation"),
        ("shops", "0004_staffchange"),
    )

    operations = (
        migrations.AddField(
            model_name="product",
            name="version",
            field=models.PositiveBigIntegerField(default=1),
        ),
        migrations.CreateModel(
            name="ProductChange",
            fields=[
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
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("request_id", models.UUIDField()),
                ("product_id", models.UUIDField()),
                ("base_version", models.PositiveBigIntegerField()),
                ("archive", models.BooleanField()),
                (
                    "actor",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        to="shops.membership",
                    ),
                ),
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
                        fields=("actor", "request_id"), name="catalog_change_once"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("base_version__range", (1, 9007199254740990))
                        ),
                        name="catalog_change_version",
                    ),
                ],
            },
        ),
        migrations.RunSQL(
            sql="""
                ALTER TABLE catalog_productchange ENABLE ROW LEVEL SECURITY;
                ALTER TABLE catalog_productchange FORCE ROW LEVEL SECURITY;
                CREATE POLICY own_product_changes ON catalog_productchange
                FOR ALL TO shop_app USING (
                    shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND EXISTS (
                        SELECT 1 FROM public.shops_membership m
                        WHERE m.id = catalog_productchange.actor_id
                        AND m.shop_id = catalog_productchange.shop_id
                        AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                        AND m.role = 'owner' AND m.is_active
                    )
                );
                CREATE POLICY initial_product_version ON catalog_product AS RESTRICTIVE
                FOR INSERT TO shop_app WITH CHECK (version = 1);

                CREATE POLICY product_change_read ON catalog_product
                FOR SELECT TO CURRENT_USER USING (
                    pg_trigger_depth() = 1
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                );
                CREATE POLICY product_change_apply ON catalog_product
                FOR UPDATE TO CURRENT_USER USING (
                    pg_trigger_depth() = 1 AND NOT is_archived
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                ) WITH CHECK (
                    pg_trigger_depth() = 1
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                );
                CREATE POLICY product_change_history ON audit_auditevent
                FOR INSERT TO CURRENT_USER WITH CHECK (
                    pg_trigger_depth() = 1 AND action = 'MANAGE_PRODUCTS'
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND reason IN ('EDITED', 'ARCHIVED')
                );

                CREATE FUNCTION public.apply_product_change() RETURNS trigger
                LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
                AS $body$
                BEGIN
                    UPDATE public.catalog_product p SET
                        name_en = NEW.name_en, name_sw = NEW.name_sw, unit = NEW.unit,
                        barcode = NEW.barcode, sell_price_cents = NEW.sell_price_cents,
                        reorder_level = NEW.reorder_level, is_archived = NEW.archive,
                        version = p.version + 1
                    WHERE p.shop_id = NEW.shop_id AND p.id = NEW.product_id
                        AND p.version = NEW.base_version AND NOT p.is_archived
                        AND (NOT NEW.archive OR
                            (p.name_en, p.name_sw, p.unit, p.barcode,
                             p.sell_price_cents, p.reorder_level) IS NOT DISTINCT FROM
                            (NEW.name_en, NEW.name_sw, NEW.unit, NEW.barcode,
                             NEW.sell_price_cents, NEW.reorder_level));
                    IF NOT FOUND THEN
                        RAISE EXCEPTION 'Product change conflict'
                        USING ERRCODE = '23514', CONSTRAINT = 'catalog_current_version';
                    END IF;
                    INSERT INTO public.audit_auditevent
                        (id, shop_id, membership_id, subject_id, action, reason, occurred_at)
                    VALUES (gen_random_uuid(), NEW.shop_id, NEW.actor_id, NEW.product_id,
                            'MANAGE_PRODUCTS', CASE WHEN NEW.archive THEN 'ARCHIVED'
                            ELSE 'EDITED' END, statement_timestamp());
                    RETURN NEW;
                END
                $body$;
                REVOKE ALL ON FUNCTION public.apply_product_change() FROM PUBLIC;
                CREATE TRIGGER apply_product_change AFTER INSERT ON catalog_productchange
                FOR EACH ROW EXECUTE FUNCTION public.apply_product_change();
                GRANT SELECT, INSERT ON catalog_productchange TO shop_app;
            """,
            reverse_sql="""
                REVOKE SELECT, INSERT ON catalog_productchange FROM shop_app;
                DROP TRIGGER apply_product_change ON catalog_productchange;
                DROP FUNCTION public.apply_product_change();
                DROP POLICY product_change_history ON audit_auditevent;
                DROP POLICY product_change_apply ON catalog_product;
                DROP POLICY product_change_read ON catalog_product;
                DROP POLICY initial_product_version ON catalog_product;
                DROP POLICY own_product_changes ON catalog_productchange;
            """,
        ),
    )
