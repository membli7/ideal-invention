from django.db import migrations


class Migration(migrations.Migration):
    dependencies = (
        ("sales", "0002_items"),
        ("ledger", "0004_items"),
        ("purchases", "0009_items"),
    )
    operations = (
        migrations.RunSQL(
            sql="""
            CREATE POLICY item_receipts ON sales_sale FOR ALL TO shop_app USING (
                shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                AND EXISTS (SELECT 1 FROM public.shops_membership m
                    WHERE m.shop_id = sales_sale.shop_id AND m.is_active
                    AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                    AND (m.role = 'owner' OR (m.role='attendant' AND m.id=sales_sale.actor_id)))
            ) WITH CHECK (
                shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                AND EXISTS (SELECT 1 FROM public.shops_membership m
                    WHERE m.shop_id = sales_sale.shop_id AND m.is_active
                    AND m.user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid
                    AND m.id=sales_sale.actor_id AND m.role IN ('owner','attendant'))
            );
            CREATE POLICY item_costs ON sales_saleline FOR SELECT TO shop_app USING (
                shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                AND (SELECT public.is_selected_shop_owner())
            );
            -- Reuse the shop-scoped journal and audit policies for sale triggers.
            CREATE POLICY item_actor ON shops_membership FOR SELECT TO CURRENT_USER
            USING (pg_trigger_depth()=1 AND is_active
                AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid
                AND user_id = NULLIF(current_setting('shop.user_id', true), '')::uuid);
            CREATE POLICY item_catalog ON catalog_product FOR SELECT TO CURRENT_USER
            USING (pg_trigger_depth()=1 AND NOT is_archived
                AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid);
            CREATE POLICY item_line ON sales_saleline FOR INSERT TO CURRENT_USER
            WITH CHECK (pg_trigger_depth()=1
                AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid);
            CREATE POLICY item_out ON purchases_stockmovement FOR INSERT TO CURRENT_USER
            WITH CHECK (pg_trigger_depth()=1 AND sale_line_id IS NOT NULL
                AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid);
            CREATE POLICY item_accounts ON ledger_account FOR SELECT TO CURRENT_USER
            USING (pg_trigger_depth()=1 AND kind IN ('cogs','inventory')
                AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid);
            CREATE POLICY item_account_add ON ledger_account FOR INSERT TO CURRENT_USER
            WITH CHECK (pg_trigger_depth()=1 AND kind IN ('cogs','inventory')
                AND shop_id = NULLIF(current_setting('shop.shop_id', true), '')::uuid);

            CREATE FUNCTION public.post_item_sale() RETURNS trigger
            LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp
            AS $body$
            DECLARE
                owner_sale boolean;
                product_key uuid;
                line_key uuid;
                item jsonb;
                product_unit text;
                price bigint;
                qty numeric;
                discount numeric;
                revenue numeric;
                opening numeric;
                cents numeric;
                basis_qty numeric;
                basis_value numeric;
                cost numeric;
                seq bigint;
                total numeric := 0;
                known numeric := 0;
                lines smallint;
            BEGIN
                SELECT m.role='owner' INTO owner_sale FROM public.shops_membership m
                WHERE m.id=NEW.actor_id AND m.shop_id=NEW.shop_id AND m.is_active
                AND m.role IN ('owner','attendant')
                AND m.user_id=NULLIF(current_setting('shop.user_id',true),'')::uuid;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Invalid member' USING ERRCODE='42501';
                END IF;
                IF jsonb_typeof(NEW.items)<>'array' OR jsonb_array_length(NEW.items) NOT BETWEEN 1 AND 100 THEN
                    RAISE EXCEPTION 'Invalid basket' USING ERRCODE='23514';
                END IF;
                FOR item IN SELECT value FROM jsonb_array_elements(NEW.items) ORDER BY value->>'product_id'
                LOOP
                    IF jsonb_typeof(item)<>'object' OR NOT (item ?& ARRAY['product_id','unit','quantity_thousandths','discount_cents'])
                        OR item - ARRAY['product_id','unit','quantity_thousandths','discount_cents'] <> '{}'::jsonb
                        OR jsonb_typeof(item->'unit')<>'string'
                        OR jsonb_typeof(item->'quantity_thousandths')<>'string'
                        OR jsonb_typeof(item->'discount_cents')<>'string'
                        OR jsonb_typeof(item->'product_id')<>'string'
                        OR item->>'product_id' !~ '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
                        OR item->>'quantity_thousandths' !~ '^[1-9][0-9]{0,15}$'
                        OR item->>'discount_cents' !~ '^(0|[1-9][0-9]{0,18})$'
                    THEN
                        RAISE EXCEPTION 'Invalid item' USING ERRCODE='23514';
                    END IF;
                    product_key := (item->>'product_id')::uuid;
                    qty := (item->>'quantity_thousandths')::numeric * 0.001;
                    discount := (item->>'discount_cents')::numeric;
                    IF NOT owner_sale AND discount<>0 THEN
                        RAISE EXCEPTION 'Discount denied' USING ERRCODE='42501';
                    END IF;
                    SELECT p.unit,p.sell_price_cents INTO product_unit,price FROM public.catalog_product p
                    WHERE p.id=product_key AND p.shop_id=NEW.shop_id AND NOT p.is_archived FOR SHARE;
                    IF NOT FOUND THEN
                        RAISE EXCEPTION 'Unavailable product' USING ERRCODE='23514',CONSTRAINT='sale_product';
                    END IF;
                    IF product_unit<>item->>'unit' THEN
                        RAISE EXCEPTION 'Changed unit' USING ERRCODE='23514',CONSTRAINT='sale_unit';
                    END IF;
                    revenue := round(price*qty)-discount;
                    IF qty>9007199254740.991 OR revenue<0 OR revenue+discount>9223372036854775807 THEN
                        RAISE EXCEPTION 'Invalid price' USING ERRCODE='23514',CONSTRAINT='sale_tender';
                    END IF;

                    SELECT s.sequence,s.after_quantity,s.after_cents INTO seq,opening,cents
                    FROM public.purchases_stockmovement s
                    WHERE s.shop_id=NEW.shop_id AND s.product_id=product_key ORDER BY s.sequence DESC LIMIT 1;
                    IF NOT FOUND THEN
                        seq:=0;
                        opening:=0;
                        cents:=0;
                    END IF;
                    IF opening>0 THEN
                        basis_qty:=opening;
                        basis_value:=cents;
                    ELSE
                        SELECT s.after_quantity,s.after_cents INTO basis_qty,basis_value
                        FROM public.purchases_stockmovement s
                        WHERE s.shop_id=NEW.shop_id AND s.product_id=product_key
                        AND s.after_quantity>0 AND s.after_cents IS NOT NULL AND NOT EXISTS (
                            SELECT 1 FROM public.purchases_stockmovement r
                            WHERE r.shop_id=NEW.shop_id AND r.reverses_id=s.id
                        ) ORDER BY s.sequence DESC LIMIT 1;
                    END IF;
                    -- Integer quotient gives half-up without rounding an intermediate ratio.
                    cost:=div(2*basis_value*qty+basis_qty,2*basis_qty);
                    total:=total+revenue;
                    IF cost IS NOT NULL THEN
                        known:=known+cost;
                    END IF;
                    IF greatest(total,known)>9223372036854775807 THEN
                        RAISE EXCEPTION 'Amount out of range' USING ERRCODE='23514',CONSTRAINT='sale_tender';
                    END IF;
                    line_key:=gen_random_uuid();
                    INSERT INTO public.sales_saleline
                        (id,shop_id,sale_id,product_id,unit,quantity,unit_price_cents,discount_cents,revenue_cents,cost_cents)
                    VALUES (line_key,NEW.shop_id,NEW.id,product_key,product_unit,qty,price,discount,revenue,cost);
                    INSERT INTO public.purchases_stockmovement
                        (id,shop_id,product_id,unit,sequence,sale_line_id,before_quantity,before_cents,
                         after_quantity,after_cents,shortfall,reconcile_cents)
                    VALUES (gen_random_uuid(),NEW.shop_id,product_key,product_unit,seq+1,line_key,opening,cents,
                        opening-qty,CASE WHEN opening=qty THEN 0 WHEN opening>qty THEN cents-cost ELSE NULL END,0,0);
                END LOOP;
                IF total<>NEW.cash_cents::numeric+NEW.mpesa_cents THEN
                    RAISE EXCEPTION 'Tender mismatch' USING ERRCODE='23514',CONSTRAINT='sale_tender';
                END IF;
                lines:=2+CASE WHEN NEW.cash_cents>0 AND NEW.mpesa_cents>0 THEN 1 ELSE 0 END
                    +CASE WHEN known>0 THEN 2 ELSE 0 END;
                INSERT INTO public.ledger_account (id,shop_id,actor_id,kind)
                SELECT gen_random_uuid(),NEW.shop_id,NEW.actor_id,t.kind FROM
                    (VALUES ('cash',NEW.cash_cents),('mpesa',NEW.mpesa_cents),('sales',total),
                            ('cogs',known),('inventory',known)) t(kind,amount)
                WHERE t.amount>0 ORDER BY t.kind ON CONFLICT (shop_id,kind) DO NOTHING;
                INSERT INTO public.ledger_journalrecord (id,shop_id,actor_id,source_id,event,line_count,posted_at)
                VALUES (NEW.id,NEW.shop_id,NEW.actor_id,NEW.id,'sale',lines,NEW.created_at);
                INSERT INTO public.ledger_ledgerentry
                    (id,shop_id,journal_id,account_id,position,debit_cents,credit_cents)
                SELECT gen_random_uuid(),NEW.shop_id,NEW.id,a.id,row_number() OVER (ORDER BY t.pos),t.debit,t.credit
                FROM (VALUES (1,'cash',NEW.cash_cents,0),(2,'mpesa',NEW.mpesa_cents,0),(3,'sales',0,total),
                             (4,'cogs',known,0),(5,'inventory',0,known)) t(pos,kind,debit,credit)
                JOIN public.ledger_account a ON a.shop_id=NEW.shop_id AND a.kind=t.kind
                WHERE t.debit>0 OR t.credit>0;
                IF NOT EXISTS (
                    SELECT 1 FROM public.ledger_ledgerentry e
                    WHERE e.shop_id=NEW.shop_id AND e.journal_id=NEW.id
                    HAVING count(*)=lines AND sum(e.debit_cents)=total+known AND sum(e.credit_cents)=total+known
                ) THEN
                    RAISE EXCEPTION 'Invalid sale journal' USING ERRCODE='23514';
                END IF;
                INSERT INTO public.audit_auditevent
                    (id,shop_id,membership_id,subject_id,action,reason,occurred_at)
                VALUES (gen_random_uuid(),NEW.shop_id,NEW.actor_id,NEW.id,'RECORD_SALE','POSTED',statement_timestamp());
                RETURN NEW;
            END
            $body$;
            REVOKE ALL ON FUNCTION public.post_item_sale() FROM PUBLIC;
            CREATE TRIGGER post_item_sale AFTER INSERT ON sales_sale
            FOR EACH ROW EXECUTE FUNCTION public.post_item_sale();
            GRANT SELECT, INSERT ON sales_sale TO shop_app;
            GRANT SELECT ON sales_saleline TO shop_app;
            """,
            reverse_sql="""
            REVOKE SELECT ON sales_saleline FROM shop_app;
            REVOKE SELECT, INSERT ON sales_sale FROM shop_app;
            DROP TRIGGER post_item_sale ON sales_sale;
            DROP FUNCTION public.post_item_sale();
            DROP POLICY item_account_add ON ledger_account;
            DROP POLICY item_accounts ON ledger_account;
            DROP POLICY item_out ON purchases_stockmovement;
            DROP POLICY item_line ON sales_saleline;
            DROP POLICY item_catalog ON catalog_product;
            DROP POLICY item_actor ON shops_membership;
            DROP POLICY item_costs ON sales_saleline;
            DROP POLICY item_receipts ON sales_sale;
            """,
        ),
    )
