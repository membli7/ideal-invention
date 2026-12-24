import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (("accounts", "0003_browser_devices"),)

    operations = (
        migrations.CreateModel(
            name="AndroidGrant",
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
                ("access_digest", models.CharField(max_length=64, unique=True)),
                ("refresh_digest", models.CharField(max_length=64, unique=True)),
                ("access_expires_at", models.DateTimeField()),
                ("rotated_at", models.DateTimeField(default=None, null=True)),
                (
                    "device",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="android_grants",
                        to="accounts.device",
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("rotated_at__isnull", True)),
                        fields=("device",),
                        name="accounts_one_current_android_grant",
                    )
                ],
            },
        ),
    )
