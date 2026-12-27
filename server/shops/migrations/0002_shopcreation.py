import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (
        ("shops", "0001_initial"),
        ("audit", "0002_shop_created"),
        ("accounts", "0005_runtime_access"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    )

    operations = (
        migrations.CreateModel(
            name="ShopCreation",
            fields=[
                (
                    "shop",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        primary_key=True,
                        serialize=False,
                        to="shops.shop",
                    ),
                ),
                ("request_id", models.UUIDField()),
                ("name", models.CharField(max_length=120)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("user", "request_id"), name="shops_creation_once"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("name__regex", "\\S")),
                        name="shops_creation_name",
                    ),
                ],
            },
        ),
        migrations.RunSQL(
            sql="""
                ALTER TABLE shops_shopcreation ENABLE ROW LEVEL SECURITY;
                ALTER TABLE shops_shopcreation FORCE ROW LEVEL SECURITY;
                CREATE POLICY creation_replay ON shops_shopcreation
                FOR SELECT TO shop_app USING (
                    current_setting('shop.shop_id', true) = ''
                    AND user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                );
                CREATE POLICY new_shop_request ON shops_shopcreation
                FOR INSERT TO shop_app WITH CHECK (
                    current_setting('shop.shop_id', true) = ''
                    AND user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                    AND EXISTS (
                        SELECT 1 FROM accounts_user u
                        WHERE u.id = shops_shopcreation.user_id AND u.is_active
                    )
                    AND (
                        NOT EXISTS (SELECT 1 FROM shops_membership)
                        OR EXISTS (SELECT 1 FROM shops_membership WHERE role = 'owner')
                    )
                );

                -- The migration role owns the trigger. Forced policies still apply.
                CREATE POLICY bootstrap_shop ON shops_shop FOR INSERT TO CURRENT_USER
                    WITH CHECK (pg_trigger_depth() = 1);
                CREATE POLICY bootstrap_owner ON shops_membership FOR INSERT TO CURRENT_USER
                    WITH CHECK (
                        pg_trigger_depth() = 1 AND role = 'owner' AND is_active
                        AND user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                    );
                CREATE POLICY bootstrap_history ON audit_auditevent FOR INSERT TO CURRENT_USER
                    WITH CHECK (
                        pg_trigger_depth() = 1 AND action = 'CREATE_SHOP' AND reason = 'CREATED'
                    );

                CREATE FUNCTION public.bootstrap_new_shop() RETURNS trigger
                LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
                AS $body$
                DECLARE
                    owner_id uuid := gen_random_uuid();
                BEGIN
                    INSERT INTO public.shops_shop (id, name) VALUES (NEW.shop_id, NEW.name);
                    INSERT INTO public.shops_membership (id, shop_id, user_id, role, is_active)
                    VALUES (owner_id, NEW.shop_id, NEW.user_id, 'owner', true);
                    INSERT INTO public.audit_auditevent
                        (id, shop_id, membership_id, action, reason, occurred_at)
                    VALUES (gen_random_uuid(), NEW.shop_id, owner_id,
                            'CREATE_SHOP', 'CREATED', statement_timestamp());
                    RETURN NEW;
                END
                $body$;
                REVOKE ALL ON FUNCTION public.bootstrap_new_shop() FROM PUBLIC;
                CREATE TRIGGER bootstrap_new_shop AFTER INSERT ON shops_shopcreation
                FOR EACH ROW EXECUTE FUNCTION public.bootstrap_new_shop();
                GRANT SELECT, INSERT ON shops_shopcreation TO shop_app;
            """,
            reverse_sql="""
                REVOKE SELECT, INSERT ON shops_shopcreation FROM shop_app;
                DROP TRIGGER bootstrap_new_shop ON shops_shopcreation;
                DROP FUNCTION public.bootstrap_new_shop();
                DROP POLICY bootstrap_history ON audit_auditevent;
                DROP POLICY bootstrap_owner ON shops_membership;
                DROP POLICY bootstrap_shop ON shops_shop;
                DROP POLICY new_shop_request ON shops_shopcreation;
                DROP POLICY creation_replay ON shops_shopcreation;
            """,
        ),
    )
