"""Weekly negotiated plates by technician, kept by effective Monday."""

from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.utils import timezone

from audits.models import AuditEvent
from .models import Technician, TechnicianWeeklyGoal
from .technician_directory import _require_admin

MAX_WEEKLY_GOAL = 99999
GOAL_ACTION = "technician.goal"


def week_start(day=None):
    day = day or timezone.localdate()
    return day - timedelta(days=day.weekday())


def with_weekly_goal(technicians, monday):
    return technicians.annotate(
        weekly_goal=Subquery(
            TechnicianWeeklyGoal.objects.filter(
                technician=OuterRef("pk"), valid_from__lte=monday
            )
            .order_by("-valid_from")
            .values("plates")[:1]
        )
    )


def effective_goal(technician, monday):
    return (
        TechnicianWeeklyGoal.objects.filter(
            technician=technician, valid_from__lte=monday
        )
        .order_by("-valid_from")
        .values_list("plates", flat=True)
        .first()
    )


def goal_changes(technician):
    events = list(
        AuditEvent.objects.filter(
            action=GOAL_ACTION,
            content_type=ContentType.objects.get_for_model(Technician),
            object_id=technician.pk,
        ).select_related("user")[:20]
    )
    for event in events:
        event.valid_from = date.fromisoformat(event.after["valid_from"])
    return events


@transaction.atomic
def set_weekly_goal(*, actor, technician, plates, valid_from=None):
    """Save an explicitly selected effective week, keeping later decisions and an audit."""
    _require_admin(actor)
    if plates is not None and (
        isinstance(plates, bool)
        or not isinstance(plates, int)
        or not 0 <= plates <= MAX_WEEKLY_GOAL
    ):
        raise ValidationError(
            {"weekly_goal": "Informe um número inteiro maior ou igual a zero."}
        )
    current_week = week_start()
    monday = week_start(valid_from) if valid_from else current_week
    if monday.year < 2000:
        raise ValidationError(
            {"goal_valid_from": "Informe uma semana a partir do ano 2000."}
        )
    Technician.objects.select_for_update().get(pk=technician.pk)
    current = (
        TechnicianWeeklyGoal.objects.filter(
            technician=technician, valid_from__lte=monday
        )
        .order_by("-valid_from")
        .first()
    )
    previous = current.plates if current else None
    if plates == previous and (
        plates is not None
        or current is not None
        or not TechnicianWeeklyGoal.objects.filter(
            technician=technician, valid_from__gt=monday, plates__isnull=False
        ).exists()
    ):
        return False
    TechnicianWeeklyGoal.objects.update_or_create(
        technician=technician,
        valid_from=monday,
        defaults={"plates": plates, "updated_by": actor},
    )
    AuditEvent.log(
        actor,
        GOAL_ACTION,
        technician,
        {"plates": previous},
        {"plates": plates, "valid_from": monday.isoformat()},
    )
    return True
