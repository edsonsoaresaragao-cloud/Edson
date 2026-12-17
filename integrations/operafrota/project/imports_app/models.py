from django.conf import settings
from django.db import models


class ImportJob(models.Model):
    segment = models.CharField(
        max_length=10, choices=[("GF", "GF"), ("RAC", "RAC")], default="GF"
    )

    class State(models.TextChoices):
        PREVIEW = "preview", "Prévia"
        DONE = "done", "Concluída"
        CANCELLED = "cancelled", "Cancelada"
        ERROR = "error", "Erro"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    original_name = models.CharField(max_length=255)
    stored_file = models.FileField(upload_to="imports/%Y/%m/")
    state = models.CharField(
        max_length=15, choices=State.choices, default=State.PREVIEW
    )
    mapping = models.JSONField(default=dict)
    summary = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True)


class ImportIssue(models.Model):
    job = models.ForeignKey(ImportJob, on_delete=models.CASCADE, related_name="issues")
    row_number = models.PositiveIntegerField()
    field = models.CharField(max_length=80, blank=True)
    message = models.CharField(max_length=500)
    value_preview = models.CharField(max_length=120, blank=True)
