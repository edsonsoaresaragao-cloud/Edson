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
