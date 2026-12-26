import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = (("shops", "0001_initial"),)

    operations = (
        migrations.CreateModel(
            name="AuditEvent",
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
                ("action", models.CharField(max_length=32)),
                ("reason", models.CharField(max_length=32)),
                ("occurred_at", models.DateTimeField(auto_now_add=True)),
                (
                    "membership",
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
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "action__in",
                                (
                                    "VIEW_SHOP",
                                    "RECORD_SALE",
                                    "RECEIVE_STOCK",
                                    "VIEW_COST",
                                    "VIEW_PROFIT",
                                    "EXPORT",
                                    "MANAGE_STAFF",
                                    "VIEW_AUDIT",
                                ),
                            ),
                            ("reason", "ROLE_DENIED"),
                        ),
                        name="audit_valid_action_reason",
                    )
                ],
            },
        ),
        migrations.RunSQL(
            sql="""
                ALTER TABLE audit_auditevent ENABLE ROW LEVEL SECURITY;
                ALTER TABLE audit_auditevent FORCE ROW LEVEL SECURITY;
                CREATE POLICY shop_owner_history ON audit_auditevent
                FOR SELECT TO shop_app USING (
                    shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND EXISTS (
                        SELECT 1 FROM shops_membership m
                        WHERE m.shop_id = audit_auditevent.shop_id
                        AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                        AND m.is_active AND m.role = 'owner'
                    )
                );
                CREATE POLICY own_role_denial ON audit_auditevent
                FOR INSERT TO shop_app WITH CHECK (
                    shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND reason = 'ROLE_DENIED'
                    AND action IN ('VIEW_COST', 'VIEW_PROFIT', 'EXPORT', 'MANAGE_STAFF', 'VIEW_AUDIT')
                    AND EXISTS (
                        SELECT 1 FROM shops_membership m
                        WHERE m.id = audit_auditevent.membership_id
                        AND m.shop_id = audit_auditevent.shop_id
                        AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                        AND m.is_active AND m.role = 'attendant'
                    )
                );
                GRANT SELECT, INSERT ON audit_auditevent TO shop_app;
            """,
            reverse_sql="""
                REVOKE SELECT, INSERT ON audit_auditevent FROM shop_app;
                DROP POLICY own_role_denial ON audit_auditevent;
                DROP POLICY shop_owner_history ON audit_auditevent;
            """,
        ),
    )
