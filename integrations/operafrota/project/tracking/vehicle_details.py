"""Read-only RAC/ZARP facts from the authorized episode's imported fields."""

from django.utils.formats import number_format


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
        {"label": "Fipe", "value": episode.bi_fipe or "—", "wide": True},
        {
            "label": "Situação Anterior",
            "value": episode.bi_previous_situation or "—",
            "wide": True,
        },
        {
            "label": "Situação Atual",
            "value": episode.bi_current_situation or "—",
            "wide": True,
        },
    ]
