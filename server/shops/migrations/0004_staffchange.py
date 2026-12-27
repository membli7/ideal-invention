import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (
        ("shops", "0003_staff_reads"),
        ("audit", "0003_staff_events"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    )

    operations = (
        migrations.CreateModel(
            name="StaffChange",
            fields=[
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
                ("active", models.BooleanField()),
                (
                    "actor",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="shops.membership",
                    ),
                ),
                (
                    "shop",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, to="shops.shop"
                    ),
                ),
                (
                    "target",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="shops.membership",
                    ),
                ),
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
                        fields=("actor", "request_id"), name="shops_staff_once"
                    )
                ],
            },
        ),
        migrations.RunSQL(
            sql="""
                ALTER TABLE shops_staffchange ENABLE ROW LEVEL SECURITY;
                ALTER TABLE shops_staffchange FORCE ROW LEVEL SECURITY;
                CREATE POLICY own_staff_requests ON shops_staffchange
                FOR ALL TO shop_app USING (
                    current_setting('shop.staff', true) = 'on'
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND EXISTS (
                        SELECT 1 FROM shops_membership m
                        WHERE m.shop_id = shops_staffchange.shop_id
                        AND m.id = shops_staffchange.actor_id
                        AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                        AND m.user_id <> shops_staffchange.user_id
                        AND m.is_active AND m.role = 'owner'
                    )
                );
                CREATE POLICY staff_target_read ON shops_membership
                FOR SELECT TO CURRENT_USER USING (
                    pg_trigger_depth() = 1 AND role = 'attendant'
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                );
                CREATE POLICY staff_target_update ON shops_membership
                FOR UPDATE TO CURRENT_USER USING (
                    pg_trigger_depth() = 1 AND role = 'attendant'
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                );
                CREATE POLICY staff_target_insert ON shops_membership
                FOR INSERT TO CURRENT_USER WITH CHECK (
                    pg_trigger_depth() = 1 AND role = 'attendant' AND is_active
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                );
                CREATE POLICY staff_history ON audit_auditevent
                FOR INSERT TO CURRENT_USER WITH CHECK (
                    pg_trigger_depth() = 1 AND action = 'MANAGE_STAFF'
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND reason IN ('GRANTED', 'REVOKED')
                );

                CREATE FUNCTION public.apply_staff_change() RETURNS trigger
                LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
                AS $body$
                BEGIN
                    IF NEW.active AND NOT EXISTS (
                        SELECT 1 FROM public.accounts_user WHERE id = NEW.user_id AND is_active
                    ) THEN
                        RAISE EXCEPTION 'Inactive account' USING ERRCODE = '42501';
                    END IF;
                    UPDATE public.shops_membership SET is_active = NEW.active
                    WHERE id = NEW.target_id AND shop_id = NEW.shop_id
                        AND user_id = NEW.user_id AND role = 'attendant'
                        AND is_active <> NEW.active;
                    IF NOT FOUND THEN
                        IF NOT NEW.active THEN
                            RAISE EXCEPTION 'No active attendant' USING ERRCODE = '42501';
                        END IF;
                        INSERT INTO public.shops_membership (id, shop_id, user_id, role, is_active)
                        VALUES (NEW.target_id, NEW.shop_id, NEW.user_id, 'attendant', true);
                    END IF;
                    INSERT INTO public.audit_auditevent
                        (id, shop_id, membership_id, subject_id, action, reason, occurred_at)
                    VALUES (gen_random_uuid(), NEW.shop_id, NEW.actor_id, NEW.target_id,
                            'MANAGE_STAFF', CASE WHEN NEW.active THEN 'GRANTED' ELSE 'REVOKED' END,
                            statement_timestamp());
                    RETURN NEW;
                END
                $body$;
                REVOKE ALL ON FUNCTION public.apply_staff_change() FROM PUBLIC;
                CREATE TRIGGER apply_staff_change AFTER INSERT ON shops_staffchange
                FOR EACH ROW EXECUTE FUNCTION public.apply_staff_change();
                GRANT SELECT, INSERT ON shops_staffchange TO shop_app;
            """,
            reverse_sql="""
                REVOKE SELECT, INSERT ON shops_staffchange FROM shop_app;
                DROP TRIGGER apply_staff_change ON shops_staffchange;
                DROP FUNCTION public.apply_staff_change();
                DROP POLICY staff_history ON audit_auditevent;
                DROP POLICY staff_target_insert ON shops_membership;
                DROP POLICY staff_target_update ON shops_membership;
                DROP POLICY staff_target_read ON shops_membership;
                DROP POLICY own_staff_requests ON shops_staffchange;
            """,
        ),
    )
