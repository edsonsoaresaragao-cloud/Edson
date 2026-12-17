import hashlib
import secrets
from datetime import timedelta
from functools import wraps
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST
from django.views.decorators.debug import sensitive_post_parameters
from .forms import EmailForm, LoginForm, PasswordForm, RegisterForm
from .models import CorporateIdentity, MailChallenge
from .security import Throttled, corporate_email, is_verified, mail_available, throttle

MAIL_MESSAGE = "Confira sua caixa @localiza.com. Se a solicitação puder ser atendida, você receberá um link válido por 30 minutos."


def page(request, title, **context):
    status = context.pop("status", 200)
    return render(
        request,
        "corporate_access/access.html",
        {"title": title, **context},
        status=status,
    )


def limited(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except Throttled as exc:
            response = page(
                request, "Aguarde para tentar novamente", error=str(exc), status=429
            )
            response["Retry-After"] = "900"
            return response

    return wrapped


def unavailable(request):
    return page(
        request,
        "Confirmação por e-mail indisponível",
        error="O responsável precisa configurar o envio de e-mails do OperaFrota. Seu acesso não foi liberado.",
        status=503,
    )


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def send_challenge(request, user, purpose):
    email = corporate_email(user.email)
    throttle("mail:" + purpose, email, 3, 3600)
    throttle("mail:global", "all", 40, 3600)
    token = secrets.token_urlsafe(32)
    challenge = MailChallenge.objects.create(
        user=user,
        email=email,
        digest=digest(token),
        purpose=purpose,
        expires_at=timezone.now() + timedelta(minutes=30),
    )
    target = "verify" if purpose == "verify" else "reset"
    url = request.build_absolute_uri(
        reverse("corporate_access:" + target, args=[token])
    )
    subject = (
        "Confirme seu e-mail • OperaFrota"
        if purpose == "verify"
        else "Redefina sua senha • OperaFrota"
    )
    try:
        send_mail(
            subject,
            f"Acesse {url}\nO link expira em 30 minutos. Use uma senha exclusiva do OperaFrota.\nSe não solicitou, ignore esta mensagem.",
            settings.DEFAULT_FROM_EMAIL,
            [email],
            fail_silently=False,
        )
    except Exception:
        challenge.delete()
        raise


def valid_challenge(token, purpose, lock=False):
    query = MailChallenge.objects.select_related("user")
    if lock:
        query = query.select_for_update()
    item = query.filter(
        digest=digest(token),
        purpose=purpose,
        used_at__isnull=True,
        expires_at__gt=timezone.now(),
        user__is_active=True,
    ).first()
    if not item:
        return None
    try:
        if corporate_email(item.user.email) != item.email:
            return None
    except ValidationError:
        return None
    return item


@require_http_methods(["GET", "POST"])
@sensitive_post_parameters("password", "password_repeat")
@limited
def sign_in(request):
    if is_verified(request.user):
        return redirect(settings.OPERAFROTA_HOME)
    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        throttle("login", email, 8, 900)
        throttle("login:global", "all", 200, 900)
        user = authenticate(
            request, email=email, password=form.cleaned_data["password"]
        )
        if not user:
            form.add_error(None, "E-mail ou senha inválidos.")
            return page(request, "Entrar no OperaFrota", form=form, status=401)
        if not is_verified(user):
            if not mail_available():
                return unavailable(request)
            try:
                send_challenge(request, user, "verify")
            except Throttled:
                raise
            except Exception:
                return unavailable(request)
            return page(request, "Confirme seu e-mail", notice=MAIL_MESSAGE)
        login(request, user, backend="corporate_access.backend.CorporateEmailBackend")
        return redirect(settings.OPERAFROTA_HOME)
    return page(request, "Entrar no OperaFrota", form=form)


@require_http_methods(["GET", "POST"])
@sensitive_post_parameters("password", "password_repeat")
@limited
def register(request):
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        throttle("register", email, 3, 3600)
        throttle("register:global", "all", 30, 3600)
        if not mail_available():
            return unavailable(request)
        user = None
        try:
            with transaction.atomic():
                if not get_user_model().objects.filter(email__iexact=email).exists():
                    user = get_user_model().objects.create_user(
                        username="of_" + secrets.token_hex(16),
                        email=email,
                        password=form.cleaned_data["password"],
                        first_name=form.cleaned_data["name"],
                    )
                    CorporateIdentity.objects.create(user=user, email=email)
        except IntegrityError:
            # A concurrent request must not create another identity or change an existing password.
            user = None
        if user:
            try:
                send_challenge(request, user, "verify")
            except Throttled:
                raise
            except Exception:
                return unavailable(request)
        return page(
            request,
            "Confirme seu e-mail",
            notice=MAIL_MESSAGE
            + " Se já possui conta, entre com sua senha para confirmar o endereço.",
        )
    return page(request, "Criar acesso ao OperaFrota", form=form)


@require_http_methods(["GET", "POST"])
def verify(request, token):
    if request.method == "GET":
        if not valid_challenge(token, "verify"):
            return page(
                request,
                "Link inválido ou expirado",
                error="Entre com seu e-mail e senha para solicitar outra confirmação.",
                status=410,
            )
        # Security scanners may open links. Only an explicit CSRF-protected POST consumes one.
        return page(request, "Confirmar e-mail Localiza", confirm=True)
    with transaction.atomic():
        item = valid_challenge(token, "verify", lock=True)
        if not item:
            return page(
                request,
                "Link inválido ou expirado",
                error="Solicite outra confirmação entrando com seu e-mail e senha.",
                status=410,
            )
        identity, _ = CorporateIdentity.objects.get_or_create(
            user=item.user, defaults={"email": item.email}
        )
        identity.email = item.email
        identity.verified_at = timezone.now()
        identity.save(update_fields=["email", "verified_at"])
        MailChallenge.objects.filter(
            user=item.user, purpose="verify", used_at__isnull=True
        ).update(used_at=timezone.now())
    return page(
        request,
        "E-mail confirmado",
        notice="Seu endereço foi confirmado. Entre com sua senha do OperaFrota. As permissões da sua conta são definidas pelo administrador do sistema.",
    )


@require_http_methods(["GET", "POST"])
@limited
def recover(request):
    form = EmailForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        throttle("recover", email, 3, 3600)
        throttle("recover:global", "all", 30, 3600)
        if not mail_available():
            return unavailable(request)
        users = list(
            get_user_model().objects.filter(email__iexact=email, is_active=True)[:2]
        )
        if len(users) == 1 and is_verified(users[0]):
            try:
                send_challenge(request, users[0], "reset")
            except Throttled:
                raise
            except Exception:
                return unavailable(request)
        return page(request, "Recuperação solicitada", notice=MAIL_MESSAGE)
    return page(request, "Recuperar senha do OperaFrota", form=form)


@require_http_methods(["GET", "POST"])
@sensitive_post_parameters("password", "password_repeat")
def reset(request, token):
    item = valid_challenge(token, "reset")
    if not item or not is_verified(item.user):
        return page(
            request,
            "Link inválido ou expirado",
            error="Solicite novamente a recuperação de senha.",
            status=410,
        )
    form = PasswordForm(request.POST or None, user=item.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            item = valid_challenge(token, "reset", lock=True)
            if not item or not is_verified(item.user):
                return page(
                    request,
                    "Link inválido ou expirado",
                    error="Solicite novamente a recuperação de senha.",
                    status=410,
                )
            item.user.set_password(form.cleaned_data["password"])
            item.user.save(update_fields=["password"])
            MailChallenge.objects.filter(user=item.user, used_at__isnull=True).update(
                used_at=timezone.now()
            )
        logout(request)
        return page(
            request,
            "Senha alterada",
            notice="Entre novamente com sua nova senha do OperaFrota.",
        )
    return page(request, "Definir nova senha", form=form)


@require_POST
def sign_out(request):
    logout(request)
    return redirect("corporate_access:login")


def health(request):
    CorporateIdentity.objects.exists()
    return JsonResponse({"ok": True})
