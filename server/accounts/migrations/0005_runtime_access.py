"""Allow the existing login flow without schema ownership or tenant grants."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = (
        ("accounts", "0004_android_grants"),
        ("sessions", "0001_initial"),
    )
    operations = (
        migrations.RunSQL(
            sql="""
                GRANT SELECT, INSERT, UPDATE (last_login) ON accounts_user TO shop_app;
                GRANT SELECT, INSERT, UPDATE (sends, checks) ON accounts_loginbudget TO shop_app;
                GRANT SELECT, INSERT, UPDATE (code_hash, attempts) ON accounts_loginchallenge TO shop_app;
                GRANT SELECT, INSERT, UPDATE (revoked_at) ON accounts_device TO shop_app;
                GRANT SELECT, INSERT, UPDATE (rotated_at) ON accounts_androidgrant TO shop_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON django_session TO shop_app;
            """,
            reverse_sql="""
                REVOKE SELECT, INSERT, UPDATE (last_login) ON accounts_user FROM shop_app;
                REVOKE SELECT, INSERT, UPDATE (sends, checks) ON accounts_loginbudget FROM shop_app;
                REVOKE SELECT, INSERT, UPDATE (code_hash, attempts) ON accounts_loginchallenge FROM shop_app;
                REVOKE SELECT, INSERT, UPDATE (revoked_at) ON accounts_device FROM shop_app;
                REVOKE SELECT, INSERT, UPDATE (rotated_at) ON accounts_androidgrant FROM shop_app;
                REVOKE SELECT, INSERT, UPDATE, DELETE ON django_session FROM shop_app;
            """,
        ),
    )
