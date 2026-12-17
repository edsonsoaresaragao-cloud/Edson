from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("imports_app", "0001_initial")]
    operations = [
        migrations.AddField(
            model_name="importjob",
            name="segment",
            field=models.CharField(
                max_length=10, default="GF", choices=[("GF", "GF"), ("RAC", "RAC")]
            ),
        )
    ]
