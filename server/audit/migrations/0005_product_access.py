from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (
        ("audit", "0004_devicerevocation"),
        ("shops", "0004_staffchange"),
    )

    operations = (
        migrations.RemoveConstraint(
            model_name="auditevent",
            name="audit_valid_action_reason",
        ),
        migrations.AddConstraint(
            model_name="auditevent",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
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
                                "MANAGE_PRODUCTS",
                            ),
                        ),
                        ("reason", "ROLE_DENIED"),
                        ("subject_id__isnull", True),
                    ),
                    models.Q(
                        ("action", "CREATE_SHOP"),
                        ("reason", "CREATED"),
                        ("subject_id__isnull", True),
                    ),
                    models.Q(
                        ("action", "MANAGE_STAFF"),
                        ("reason__in", ("GRANTED", "REVOKED")),
                        ("subject_id__isnull", False),
                    ),
                    _connector="OR",
                ),
                name="audit_valid_action_reason",
            ),
        ),
        migrations.RunSQL(
            sql="""
                CREATE POLICY own_catalog_denial ON audit_auditevent
                FOR INSERT TO shop_app WITH CHECK (
                    shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND action = 'MANAGE_PRODUCTS' AND reason = 'ROLE_DENIED'
                    AND subject_id IS NULL
                    AND EXISTS (
                        SELECT 1 FROM shops_membership m
                        WHERE m.id = audit_auditevent.membership_id
                        AND m.shop_id = audit_auditevent.shop_id
                        AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                        AND m.is_active AND m.role = 'attendant'
                    )
                );
            """,
            reverse_sql="DROP POLICY own_catalog_denial ON audit_auditevent;",
        ),
    )
