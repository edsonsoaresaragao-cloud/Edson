from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from django import template

register = template.Library()


@register.filter
def nps_br(value):
    if value is None or value == "":
        return "-"
    try:
        rounded = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return (
            format(rounded, "f").rstrip("0").rstrip(".")
            if "." in format(rounded, "f")
            else format(rounded, "f")
        ).replace(".", ",")
    except (InvalidOperation, ValueError, TypeError):
        return "-"
