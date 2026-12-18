"""Run inside the private OperaFrota container through operafrota.sh confirmations."""

import os
import sys

import django


def main():
    django.setup()
    from django.contrib.auth import get_user_model
    from django.core.exceptions import ValidationError
    from django.db.models import F, Max
    from django.test import RequestFactory
    from django.utils import timezone

    from corporate_access.models import MailChallenge
    from corporate_access.security import (
        Throttled,
        corporate_email,
        is_verified,
        mail_available,
    )
    from corporate_access.views import send_challenge

    if not mail_available():
        print("Envio indisponível. Execute bash scripts/operafrota.sh email-check.")
        return 1

    User = get_user_model()
    request = RequestFactory().get("/", secure=True, HTTP_HOST=os.environ["DOMAIN"])
    # Never-contacted accounts go first when a previous batch reached the limit.
    users = (
        User.objects.filter(is_active=True)
        .annotate(last_invitation=Max("mailchallenge__expires_at"))
        .order_by(F("last_invitation").asc(nulls_first=True), "pk")
    )
    sent = confirmed = valid_links = review = 0
    failed = False
    for user in users:
        if is_verified(user):
            confirmed += 1
            continue
        try:
            email = corporate_email(user.email)
        except ValidationError:
            review += 1
            continue
        # Login also rejects duplicate e-mails, including inactive duplicates.
        if User.objects.filter(email__iexact=email).count() != 1:
            print("E-mail duplicado; revise o cadastro:", email)
            review += 1
            continue
        if MailChallenge.objects.filter(
            user=user,
            email=email,
            purpose="verify",
            used_at__isnull=True,
            expires_at__gt=timezone.now(),
        ).exists():
            print("Link já solicitado e ainda válido:", email)
            valid_links += 1
            continue
        try:
            send_challenge(request, user, "verify")
        except Throttled:
            print("Limite de envio atingido. Aguarde e execute novamente.")
            break
        except Exception as error:
            print("Envio interrompido:", type(error).__name__)
            print("Confira o serviço com bash scripts/operafrota.sh email-check.")
            failed = True
            break
        else:
            sent += 1
            print("Confirmação encaminhada:", email)
    print(
        f"Encaminhados: {sent}; já confirmados: {confirmed}; "
        f"links ainda válidos: {valid_links}; cadastros para revisar: {review}."
    )
    print("Cada pessoa precisa confirmar seu próprio link, válido por 30 minutos.")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
