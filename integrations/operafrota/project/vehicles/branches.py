"""Workbook branch names, display order and source recency."""

import re
from django.db.models import Q
from django.utils import timezone

from .filtering import search_text

BRANCH_ORDER = (
    "FUNILARIA/PINTURA",
    "OFICINA MECANICA",
    "CONCESSIONARIA",
    "INTERNALIZAÇÃO",
    "CENTRO DE MANUTENÇÃO",
    "SERVIÇO DE VIDRO",
    "CHAVEIRO",
)


def _words(value):
    return " ".join(re.findall(r"[a-z0-9]+", search_text(value)))


ALIASES = {
    **{_words(label): label for label in BRANCH_ORDER},
    **dict.fromkeys(
        ("funilaria pintura", "funilaria e pintura", "funilaria", "pintura"),
        BRANCH_ORDER[0],
    ),
    **dict.fromkeys(
        ("mecanica", "oficina de mecanica", "oficinas mecanicas"), BRANCH_ORDER[1]
    ),
    "concessionarias": BRANCH_ORDER[2],
    **dict.fromkeys(("interno", "internos", "fornecedor interno"), BRANCH_ORDER[3]),
    "centro manutencao": BRANCH_ORDER[4],
    **dict.fromkeys(
        (
            "vidro",
            "vidros",
            "auto vidros",
            "autovidros",
            "vidracaria",
            "servicos de vidro",
            "servico de vidros",
        ),
        BRANCH_ORDER[5],
    ),
    "chaveiros": BRANCH_ORDER[6],
}


def branch_label(value):
    cleaned = " ".join(value.split())
    return ALIASES.get(_words(cleaned), cleaned or "Ramo não informado")


def branch_key(value):
    return search_text(branch_label(value)) if value.strip() else "__none__"


def branch_sort(label):
    canonical = branch_label(label)
    return (
        (
            BRANCH_ORDER.index(canonical)
            if canonical in BRANCH_ORDER
            else len(BRANCH_ORDER)
        ),
        search_text(canonical),
    )


def activity_column(index):
    names = {
        "ramodeatividade",
        "ramoatividade",
        "ramo",
        "ramodeatividadefornecedor",
        "ramodeatividadedofornecedor",
    }
    return next(
        (column for column in index if "".join(_words(column).split()) in names), None
    )


def update_activity_branch(supplier, value, observed_at):
    value = " ".join(value.split())[:100]
    if not value:
        return False
    # Compare source dates in the UPDATE itself, including concurrent imports.
    changed = (
        supplier.__class__.objects.filter(pk=supplier.pk)
        .filter(
            Q(last_network_sync__isnull=True) | Q(last_network_sync__lte=observed_at),
            Q(activity_branch_synced_at__isnull=True)
            | Q(activity_branch_synced_at__lte=observed_at),
        )
        .exclude(activity_branch=value, activity_branch_synced_at=observed_at)
        .update(
            activity_branch=value,
            activity_branch_synced_at=observed_at,
            updated_at=timezone.now(),
        )
    )
    if not changed:
        return False
    supplier.activity_branch = value
    supplier.activity_branch_synced_at = observed_at
    return True
