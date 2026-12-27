"""Allow owner reads only in explicit staff scope, without recursive RLS."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = (("shops", "0002_shopcreation"),)

    operations = (
        migrations.RunSQL(
            sql="""
                CREATE POLICY owner_lookup ON shops_membership
                FOR SELECT TO CURRENT_USER USING (
                    user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND is_active AND role = 'owner'
                );
                CREATE FUNCTION public.is_selected_shop_owner() RETURNS boolean
                LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
                AS $body$
                    SELECT EXISTS (
                        SELECT 1 FROM public.shops_membership m
                        WHERE m.shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                        AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                        AND m.role = 'owner' AND m.is_active
                    )
                $body$;
                REVOKE ALL ON FUNCTION public.is_selected_shop_owner() FROM PUBLIC;
                GRANT EXECUTE ON FUNCTION public.is_selected_shop_owner() TO shop_app;

                CREATE POLICY selected_staff ON shops_membership
                FOR SELECT TO shop_app USING (
                    current_setting('shop.staff', true) = 'on'
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND (SELECT public.is_selected_shop_owner())
                );
            """,
            reverse_sql="""
                DROP POLICY selected_staff ON shops_membership;
                DROP FUNCTION public.is_selected_shop_owner();
                DROP POLICY owner_lookup ON shops_membership;
            """,
        ),
    )
