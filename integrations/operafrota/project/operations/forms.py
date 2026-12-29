from django import forms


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
    technician_name = forms.CharField(
        label="Técnico confirmado para esta base", min_length=2, max_length=150
    )
    reason = forms.CharField(
        label="Motivo e fonte da confirmação",
        min_length=5,
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    revision = forms.CharField(widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
