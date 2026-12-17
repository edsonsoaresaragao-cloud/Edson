from django import forms
from django.contrib.auth.models import User
from .models import Episode, Status


class BootstrapMixin:
    def apply(self):
        for f in self.fields.values():
            if isinstance(f.widget, forms.CheckboxInput):
                f.widget.attrs["class"] = "form-check-input"
            else:
                f.widget.attrs["class"] = "form-control"


class EpisodeForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Episode
        fields = [
            "vehicle",
            "service_order",
            "region",
            "unit",
            "supplier",
            "stage",
            "status",
            "assigned_to",
            "main_service",
            "entry_at",
            "expected_at",
            "next_action_at",
        ]
        labels = {
            "vehicle": "Veículo / Placa",
            "service_order": "SS",
            "region": "Região / Distrito",
            "unit": "Unidade",
            "supplier": "Fornecedor",
            "stage": "Etapa do serviço",
            "status": "Situação atual",
            "assigned_to": "Responsável pelo acompanhamento",
            "main_service": "Serviço principal",
            "entry_at": "Data de entrada / início da improdutividade",
            "expected_at": "Previsão de conclusão",
            "next_action_at": "Data da próxima ação",
        }
        widgets = {
            x: forms.DateTimeInput(attrs={"type": "datetime-local"})
            for x in ["entry_at", "expected_at", "next_action_at"]
        }

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.apply()


class UpdateForm(BootstrapMixin, forms.Form):
    comment = forms.CharField(
        label="Atualização / acompanhamento",
        widget=forms.Textarea(attrs={"rows": 3}),
        max_length=4000,
    )
    status = forms.ModelChoiceField(
        Status.objects.filter(active=True), label="Situação atual", required=False
    )
    assigned_to = forms.ModelChoiceField(
        User.objects.filter(is_active=True),
        label="Responsável pela placa",
        required=False,
    )
    expected_at = forms.DateTimeField(
        label="Previsão de conclusão",
        required=False,
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
    )
    next_action_at = forms.DateTimeField(
        label="Data da próxima ação",
        required=False,
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
    )
    contact_name = forms.CharField(
        label="Pessoa contatada na oficina", max_length=160, required=False
    )
    contact_phone = forms.CharField(
        label="Telefone / WhatsApp", max_length=30, required=False
    )
    contact_role = forms.CharField(
        label="Cargo / função", max_length=80, required=False
    )
    photos = forms.ImageField(
        label="Fotos do serviço",
        required=False,
        widget=forms.ClearableFileInput(
            attrs={
                "accept": "image/jpeg,image/png,image/webp",
                "capture": "environment",
            }
        ),
    )
    change_assignee = forms.BooleanField(
        required=False, widget=forms.HiddenInput, initial=True
    )
    change_expected = forms.BooleanField(
        required=False, widget=forms.HiddenInput, initial=True
    )

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.apply()

    def clean_photos(self):
        file = self.cleaned_data.get("photos")
        if file and (
            file.size > 8 * 1024 * 1024
            or file.image.format not in ("JPEG", "PNG", "WEBP")
            or file.image.width * file.image.height > 20_000_000
        ):
            raise forms.ValidationError(
                "Envie uma imagem JPEG, PNG ou WebP de até 8 MB e 20 megapixels."
            )
        return file


class CloseForm(BootstrapMixin, forms.Form):
    reason = forms.CharField(label="Motivo da finalização", max_length=200)

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.apply()
