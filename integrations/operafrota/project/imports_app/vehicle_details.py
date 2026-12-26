"""Vehicle details and imported stages from confirmed source workbooks."""

import re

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
}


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
    }
