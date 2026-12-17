from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User, Group
from corporate_access.identity import corporate_email


class UserCreateForm(UserCreationForm):
    email = forms.EmailField(required=True)
    first_name = forms.CharField(label="Nome", required=True)
    last_name = forms.CharField(label="Sobrenome", required=True)
    group = forms.ModelChoiceField(Group.objects.all(), label="Perfil")

    class Meta:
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
