"""Status choices and queries scoped to the authorized monitoring portfolio."""

from django.urls import reverse

from .filtering import parameter_query, parameter_values, search_text

PRESERVED_KEYS = (
    "q",
    "regiao",
    "tecnico",
    "fornecedor",
    "segmento",
    "criticidade",
    "ordem",
    "finalizada",
)


def status_id(value):
    if value.isascii() and value.isdecimal() and len(value) <= 19:
        number = int(value)
        if 0 < number <= 2**63 - 1:
            return number
    return None


def status_selections(params):
    return list(
        dict.fromkeys(
            str(number) if (number := status_id(value)) else value
            for value in parameter_values(params, "status")
        )
    )


def filter_statuses(episodes, params):
    selected = status_selections(params)
    if selected:
        episodes = episodes.filter(
            status_id__in=[number for value in selected if (number := status_id(value))]
        )
    return episodes


def status_filter_context(scope, candidates, params, view_name):
    preserved_keys = (
        tuple(key for key in PRESERVED_KEYS if key not in ("criticidade", "finalizada"))
        if view_name == "vehicles:deliveries"
        else PRESERVED_KEYS
    )
    selected = status_selections(params)
    choices = {
        str(pk): name
        for pk, name in candidates.order_by()
        .values_list("status_id", "status__name")
        .distinct()
    }
    missing = [value for value in selected if value not in choices]
    # Do not resolve unknown IDs through the global Status table.
    known = (
        dict(
            scope.filter(
                status_id__in=[
                    number for value in missing if (number := status_id(value))
                ]
            )
            .order_by()
            .values_list("status_id", "status__name")
            .distinct()
        )
        if missing
        else {}
    )
    for value in missing:
        choices[value] = known.get(status_id(value), "Status indisponível")
    options = [
        {"value": value, "label": label, "selected": value in selected}
        for value, label in sorted(
            choices.items(), key=lambda item: (search_text(item[1]), item[0])
        )
    ]
    query = parameter_query(params, preserved_keys)
    return {
        "status_filter_options": options,
        "status_filter_values": selected,
        "status_filter_labels": [
            option["label"] for option in options if option["selected"]
        ],
        "status_form_parameters": [
            (key, value)
            for key in preserved_keys
            for value in parameter_values(params, key)
        ],
        "clear_status_filter_url": reverse(view_name) + ("?" + query if query else ""),
    }
