"""Vehicle details and imported stages from confirmed source workbooks."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from vehicles.filtering import search_text

HEADERS = {
    "model": ("modelo", "modeloveiculo", "modelodoveiculo", "descricaomodelo"),
    "status": (
        "codigosituacaoveiculo",
        "codigosituacao",
        "codigodasituacao",
        "codsituacao",
        "situacaodoveiculo",
        "situacaoveiculo",
        "situacaorac",
        "situacao",
    ),
    "tow": ("tevereboque",),
    "primary_stage": ("etapaprimaria",),
    "secondary_stage": ("etapasecundaria",),
    "odometer": ("odometro", "quilometragem", "km"),
    "age_days": ("idadedias", "idadeemdias"),
    "deactivated": ("desativado",),
    "fipe": ("fipe", "valorfipe", "codigofipe"),
    "previous_situation": ("situacaoanterior",),
    "current_situation": ("situacaoatual",),
}

IMPORTED_DETAIL_FIELDS = (
    "bi_vehicle_status",
    "bi_tow",
    "bi_primary_stage",
    "bi_secondary_stage",
    "bi_odometer",
    "bi_age_days",
    "bi_deactivated",
    "bi_fipe",
    "bi_previous_situation",
    "bi_current_situation",
)


def detail_columns(index):
    normalized = {
        re.sub(r"[^a-z0-9]", "", search_text(str(header))): position
        for header, position in index.items()
    }
    return {
        field: next((normalized[name] for name in names if name in normalized), None)
        for field, names in HEADERS.items()
    }


def situation_code(value):
    if isinstance(value, bool) or value is None:
        return ""
    match = re.fullmatch(
        r"([0-9]{1,3})(?:[.,]0+)?(?:\s*[-–—:]\s*.+)?", str(value).strip()
    )
    return str(int(match[1])) if match else ""


def tow_flag(value):
    if isinstance(value, bool):
        return value
    if value == 1:
        return True
    if value == 0:
        return False
    text = search_text(str(value or "")).strip()
    if text in {"sim", "s", "true", "verdadeiro", "1"}:
        return True
    if text in {"nao", "n", "false", "falso", "0"}:
        return False
    return None


def source_text(value, limit=180):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Sim" if value else "Não"
    if isinstance(value, (date, datetime)):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, (int, float, Decimal)):
        try:
            number = Decimal(str(value))
            if not number.is_finite():
                return ""
            value = format(number, "f")
            if "." in value:
                value = value.rstrip("0").rstrip(".")
        except InvalidOperation:
            return ""
    return " ".join(str(value).split())[:limit]


def nonnegative_integer(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip()
        if re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3})+(?:,0+)?", value):
            value = value.replace(".", "")
        value = value.replace(",", ".")
    try:
        number = Decimal(str(value))
        if (
            number.is_finite()
            and number == number.to_integral_value()
            and 0 <= number <= 2147483647
        ):
            return int(number)
    except InvalidOperation:
        pass
    return None


def deactivated_text(value):
    flag = tow_flag(value)
    return ("Sim" if flag else "Não") if flag is not None else source_text(value)


def read_vehicle_details(row, columns):
    def value(field):
        position = columns[field]
        return row[position] if position is not None and position < len(row) else None

    return {
        "model": " ".join(str(value("model") or "").split())[:180],
        "bi_vehicle_status": situation_code(value("status")),
        "bi_tow": tow_flag(value("tow")),
        "bi_primary_stage": " ".join(str(value("primary_stage") or "").split())[:180],
        "bi_secondary_stage": " ".join(str(value("secondary_stage") or "").split())[
            :180
        ],
        "bi_odometer": nonnegative_integer(value("odometer")),
        "bi_age_days": nonnegative_integer(value("age_days")),
        "bi_deactivated": deactivated_text(value("deactivated")),
        "bi_fipe": source_text(value("fipe")),
        "bi_previous_situation": source_text(value("previous_situation")),
        "bi_current_situation": source_text(value("current_situation")),
    }
