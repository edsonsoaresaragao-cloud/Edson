from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("vehicles", "0002_supplier_activity_branch_supplier_capacity_and_more")
    ]
    operations = [
        migrations.AlterField(
            model_name="vehicle",
            name="segment",
            field=models.CharField(
                max_length=10, choices=[("GF", "GF"), ("MEOO", "MEOO"), ("RAC", "RAC")]
            ),
        )
    ]
