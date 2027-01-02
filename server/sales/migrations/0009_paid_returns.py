"""Require a fully paid original sale for payment-only refunds."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = (("sales", "0008_item_credit"),)

    operations = (
        migrations.RunSQL(
            sql="""
            CREATE POLICY paid_sale_returns ON sales_itemreturn AS RESTRICTIVE
            FOR INSERT TO shop_app WITH CHECK (
                EXISTS (
                    SELECT 1 FROM public.sales_saleline l
                    JOIN public.sales_sale s ON s.shop_id=l.shop_id AND s.id=l.sale_id
                    WHERE l.shop_id=sales_itemreturn.shop_id
                      AND l.id=sales_itemreturn.line_id AND s.credit_cents=0
                )
            );
            """,
            reverse_sql="DROP POLICY paid_sale_returns ON sales_itemreturn;",
        ),
    )
