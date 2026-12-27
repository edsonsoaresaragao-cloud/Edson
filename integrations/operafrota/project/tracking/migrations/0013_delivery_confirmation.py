from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        ("tracking", "0012_first_daily_snapshots"),
        ("imports_app", "0002_importjob_segment"),
    ]

    operations = [
        migrations.CreateModel(
            name="DeliveryConfirmation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("plate", models.CharField(max_length=7)),
                ("service_order", models.CharField(max_length=40)),
                ("segment", models.CharField(choices=[("GF", "GF"), ("MEOO", "ASSINATURA"), ("RAC", "RAC")], max_length=10)),
                ("confirmed_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("confirmed_date", models.DateField(db_index=True)),
                ("prorrogated_at", models.DateTimeField(blank=True, null=True)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                ("episode", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="delivery_confirmations", to="tracking.episode")),
                ("confirmed_update", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="delivery_confirmation", to="tracking.update")),
                ("confirmed_status", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to="tracking.status")),
                ("checked_import", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="checked_deliveries", to="imports_app.importjob")),
            ],
            options={
                "ordering": ["-confirmed_at", "-pk"],
                "constraints": [
                    models.UniqueConstraint(fields=("episode", "confirmed_date"), name="uniq_delivery_episode_day"),
                ],
            },
        ),
    ]
