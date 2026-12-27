from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (
        ("audit", "0005_product_access"),
        ("catalog", "0002_creation"),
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
                        ("reason", "CREATED"),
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
        migrations.RunSQL(
            sql="""
                CREATE POLICY product_creation_history ON audit_auditevent
                FOR INSERT TO shop_app WITH CHECK (
                    pg_trigger_depth() = 1
                    AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                    AND action = 'MANAGE_PRODUCTS' AND reason = 'CREATED'
                    AND subject_id IS NOT NULL
                    AND EXISTS (
                        SELECT 1 FROM public.shops_membership m
                        WHERE m.id = audit_auditevent.membership_id
                        AND m.shop_id = audit_auditevent.shop_id
                        AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                        AND m.is_active AND m.role = 'owner'
                    )
                );
                CREATE FUNCTION public.record_product_creation() RETURNS trigger
                LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, pg_temp
                AS $body$
                DECLARE actor uuid;
                BEGIN
                    SELECT m.id INTO STRICT actor FROM public.shops_membership m
                    WHERE m.shop_id = NEW.shop_id AND m.is_active AND m.role = 'owner'
                    AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid;

                    INSERT INTO public.audit_auditevent
                        (id, shop_id, membership_id, subject_id, action, reason, occurred_at)
                    VALUES (gen_random_uuid(), NEW.shop_id, actor, NEW.id,
                            'MANAGE_PRODUCTS', 'CREATED', statement_timestamp());
                    RETURN NEW;
                END
                $body$;
                REVOKE ALL ON FUNCTION public.record_product_creation() FROM PUBLIC;
                CREATE TRIGGER record_product_creation AFTER INSERT ON catalog_product
                FOR EACH ROW EXECUTE FUNCTION public.record_product_creation();
            """,
            reverse_sql="""
                DROP TRIGGER record_product_creation ON catalog_product;
                DROP FUNCTION public.record_product_creation();
                DROP POLICY product_creation_history ON audit_auditevent;
            """,
        ),
    )
