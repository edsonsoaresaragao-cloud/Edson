"""Read secondary stages directly from the latest confirmed GF source files."""

from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from django.core.cache import cache
from django.utils import timezone

from .models import ImportJob
from .recovery import read_confirmed_job


def _source_stages(job):
    key = f"operafrota:gf-stages:v2:{job.pk}:{job.confirmed_at.isoformat()}"
    result = cache.get(key)
    if result is not None:
        return result
    try:
        data = read_confirmed_job(job)
    except (OSError, ValueError, KeyError, TypeError, EOFError, BadZipFile, ParseError):
        return None
    result = {
        "segments": data["segments"],
        "stages": {
            (segment, plate, order): (
                details["bi_secondary_stage"],
                data["rows"][segment][plate, order][1],
            )
            for segment in data["segments"]
            for (plate, order), details in data["vehicle_details"][segment].items()
        },
    }
    cache.set(key, result, timeout=300)
    return result


def confirmed_gf_secondary_stages(segments):
    """Return stage/CNPJ pairs for matching to authorized plate/SS/provider rows."""
    remaining = set(segments) & {"GF", "MEOO"}
    result = {}
    if not remaining:
        return result
    jobs = ImportJob.objects.filter(
        segment="GF", state=ImportJob.State.DONE, confirmed_at__lte=timezone.now()
    ).order_by("-confirmed_at", "-pk")
    for job in jobs.iterator(chunk_size=100):
        declared = job.summary.get("segments")
        candidates = (
            remaining & set(declared)
            if isinstance(declared, list)
            else remaining.copy()
        )
        if not candidates:
            continue
        source = _source_stages(job)
        if source is None:
            # An unreadable latest source must not resurrect older stages.
            remaining.difference_update(candidates)
        else:
            for key, value in source["stages"].items():
                if key[0] in remaining:
                    result[key] = value
            remaining.difference_update(source["segments"])
        if not remaining:
            break
    return result
