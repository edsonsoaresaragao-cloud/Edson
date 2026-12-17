from django import forms
from django.contrib.auth.password_validation import validate_password
from .security import corporate_email


class EmailForm(forms.Form):
    email = forms.EmailField(
        label="E-mail Localiza",
        max_length=254,
        widget=forms.EmailInput(
            attrs={
                "autocomplete": "email",
                "placeholder": "nome.sobrenome@localiza.com",
            }
        ),
    )

    def clean_email(self):
        return corporate_email(self.cleaned_data["email"])


class LoginForm(EmailForm):
    password = forms.CharField(
        label="Senha do OperaFrota",
        max_length=128,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )


class PasswordForm(forms.Form):
    password = forms.CharField(
        label="Nova senha do OperaFrota",
        min_length=12,
        max_length=128,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    password_repeat = forms.CharField(
        label="Repita a senha",
        max_length=128,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        value = self.cleaned_data["password"]
        validate_password(value, self.user)
        return value

    def clean(self):
        data = super().clean()
        if data.get("password") and data.get("password") != data.get("password_repeat"):
            self.add_error("password_repeat", "As senhas precisam ser iguais.")
        return data


class RegisterForm(EmailForm, PasswordForm):
    name = forms.CharField(
        label="Seu nome",
        min_length=2,
        max_length=100,
        widget=forms.TextInput(attrs={"autocomplete": "name"}),
    )
    field_order = ["name", "email", "password", "password_repeat"]
