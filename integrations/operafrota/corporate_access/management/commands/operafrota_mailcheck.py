import smtplib
import ssl

from django.conf import settings
from django.core.mail import get_connection
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Verifica configuração e autenticação SMTP, sem enviar mensagens nem confirmar contas."

    def handle(self, *args, **options):
        missing = []
        for name in ["EMAIL_HOST", "DEFAULT_FROM_EMAIL"]:
            if not getattr(settings, name, ""):
                missing.append(name)
        if missing:
            raise CommandError(
                "Envio ainda não configurado. Execute: bash scripts/operafrota.sh email"
            )
        if settings.EMAIL_HOST in {"smtp.gmail.com", "smtp.hostinger.com"} and not (
            settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD
        ):
            raise CommandError(
                "Informe usuário e senha de app/SMTP: bash scripts/operafrota.sh email"
            )
        if settings.EMAIL_BACKEND != "django.core.mail.backends.smtp.EmailBackend":
            raise CommandError("A produção precisa usar o backend SMTP.")
        if not (settings.EMAIL_USE_SSL or settings.EMAIL_USE_TLS):
            raise CommandError("Configure uma conexão SMTP com TLS.")
        connection = get_connection(fail_silently=False)
        try:
            if not connection.open():
                raise CommandError("A conexão SMTP não pôde ser aberta.")
        except smtplib.SMTPAuthenticationError:
            raise CommandError(
                "SMTP recusou o usuário ou a senha. No Gmail, use uma senha de app Google; na Hostinger, a senha da caixa remetente."
            ) from None
        except smtplib.SMTPServerDisconnected:
            raise CommandError(
                "O servidor SMTP encerrou a sessão antes de concluir a autenticação (SMTPServerDisconnected). A configuração foi mantida; é necessário diagnosticar a negociação SMTP."
            ) from None
        except ssl.SSLError:
            raise CommandError(
                "Falha ao validar TLS. Confira o host e a porta SMTP."
            ) from None
        except (OSError, smtplib.SMTPException):
            raise CommandError(
                "Não foi possível conectar ao SMTP. Confira host, porta e acesso de saída na VPS."
            ) from None
        finally:
            try:
                connection.close()
            except (OSError, smtplib.SMTPException):
                pass
        self.stdout.write(
            "Conexão SMTP verificada. Nenhum e-mail de teste foi enviado. Entre novamente no OperaFrota para receber o link de confirmação."
        )
