from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = (("catalog", "0001_product_access"),)

    operations = (
        migrations.AddField(
            model_name="product",
            name="creation_digest",
            field=models.CharField(editable=False, max_length=64, null=True),
        ),
    )
