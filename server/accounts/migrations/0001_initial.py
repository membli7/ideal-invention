import uuid

from django.db import migrations, models

import accounts.models


class Migration(migrations.Migration):
    initial = True

    dependencies = ()

    operations = (
        migrations.CreateModel(
            name="User",
            fields=[
                (
                    "last_login",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="last login"
                    ),
                ),
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("phone_normalized", models.CharField(max_length=13, unique=True)),
                (
                    "password",
                    models.CharField(
                        default=accounts.models.unusable_password,
                        editable=False,
                        max_length=128,
                    ),
                ),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            ("phone_normalized__regex", "^\\+254[17][0-9]{8}$")
                        ),
                        name="accounts_canonical_mobile",
                    )
                ],
            },
        ),
    )
