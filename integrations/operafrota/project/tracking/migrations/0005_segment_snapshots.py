from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tracking", "0004_update_contact_name_update_contact_phone_and_more")
    ]
    operations = [
        migrations.AddField(
            model_name="dailysnapshot",
            name="segment",
            field=models.CharField(
                max_length=10,
                default="GF",
                choices=[("GF", "GF"), ("MEOO", "MEOO"), ("RAC", "RAC")],
                db_index=True,
            ),
        ),
        migrations.AlterField(
            model_name="dailysnapshot",
            name="snapshot_date",
            field=models.DateField(db_index=True),
        ),
        migrations.AddConstraint(
            model_name="dailysnapshot",
            constraint=models.UniqueConstraint(
                fields=["snapshot_date", "segment"], name="uniq_snapshot_date_segment"
            ),
        ),
    ]
