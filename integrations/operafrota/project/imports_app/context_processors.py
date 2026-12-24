from .models import ImportJob


def bi_import_status(request):
    if not request.user.is_authenticated:
        return {}
    latest = (
        ImportJob.objects.filter(state=ImportJob.State.DONE, confirmed_at__isnull=False)
        .order_by("-confirmed_at", "-pk")
        .values_list("confirmed_at", flat=True)
        .first()
    )
    return {"last_bi_import_at": latest}
