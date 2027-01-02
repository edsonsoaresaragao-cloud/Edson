"""Confirmed deliveries and next-day checks, always tied to the same plate and SS."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Exists, OuterRef, Subquery
from django.utils import timezone

from accounts.access import visible_episodes
from audits.models import AuditEvent
from .models import DeliveryConfirmation, Update
from .services import register_update


def with_delivery_flags(episodes):
    active = DeliveryConfirmation.objects.filter(
        episode_id=OuterRef("pk"),
        plate=OuterRef("vehicle__plate"),
        service_order=OuterRef("service_order"),
        segment=OuterRef("vehicle__segment"),
        confirmed_status_id=OuterRef("status_id"),
        prorrogated_at__isnull=False,
        resolved_at__isnull=True,
        episode__bi_present=True,
        episode__closed_at__isnull=True,
    )
    return episodes.annotate(delivery_prorrogated=Exists(active))


def confirmed_deliveries(episodes, today):
    records = DeliveryConfirmation.objects.filter(
        episode_id=OuterRef("pk"),
        confirmed_date=today,
        confirmed_at__lte=timezone.now(),
        confirmed_update__isnull=False,
    ).order_by("-confirmed_at", "-pk")
    return episodes.annotate(
        delivery_confirmed_at=Subquery(records.values("confirmed_at")[:1])
    ).filter(delivery_confirmed_at__isnull=False)


@transaction.atomic
def confirm_delivery(*, episode, user, **update_values):
    try:
        current = (
            visible_episodes(user).select_for_update()
            .select_related("vehicle", "status", "assigned_to")
            .get(pk=episode.pk, closed_at__isnull=True, vehicle__is_deleted=False)
        )
    except type(episode).DoesNotExist:
        raise ValidationError("O acompanhamento não está disponível para confirmação.")
    now = timezone.now()
    record, created = DeliveryConfirmation.objects.get_or_create(
        episode=current,
        confirmed_date=timezone.localtime(now).date(),
        defaults={
            "plate": current.vehicle.plate,
            "service_order": current.service_order,
            "segment": current.vehicle.segment,
            "confirmed_status": update_values.get("status") or current.status,
            "confirmed_supplier": current.supplier,
            "supplier_captured": True,
            "confirmed_at": now,
        },
    )
    if not created:
        return record.confirmed_update, False
    update = register_update(episode=current, user=user, **update_values)
    record.confirmed_update = update
    record.save(update_fields=["confirmed_update"])
    update.changes["delivery_confirmation"] = record.pk
    update.save(update_fields=["changes"])
    AuditEvent.log(
        user, "confirm_delivery", current, {},
        {
            "delivery_confirmation": record.pk,
            "confirmed_at": now.isoformat(),
            "plate": record.plate,
            "service_order": record.service_order,
        },
    )
    return update, True


@transaction.atomic
def reconcile_deliveries(job, segments, current_keys):
    from imports_app.first_bases import first_job_for_day
    from imports_app.models import ImportJob

    if job.state != ImportJob.State.DONE or not job.confirmed_at:
        return 0
    first = first_job_for_day(job)
    if first is None or first.pk != job.pk:
        return 0
    yesterday = timezone.localtime(job.confirmed_at).date() - timedelta(days=1)
    records = (
        DeliveryConfirmation.objects.select_for_update()
        .filter(
            confirmed_date=yesterday,
            checked_import__isnull=True,
            resolved_at__isnull=True,
            segment__in=segments,
        )
        .select_related("episode__vehicle", "episode__status", "episode__assigned_to")
    )
    extended = 0
    for record in records:
        episode = record.episode
        still_present = (
            episode.is_active
            and episode.bi_present
            and episode.vehicle.plate == record.plate
            and episode.service_order == record.service_order
            and episode.vehicle.segment == record.segment
            and episode.status_id == record.confirmed_status_id
            and (record.plate, record.service_order) in current_keys[record.segment]
        )
        record.checked_import = job
        if still_present:
            record.prorrogated_at = job.confirmed_at
            Update.objects.create(
                episode=episode,
                author=job.user,
                origin=Update.Origin.IMPORT,
                comment=(
                    f"Prorrogada: a placa {record.plate}, SS {record.service_order}, "
                    "permaneceu no monitoramento com o mesmo status na primeira "
                    "importação do dia seguinte à entrega confirmada. "
                    "Atenção à tratativa."
                ),
                status_before=episode.status,
                status_after=episode.status,
                assignee_before=episode.assigned_to,
                assignee_after=episode.assigned_to,
                expected_before=episode.expected_at,
                expected_after=episode.expected_at,
                changes={"delivery_prorogation": record.pk, "import_job": job.pk},
            )
            extended += 1
        else:
            record.resolved_at = job.confirmed_at
        record.save(update_fields=["checked_import", "prorrogated_at", "resolved_at"])
        AuditEvent.log(
            job.user, "check_delivery", episode, {},
            {
                "delivery_confirmation": record.pk,
                "import_job": job.pk,
                "prorrogated": still_present,
            },
        )
    return extended
