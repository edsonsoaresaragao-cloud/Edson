from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tracking", "0008_episode_vehicle_details")]

    operations = [
        migrations.AddField(
            model_name="episode",
            name="bi_secondary_stage",
            field=models.CharField(blank=True, max_length=180),
        ),
    ]
