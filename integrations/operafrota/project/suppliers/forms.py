from django import forms
from .models import SupplierVisit


class VisitForm(forms.ModelForm):
    class Meta:
        model = SupplierVisit
        fields = [
            "supplier",
            "visited_at",
            "visit_type",
            "notes",
            "nps_discussed",
            "action",
            "action_owner",
            "action_due",
        ]
        widgets = {
            "visited_at": forms.DateInput(attrs={"type": "date"}),
            "action_due": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
            "action": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        for f in self.fields.values():
            f.widget.attrs["class"] = (
                "form-control"
                if not isinstance(f.widget, forms.CheckboxInput)
                else "form-check-input"
            )


class SupplierOwnerForm(forms.ModelForm):
    class Meta:
        from vehicles.models import Supplier

        model = Supplier
        fields = ["owner"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["owner"].queryset = self.fields["owner"].queryset.filter(
            is_active=True
        )
        self.fields["owner"].widget.attrs["class"] = "form-select"
