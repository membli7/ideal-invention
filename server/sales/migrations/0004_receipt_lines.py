from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (("sales", "0003_post_items"),)
    operations = (
        migrations.AddField(
            model_name="sale", name="receipt_lines", field=models.JSONField(null=True)
        ),
        migrations.RunSQL(
            sql="""
            CREATE FUNCTION public.capture_sale_receipt() RETURNS trigger
            LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp
            AS $body$
            DECLARE
                item jsonb;
                product record;
                gross numeric;
            BEGIN
                -- Overwrite any supplied snapshot. post_item_sale still checks the full
                -- basket, role, units and settlement before this insert can commit.
                NEW.receipt_lines := '[]'::jsonb;
                IF jsonb_typeof(NEW.items)<>'array' OR jsonb_array_length(NEW.items) NOT BETWEEN 1 AND 100 THEN
                    RAISE EXCEPTION 'Invalid basket' USING ERRCODE='23514';
                END IF;
                FOR item IN SELECT value FROM jsonb_array_elements(NEW.items) ORDER BY value->>'product_id'
                LOOP
                    IF item->>'product_id' !~ '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
                        OR item->>'quantity_thousandths' !~ '^[1-9][0-9]{0,15}$'
                        OR item->>'discount_cents' !~ '^(0|[1-9][0-9]{0,18})$'
                    THEN
                        RAISE EXCEPTION 'Invalid item' USING ERRCODE='23514';
                    END IF;
                    SELECT p.id,p.name_en,p.name_sw,p.unit,p.sell_price_cents INTO product
                    FROM public.catalog_product p
                    WHERE p.shop_id=NEW.shop_id AND p.id=(item->>'product_id')::uuid
                        AND NOT p.is_archived FOR SHARE;
                    IF NOT FOUND THEN
                        RAISE EXCEPTION 'Product unavailable' USING ERRCODE='23514',CONSTRAINT='sale_product';
                    END IF;
                    gross := round(product.sell_price_cents * (item->>'quantity_thousandths')::numeric * 0.001);
                    NEW.receipt_lines := NEW.receipt_lines || jsonb_build_object(
                        'product_id',product.id::text,'unit',product.unit,
                        'name_en',product.name_en,'name_sw',product.name_sw,
                        'quantity_thousandths',item->>'quantity_thousandths',
                        'discount_cents',item->>'discount_cents',
                        'unit_price_cents',product.sell_price_cents::text,
                        'revenue_cents',(gross-(item->>'discount_cents')::numeric)::text);
                END LOOP;
                RETURN NEW;
            END
            $body$;
            REVOKE ALL ON FUNCTION public.capture_sale_receipt() FROM PUBLIC;
            CREATE TRIGGER capture_sale_receipt BEFORE INSERT ON sales_sale
            FOR EACH ROW EXECUTE FUNCTION public.capture_sale_receipt();
            """,
            reverse_sql="""
            DROP TRIGGER capture_sale_receipt ON sales_sale;
            DROP FUNCTION public.capture_sale_receipt();
            """,
        ),
    )
