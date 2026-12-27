from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (
        ("audit", "0006_creation"),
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
                        ("action", "MANAGE_PRODUCTS"),
                        ("reason__in", ("CREATED", "EDITED", "ARCHIVED")),
                        ("subject_id__isnull", False),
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
