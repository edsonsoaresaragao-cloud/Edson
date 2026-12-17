import hashlib
from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from .models import AccessThrottle, CorporateIdentity


def corporate_email(value):
    value = str(value).strip().lower()
    validate_email(value)
    if not value.isascii() or value.count("@") != 1 or value.rsplit("@", 1)[1] != "localiza.com":
        raise ValidationError("Use seu endereço de e-mail @localiza.com.")
    return value


def is_verified(user):
    if not user.is_authenticated or not user.is_active:
        return False
    try:
        email = corporate_email(user.email)
    except ValidationError:
        return False
    return CorporateIdentity.objects.filter(user=user, email=email, verified_at__isnull=False).exists()


class Throttled(Exception):
    pass


def throttle(action, email, limit, seconds):
    key = action + ":" + hashlib.sha256(email.encode()).hexdigest()
    now = timezone.now()
    with transaction.atomic():
        row, _ = AccessThrottle.objects.get_or_create(key=key, defaults={"expires_at": now + timedelta(seconds=seconds)})
        row = AccessThrottle.objects.select_for_update().get(pk=row.pk)
        if row.expires_at <= now:
            row.attempts = 0
            row.expires_at = now + timedelta(seconds=seconds)
        row.attempts += 1
        row.save(update_fields=["attempts", "expires_at"])
        blocked = row.attempts > limit
    if blocked:
        raise Throttled("Muitas tentativas. Aguarde antes de tentar novamente.")


def mail_available():
    return bool(settings.EMAIL_HOST and settings.DEFAULT_FROM_EMAIL)
