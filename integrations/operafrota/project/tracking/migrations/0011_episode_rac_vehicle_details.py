from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tracking", "0010_episode_bi_primary_stage")]

    operations = [
        migrations.AddField(
            model_name="episode",
            name="bi_odometer",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="episode",
            name="bi_age_days",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="episode",
            name="bi_deactivated",
            field=models.CharField(blank=True, max_length=180),
        ),
        migrations.AddField(
            model_name="episode",
            name="bi_fipe",
            field=models.CharField(blank=True, max_length=180),
        ),
        migrations.AddField(
            model_name="episode",
            name="bi_previous_situation",
            field=models.CharField(blank=True, max_length=180),
        ),
        migrations.AddField(
            model_name="episode",
            name="bi_current_situation",
            field=models.CharField(blank=True, max_length=180),
        ),
    ]
