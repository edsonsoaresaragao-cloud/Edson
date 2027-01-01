"""Read-only facts from the authorized episode and its supplier."""

from django.utils.formats import number_format
from vehicles.filtering import complete_tax_id, format_tax_id


def supplier_service_details(episode):
    tax = episode.supplier.tax_id if episode.supplier else ""
    return [
        {
            "label": "CNPJ Fornecedor",
            "value": format_tax_id(complete_tax_id(tax) or tax) or "—",
        },
        {"label": "Agência", "value": episode.bi_agency or "—"},
        {
            "label": "Grau de Complexidade",
            "value": episode.bi_service_complexity or "—",
        },
        {"label": "Serviço", "value": episode.main_service or "—"},
    ]


def rac_vehicle_details(episode):
    if episode.vehicle.segment != "RAC":
        return []

    def integer(value, suffix=""):
        return (
            "—"
            if value is None
            else number_format(value, decimal_pos=0, force_grouping=True) + suffix
        )

    tow = "—" if episode.bi_tow is None else "Rebocado" if episode.bi_tow else "Não"
    return [
        {"label": "Modelo", "value": episode.vehicle.model or "—", "wide": True},
        {"label": "Odômetro", "value": integer(episode.bi_odometer, " km")},
        {"label": "Teve reboque?", "value": tow},
        {"label": "Idade (Dias)", "value": integer(episode.bi_age_days)},
        {"label": "Desativar?", "value": episode.bi_deactivated or "—"},
        {"label": "Fipe", "value": episode.bi_fipe or "—"},
        {"label": "Grupo RAC", "value": episode.segment_detail or "—"},
        {
            "label": "Situação Anterior",
            "value": episode.bi_previous_situation or "—",
        },
        {
            "label": "Situação Atual",
            "value": episode.bi_current_situation or "—",
        },
        {
            "label": "Total Gasto em Manutenção",
            "value": (
                "—"
                if episode.bi_maintenance_total is None
                else "R$ "
                + number_format(
                    episode.bi_maintenance_total, decimal_pos=2, force_grouping=True
                )
            ),
            "wide": True,
        },
    ]
