from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tracking", "0009_episode_bi_secondary_stage")]

    operations = [
        migrations.AddField(
            model_name="episode",
            name="bi_primary_stage",
            field=models.CharField(blank=True, max_length=180),
        ),
    ]
