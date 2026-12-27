from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (("audit", "0001_initial"),)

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
                            ),
                        ),
                        ("reason", "ROLE_DENIED"),
                    ),
                    models.Q(("action", "CREATE_SHOP"), ("reason", "CREATED")),
                    _connector="OR",
                ),
                name="audit_valid_action_reason",
            ),
        ),
    )
