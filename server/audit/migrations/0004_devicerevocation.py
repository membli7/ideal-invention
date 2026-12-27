from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (
        ("audit", "0003_staff_events"),
        ("accounts", "0005_runtime_access"),
    )

    operations = (
        migrations.CreateModel(
            name="DeviceRevocation",
            fields=[
                ("device_id", models.UUIDField(primary_key=True, serialize=False)),
                ("account_id", models.UUIDField()),
                ("occurred_at", models.DateTimeField()),
                ("reason", models.CharField(max_length=32)),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("reason", "DEVICE_REVOKED")),
                        name="audit_revocation_code",
                    )
                ],
            },
        ),
        migrations.RunSQL(
            sql="""
                ALTER TABLE audit_devicerevocation ENABLE ROW LEVEL SECURITY;
                ALTER TABLE audit_devicerevocation FORCE ROW LEVEL SECURITY;
                REVOKE ALL ON audit_devicerevocation FROM PUBLIC, shop_app;
                CREATE POLICY read_device_history ON audit_devicerevocation
                FOR SELECT TO CURRENT_USER USING (true);
                CREATE POLICY record_revocation ON audit_devicerevocation
                FOR INSERT TO CURRENT_USER WITH CHECK (pg_trigger_depth() = 1);

                CREATE FUNCTION public.record_device_revocation() RETURNS trigger
                LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
                AS $body$
                BEGIN
                    IF TG_OP = 'UPDATE' AND OLD.revoked_at IS NOT NULL THEN
                        IF NEW.revoked_at IS DISTINCT FROM OLD.revoked_at THEN
                            RAISE EXCEPTION 'Revocation is final' USING ERRCODE = '42501';
                        END IF;
                        RETURN NEW;
                    END IF;
                    IF NEW.revoked_at IS NOT NULL THEN
                        INSERT INTO public.audit_devicerevocation
                            (device_id, account_id, occurred_at, reason)
                        VALUES (NEW.id, NEW.user_id, NEW.revoked_at, 'DEVICE_REVOKED');
                    END IF;
                    RETURN NEW;
                END
                $body$;
                REVOKE ALL ON FUNCTION public.record_device_revocation() FROM PUBLIC;
                CREATE TRIGGER record_device_revocation
                AFTER INSERT OR UPDATE OF revoked_at ON accounts_device
                FOR EACH ROW EXECUTE FUNCTION public.record_device_revocation();
            """,
            reverse_sql="""
                DROP TRIGGER record_device_revocation ON accounts_device;
                DROP FUNCTION public.record_device_revocation();
                DROP POLICY record_revocation ON audit_devicerevocation;
                DROP POLICY read_device_history ON audit_devicerevocation;
            """,
        ),
    )
