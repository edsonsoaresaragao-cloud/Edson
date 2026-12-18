from django import forms
from django.contrib.auth.forms import (
    AdminUserCreationForm,
    UserChangeForm,
    UserCreationForm,
)
from django.contrib.auth.models import User, Group
from corporate_access.identity import corporate_email
from corporate_access.models import CorporateIdentity
from .user_management import status_block_reason
from .roles import ADMINISTRATOR_GROUP, active_administrators, is_operafrota_admin


class FreeTextUsernameMixin:
    """Allow human-readable names without changing the shared auth.User model."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "username" in self.fields:
            self.fields["username"].help_text = ""

    def _get_validation_exclusions(self):
        excluded = super()._get_validation_exclusions()
        # The form retains required/length/null checks. Skip the auth model's
        # restricted character validator; clean_username still enforces uniqueness.
        excluded.add("username")
        return excluded

    def clean_username(self):
        username = self._meta.model.normalize_username(self.cleaned_data["username"])
        existing = self._meta.model.objects.exclude(pk=self.instance.pk).values_list(
            "username", flat=True
        )
        # SQLite's iexact only folds ASCII; free-text names also contain accents.
        if any(
            self._meta.model.normalize_username(name).casefold() == username.casefold()
            for name in existing.iterator()
        ):
            raise forms.ValidationError(
                self.instance.unique_error_message(self._meta.model, ["username"])
            )
        return username


class UserCreateForm(FreeTextUsernameMixin, UserCreationForm):
    email = forms.EmailField(required=True)
    first_name = forms.CharField(label="Nome", required=True)
    last_name = forms.CharField(label="Sobrenome", required=True)
    group = forms.ModelChoiceField(Group.objects.all(), label="Perfil")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "group",
            "password1",
            "password2",
        ]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        for f in self.fields.values():
            f.widget.attrs["class"] = "form-control"

    def save(self, commit=True):
        u = super().save(commit)
        g = self.cleaned_data["group"]
        u.groups.set([g])
        return u

    def clean_email(self):
        email = corporate_email(self.cleaned_data["email"])
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Este e-mail já está associado a uma conta.")
        return email


class FreeTextAdminCreationForm(FreeTextUsernameMixin, AdminUserCreationForm):
    pass


class FreeTextUserChangeForm(FreeTextUsernameMixin, UserChangeForm):
    pass


class UserEditForm(FreeTextUsernameMixin, forms.ModelForm):
    email = forms.EmailField(label="E-mail Localiza", required=True)
    groups = forms.ModelMultipleChoiceField(
        Group.objects.order_by("name"),
        label="Perfis de acesso",
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "groups", "is_active"]
        labels = {"first_name": "Nome", "last_name": "Sobrenome", "is_active": "Ativo"}
        help_texts = {
            "is_active": "Desmarque para bloquear o acesso sem excluir a conta."
        }

    def __init__(self, *args, actor, **kwargs):
        self.actor = actor
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field.widget, forms.CheckboxSelectMultiple):
                field.widget.attrs["class"] = (
                    "form-check-input"
                    if isinstance(field.widget, forms.CheckboxInput)
                    else "form-control"
                )

    def clean_email(self):
        email = corporate_email(self.cleaned_data["email"])
        if (
            User.objects.filter(email__iexact=email)
            .exclude(pk=self.instance.pk)
            .exists()
            or CorporateIdentity.objects.filter(email__iexact=email)
            .exclude(user=self.instance)
            .exists()
        ):
            raise forms.ValidationError("Este e-mail já está associado a uma conta.")
        return email

    def clean_is_active(self):
        active = self.cleaned_data["is_active"]
        if reason := status_block_reason(self.actor, self.instance, active):
            raise forms.ValidationError(reason)
        return active

    def clean(self):
        data = super().clean()
        if (
            not self.instance.is_superuser
            and is_operafrota_admin(self.instance)
            and "groups" in data
            and not any(group.name == ADMINISTRATOR_GROUP for group in data["groups"])
        ):
            if self.actor.pk == self.instance.pk:
                self.add_error(
                    "groups",
                    "Você não pode remover seu próprio perfil de administrador.",
                )
            elif not active_administrators().exclude(pk=self.instance.pk).exists():
                self.add_error(
                    "groups",
                    "Não é possível remover o perfil do último administrador ativo.",
                )
        return data
