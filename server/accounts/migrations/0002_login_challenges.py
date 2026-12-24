import django.contrib.postgres.fields
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (("accounts", "0001_initial"),)

    operations = (
        migrations.CreateModel(
            name="LoginBudget",
            fields=[
                (
                    "key",
                    models.CharField(max_length=64, primary_key=True, serialize=False),
                ),
                (
                    "sends",
                    django.contrib.postgres.fields.ArrayField(
                        base_field=models.DateTimeField(), default=list
                    ),
                ),
                (
                    "checks",
                    django.contrib.postgres.fields.ArrayField(
                        base_field=models.DateTimeField(), default=list
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="LoginChallenge",
            fields=[
                ("id", models.UUIDField(primary_key=True, serialize=False)),
                ("phone_key", models.CharField(db_index=True, max_length=64)),
                ("code_hash", models.CharField(max_length=128)),
                ("expires_at", models.DateTimeField(db_index=True)),
                (
                    "attempts",
                    django.contrib.postgres.fields.ArrayField(
                        base_field=models.UUIDField(), default=list
                    ),
                ),
            ],
        ),
    )
