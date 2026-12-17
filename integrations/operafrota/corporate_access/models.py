from django.conf import settings
from django.db import models


class CorporateIdentity(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    email = models.EmailField(unique=True)
    verified_at = models.DateTimeField(null=True, blank=True)


class MailChallenge(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    email = models.EmailField()
    digest = models.CharField(max_length=64, unique=True)
    purpose = models.CharField(
        max_length=12, choices=[("verify", "Confirmar"), ("reset", "Redefinir")]
    )
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)


class AccessThrottle(models.Model):
    key = models.CharField(max_length=96, primary_key=True)
    attempts = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)
