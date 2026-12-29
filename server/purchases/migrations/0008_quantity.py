from django.db import migrations


class Migration(migrations.Migration):
    dependencies = (("purchases", "0007_adjustments"),)
    operations = (
        migrations.RunSQL(
            sql="""
                -- Restrict this projection to the active attendant and selected shop.
                CREATE POLICY quantity_member ON shops_membership FOR SELECT TO CURRENT_USER USING (
                    role = 'attendant' AND is_active
                    AND user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                );
                CREATE POLICY quantity_product ON catalog_product FOR SELECT TO CURRENT_USER USING (
                    NOT is_archived AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND EXISTS (SELECT 1 FROM public.shops_membership m
                        WHERE m.shop_id = catalog_product.shop_id AND m.is_active AND m.role = 'attendant'
                        AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid)
                );
                CREATE POLICY quantity_stock ON purchases_stockmovement FOR SELECT TO CURRENT_USER USING (
                    shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND EXISTS (SELECT 1 FROM public.shops_membership m
                        WHERE m.shop_id = purchases_stockmovement.shop_id AND m.is_active AND m.role = 'attendant'
                        AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid)
                );
                CREATE FUNCTION public.attendant_quantity(product_key uuid) RETURNS numeric
                LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
                AS $body$
                    SELECT s.after_quantity FROM public.purchases_stockmovement s
                    JOIN public.catalog_product p ON p.id = s.product_id AND p.shop_id = s.shop_id
                    WHERE s.shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND s.product_id = product_key AND NOT p.is_archived
                    AND EXISTS (SELECT 1 FROM public.shops_membership m
                        WHERE m.shop_id = s.shop_id AND m.is_active AND m.role = 'attendant'
                        AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid)
                    ORDER BY s.sequence DESC LIMIT 1
                $body$;
                REVOKE ALL ON FUNCTION public.attendant_quantity(uuid) FROM PUBLIC;
                GRANT EXECUTE ON FUNCTION public.attendant_quantity(uuid) TO shop_app;
            """,
            reverse_sql="""
                DROP FUNCTION public.attendant_quantity(uuid);
                DROP POLICY quantity_stock ON purchases_stockmovement;
                DROP POLICY quantity_product ON catalog_product;
                DROP POLICY quantity_member ON shops_membership;
            """,
        ),
    )
