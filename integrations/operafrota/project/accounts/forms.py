from django import forms
from django.contrib.auth.forms import (
    AdminUserCreationForm,
    UserChangeForm,
    UserCreationForm,
)
from django.contrib.auth.models import User, Group
from corporate_access.identity import corporate_email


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
        if (
            self._meta.model.objects.filter(username__iexact=username)
            .exclude(pk=self.instance.pk)
            .exists()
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
