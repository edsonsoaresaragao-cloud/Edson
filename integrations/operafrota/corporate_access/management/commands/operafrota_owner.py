from getpass import getpass
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from corporate_access.identity import corporate_email
from corporate_access.models import CorporateIdentity, MailChallenge


class Command(BaseCommand):
    help = "Atualiza o acesso de um administrador existente. A confirmação de e-mail continua obrigatória."

    def handle(self, *args, **options):
        username = input("Usuário administrador existente: ").strip()
        try:
            email = corporate_email(input("Seu e-mail @localiza.com: "))
            password = getpass(
                "Nova senha exclusiva do OperaFrota (mínimo 12 caracteres): "
            )
            repeat = getpass("Repita a nova senha: ")
            if password != repeat or len(password) > 128:
                raise CommandError(
                    "Senhas diferentes ou acima do limite de 128 caracteres."
                )
            with transaction.atomic():
                user = (
                    get_user_model()
                    .objects.select_for_update()
                    .filter(username=username, is_superuser=True, is_active=True)
                    .first()
                )
                if not user:
                    raise CommandError(
                        "Administrador ativo não encontrado. Nenhuma conta foi criada ou promovida."
                    )
                validate_password(password, user)
                if (
                    get_user_model()
                    .objects.filter(email__iexact=email)
                    .exclude(pk=user.pk)
                    .exists()
                ):
                    raise CommandError("O e-mail já pertence a outra conta.")
                if (
                    CorporateIdentity.objects.filter(email=email)
                    .exclude(user=user)
                    .exists()
                ):
                    raise CommandError("O e-mail já possui outra identidade.")
                user.email = email
                user.set_password(password)
                user.save(update_fields=["email", "password"])
                CorporateIdentity.objects.update_or_create(
                    user=user, defaults={"email": email, "verified_at": None}
                )
                MailChallenge.objects.filter(user=user).delete()
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages))
        self.stdout.write(
            "Acesso atualizado. Entre no site e confirme o endereço pelo link recebido. Senha não exibida."
        )
