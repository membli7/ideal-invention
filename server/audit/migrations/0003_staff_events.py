from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (("audit", "0002_shop_created"),)

    operations = (
        migrations.RemoveConstraint(
            model_name="auditevent",
            name="audit_valid_action_reason",
        ),
        migrations.AddField(
            model_name="auditevent",
            name="subject_id",
            field=models.UUIDField(null=True),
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
    )
