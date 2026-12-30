"""Normalize workbook CNPJs without truncating an invalid value into another entity."""

import math
import re

from django.db.models import Value
from django.db.models.functions import Replace


def unmasked_tax_expression(expression):
    for character in (".", "/", "-", " ", "\t", "\r", "\n", "\u00a0"):
        expression = Replace(expression, Value(character), Value(""))
    return expression


def normalize_tax_id(value):
    if isinstance(value, bool):
        return ""
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            return ""
        value = int(value)
    text = str(value if value is not None else "").strip()
    if not re.fullmatch(r"[0-9./\s-]+", text):
        return ""
    digits = re.sub(r"[^0-9]", "", text)
    if not digits or len(digits) > 14 or not int(digits):
        return ""
    return digits.zfill(14)
