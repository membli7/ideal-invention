import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = (migrations.swappable_dependency(settings.AUTH_USER_MODEL),)

    operations = (
        migrations.CreateModel(
            name="Shop",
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
                ("name", models.CharField(max_length=120)),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("name__regex", "\\S")),
                        name="shops_nonempty_name",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="Membership",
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
                (
                    "role",
                    models.CharField(
                        choices=[("owner", "Owner"), ("attendant", "Attendant")],
                        max_length=9,
                    ),
                ),
                ("is_active", models.BooleanField(default=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        to=settings.AUTH_USER_MODEL,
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
                    models.UniqueConstraint(
                        fields=("shop", "user"), name="shops_one_membership"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("role__in", ("owner", "attendant"))),
                        name="shops_known_role",
                    ),
                ],
            },
        ),
        migrations.RunSQL(
            sql="""
                ALTER TABLE shops_membership ENABLE ROW LEVEL SECURITY;
                ALTER TABLE shops_membership FORCE ROW LEVEL SECURITY;
                ALTER TABLE shops_shop ENABLE ROW LEVEL SECURITY;
                ALTER TABLE shops_shop FORCE ROW LEVEL SECURITY;

                CREATE POLICY own_active_membership ON shops_membership
                FOR SELECT TO shop_app USING (
                    is_active
                    AND user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                    AND (
                        current_setting('shop.shop_id', true) = ''
                        OR shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    )
                );
                CREATE POLICY member_shop ON shops_shop
                FOR SELECT TO shop_app USING (
                    EXISTS (
                        SELECT 1 FROM shops_membership m
                        WHERE m.shop_id = shops_shop.id AND m.is_active
                        AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                    )
                );
                GRANT SELECT ON shops_shop, shops_membership TO shop_app;
            """,
            reverse_sql="""
                REVOKE SELECT ON shops_shop, shops_membership FROM shop_app;
                DROP POLICY member_shop ON shops_shop;
                DROP POLICY own_active_membership ON shops_membership;
            """,
        ),
    )
