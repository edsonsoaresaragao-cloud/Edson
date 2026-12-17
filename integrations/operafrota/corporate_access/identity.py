from django.core.exceptions import ValidationError
from django.core.validators import validate_email


def corporate_email(value):
    value = str(value).strip().lower()
    validate_email(value)
    if (
        not value.isascii()
        or value.count("@") != 1
        or value.rsplit("@", 1)[1] != "localiza.com"
    ):
        raise ValidationError("Use seu endereço de e-mail @localiza.com.")
    return value
