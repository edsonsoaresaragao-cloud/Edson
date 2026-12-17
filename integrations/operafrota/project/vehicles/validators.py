import re
from django.core.exceptions import ValidationError


def normalize_plate(value):
    value = re.sub(r"[^A-Za-z0-9]", "", value or "").upper()
    if not re.fullmatch(r"[A-Z]{3}[0-9][A-Z0-9][0-9]{2}", value):
        raise ValidationError("Informe uma placa brasileira válida com 7 caracteres.")
    return value
