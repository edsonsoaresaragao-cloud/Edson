"""Private SMTP configuration codec; values are never shell or dotenv expressions."""

import base64
import binascii
import json
import re

FIELDS = {"host", "port", "user", "password", "sender"}
ENV_KEY = "OPERAFROTA_SMTP_SECRET_B64"


def validate_config(config):
    if not isinstance(config, dict) or set(config) != FIELDS:
        raise ValueError("Configuração SMTP incompleta.")
    for field in ["host", "user", "password", "sender"]:
        value = config[field]
        if (
            not isinstance(value, str)
            or not value
            or len(value) > 4096
            or any(ord(c) < 32 or ord(c) == 127 for c in value)
        ):
            raise ValueError("Confira o campo SMTP: " + field + ".")
    host = config["host"]
    if (
        len(host) > 253
        or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", host)
        or any(
            not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
            for label in host.split(".")
        )
    ):
        raise ValueError("Informe somente o hostname SMTP, sem https:// ou caminho.")
    port = config["port"]
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Porta SMTP inválida.")
    sender = config["sender"]
    if (
        len(sender) > 254
        or not sender.isascii()
        or not re.fullmatch(
            r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}",
            sender,
        )
    ):
        raise ValueError("Informe um endereço de e-mail remetente válido.")
    return dict(config)


def encode_config(config):
    validated = validate_config(config)
    payload = json.dumps(validated, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    return base64.b64encode(payload).decode("ascii")


def decode_config(encoded):
    try:
        if not isinstance(encoded, str) or not encoded or len(encoded) > 24576:
            raise ValueError
        config = json.loads(base64.b64decode(encoded, validate=True).decode("utf-8"))
        return validate_config(config)
    except (ValueError, UnicodeError, binascii.Error):
        raise ValueError(
            "Configuração privada de e-mail inválida. Execute: bash scripts/operafrota.sh email"
        ) from None
