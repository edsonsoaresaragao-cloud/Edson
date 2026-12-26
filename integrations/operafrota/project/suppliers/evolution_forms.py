from datetime import date, timedelta

from django import forms
from django.utils import timezone


class EvolutionPeriodForm(forms.Form):
    semana = forms.DateField(
        label="Semana de referência",
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        error_messages={"invalid": "Informe uma data válida para a semana."},
    )
    mes = forms.DateField(
        label="Mês do histórico",
        input_formats=["%Y-%m"],
        widget=forms.DateInput(format="%Y-%m", attrs={"type": "month"}),
        error_messages={"invalid": "Informe um mês válido no formato AAAA-MM."},
    )

    def __init__(self, params, *args, **kwargs):
        self.today = timezone.localdate()
        monday = self.today - timedelta(days=self.today.weekday())
        super().__init__(
            data={
                "semana": params.get("semana", monday.isoformat()),
                "mes": params.get("mes", self.today.strftime("%Y-%m")),
            },
            *args,
            **kwargs,
        )
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
        self.fields["semana"].widget.attrs["max"] = (
            monday + timedelta(days=6)
        ).isoformat()
        self.fields["mes"].widget.attrs["max"] = self.today.strftime("%Y-%m")

    def clean_semana(self):
        value = self.cleaned_data["semana"]
        monday = value - timedelta(days=value.weekday())
        if monday > self.today:
            raise forms.ValidationError(
                "Escolha a semana atual ou uma semana anterior."
            )
        return monday

    def clean_mes(self):
        value = self.cleaned_data["mes"]
        if value < date(2, 1, 1) or value > self.today.replace(day=1):
            raise forms.ValidationError(
                "Escolha o mês atual ou um mês anterior válido."
            )
        return value
