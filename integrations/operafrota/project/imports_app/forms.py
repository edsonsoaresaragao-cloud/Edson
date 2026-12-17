from django import forms


class UploadForm(forms.Form):
    file = forms.FileField(label="Arquivo .xlsx")
    segment = forms.ChoiceField(
        label="Segmento da importação",
        choices=[("GF", "GF / Gestão de Frotas"), ("RAC", "RAC / Locação diária")],
    )
    sheet = forms.CharField(label="Aba (opcional)", required=False, initial="")

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith(".xlsx"):
            raise forms.ValidationError("Envie um arquivo .xlsx.")
        if f.size > 15 * 1024 * 1024:
            raise forms.ValidationError("Arquivo excede 15 MB.")
        return f
