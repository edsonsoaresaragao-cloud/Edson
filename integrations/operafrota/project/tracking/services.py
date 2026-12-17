from django.db import transaction
from django.utils import timezone
from audits.models import AuditEvent
from .models import Update, CriticalityParameter


@transaction.atomic
def register_update(
    *,
    episode,
    user,
    comment,
    status=None,
    assignee_marker=False,
    assignee=None,
    expected_marker=False,
    expected=None,
    next_action=None,
    origin="web",
    contact_name="",
    contact_phone="",
    contact_role=""
):
    before = {
        "status": episode.status_id,
        "assigned_to": episode.assigned_to_id,
        "expected_at": episode.expected_at.isoformat() if episode.expected_at else None,
    }
    old_status = episode.status
    old_assignee = episode.assigned_to
    old_expected = episode.expected_at
    if status:
        episode.status = status
        episode.stage = status.stage or episode.stage
    if assignee_marker:
        episode.assigned_to = assignee
    if expected_marker:
        episode.expected_at = expected
    if next_action is not None:
        episode.next_action_at = next_action
    episode.last_update_at = timezone.now()
    episode.save()
    after = {
        "status": episode.status_id,
        "assigned_to": episode.assigned_to_id,
        "expected_at": episode.expected_at.isoformat() if episode.expected_at else None,
    }
    up = Update.objects.create(
        episode=episode,
        author=user,
        comment=comment,
        origin=origin,
        status_before=old_status,
        status_after=episode.status,
        assignee_before=old_assignee,
        assignee_after=episode.assigned_to,
        expected_before=old_expected,
        expected_after=episode.expected_at,
        next_action_at=next_action,
        contact_name=contact_name,
        contact_phone=contact_phone,
        contact_role=contact_role,
        changes={"before": before, "after": after},
    )
    AuditEvent.log(user, "update", episode, before, after)
    return up


@transaction.atomic
def close_episode(episode, user, reason):
    before = {"closed_at": None}
    episode.closed_at = timezone.now()
    episode.closing_reason = reason
    episode.save(update_fields=["closed_at", "closing_reason", "updated_at"])
    AuditEvent.log(
        user,
        "close",
        episode,
        before,
        {"closed_at": episode.closed_at.isoformat(), "reason": reason},
    )


@transaction.atomic
def reopen_episode(episode, user, reason):
    before = {"closed_at": episode.closed_at.isoformat() if episode.closed_at else None}
    episode.closed_at = None
    episode.closing_reason = ""
    episode.save(update_fields=["closed_at", "closing_reason", "updated_at"])
    AuditEvent.log(
        user, "reopen", episode, before, {"closed_at": None, "reason": reason}
    )


def calculate_severity(episode):
    p = (
        CriticalityParameter.objects.filter(active=True).first()
        or CriticalityParameter()
    )
    now = timezone.now()
    hours = (now - (episode.last_update_at or episode.entry_at)).total_seconds() / 3600
    if (
        not episode.assigned_to
        or (episode.expected_at and episode.expected_at < now)
        or episode.status.is_critical
        or episode.days_idle >= p.red_days
        or hours >= p.stale_red_hours
    ):
        return "red"
    if episode.days_idle >= p.yellow_days or hours >= p.stale_yellow_hours:
        return "yellow"
    return "green"
