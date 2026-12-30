from django import forms

from .models import ImportJob


class UploadForm(forms.Form):
    file = forms.FileField(label="Arquivo .xlsx")
    segment = forms.ChoiceField(
        label="Segmento da importação",
        choices=[("GF", "GF / Gestão de Frotas"), ("RAC", "RAC / Locação diária")],
    )

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith(".xlsx"):
            raise forms.ValidationError("Envie um arquivo .xlsx.")
        if f.size > 15 * 1024 * 1024:
            raise forms.ValidationError("Arquivo excede 15 MB.")
        return f


class InvalidateImportsForm(forms.Form):
    jobs = forms.ModelMultipleChoiceField(
        queryset=ImportJob.objects.filter(
            state__in=(ImportJob.State.DONE, ImportJob.State.INVALIDATED),
            confirmed_at__isnull=False,
        ),
        label="Importações",
        error_messages={
            "required": "Selecione as importações que devem ser desconsideradas."
        },
    )
    reason = forms.CharField(
        label="Motivo",
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
    )
