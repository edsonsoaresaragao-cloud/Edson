from django import forms
from suppliers.models import Technician
from suppliers.technician_directory import nde_regions
from suppliers.technician_goals import MAX_WEEKLY_GOAL, week_start


class WorkbookUploadForm(forms.Form):
    file = forms.FileField(label="Arquivo Excel (.xlsx)")

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith(".xlsx"):
            raise forms.ValidationError("Envie um arquivo .xlsx.")
        if f.size > 20 * 1024 * 1024:
            raise forms.ValidationError("Arquivo excede 20 MB.")
        return f


class SupplierReferenceForm(forms.Form):
    origin_region = forms.ModelChoiceField(
        label="NDE de origem do técnico", queryset=None, empty_label="Selecione o NDE"
    )
    technician = forms.ModelChoiceField(
        label="Técnico confirmado para esta base",
        queryset=Technician.objects.none(),
        empty_label="Selecione o técnico",
    )
    reason = forms.CharField(
        label="Motivo e fonte da confirmação",
        min_length=5,
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    revision = forms.CharField(widget=forms.HiddenInput)
    directory_revision = forms.CharField(widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["origin_region"].queryset = nde_regions()
        self.fields["technician"].queryset = Technician.objects.select_related(
            "origin_region"
        ).filter(origin_region__in=nde_regions())
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned = super().clean()
        technician, region = cleaned.get("technician"), cleaned.get("origin_region")
        if technician and region and technician.origin_region_id != region.pk:
            self.add_error("technician", "Selecione um técnico do NDE escolhido.")
        return cleaned


class TechnicianForm(forms.Form):
    name = forms.CharField(label="Nome do técnico", min_length=2, max_length=150)
    origin_region = forms.ModelChoiceField(
        label="NDE de origem", queryset=None, empty_label="Selecione o NDE"
    )
    weekly_goal = forms.IntegerField(
        label="Placas negociadas por semana",
        required=False,
        min_value=0,
        max_value=MAX_WEEKLY_GOAL,
        help_text="Meta em pares placa + SS concluídos. A mesma placa com duas SS conta duas vezes. Deixe vazio para ficar sem meta.",
        widget=forms.NumberInput(attrs={"step": "1", "inputmode": "numeric"}),
    )
    goal_valid_from = forms.DateField(
        label="Válida a partir da semana",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        help_text=(
            "Escolha qualquer dia da semana atual ou de uma semana futura; a meta vale "
            "a partir da segunda-feira, até ser alterada. Semanas anteriores não mudam."
        ),
    )
    revision = forms.CharField(widget=forms.HiddenInput, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["origin_region"].queryset = nde_regions()
        self.fields["goal_valid_from"].widget.attrs["min"] = week_start().isoformat()
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
