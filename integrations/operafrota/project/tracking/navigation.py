"""Preserve the source list across an episode's detail and update screens."""

from urllib.parse import urlencode, urlsplit, urlunsplit

from django.urls import Resolver404, get_script_prefix, resolve, reverse
from django.utils.http import url_has_allowed_host_and_scheme

RETURN_VIEWS = {"vehicles:list", "vehicles:deliveries", "suppliers:detail"}


def _return_path(value):
    if (
        not value
        or len(value) > 4096
        or not value.startswith("/")
        or value.startswith("//")
        or "\\" in value
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
        or not url_has_allowed_host_and_scheme(value, allowed_hosts=set())
    ):
        return None
    try:
        path = urlsplit(value).path
        prefix = get_script_prefix().rstrip("/")
        if prefix:
            if not path.startswith(prefix + "/"):
                return None
            path = path[len(prefix) :]
        if resolve(path).view_name not in RETURN_VIEWS:
            return None
    except (Resolver404, ValueError):
        return None
    return value


def _source_referer(request):
    value = request.META.get("HTTP_REFERER", "")
    if not url_has_allowed_host_and_scheme(
        value, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return None
    try:
        parts = urlsplit(value)
        return _return_path(
            urlunsplit(("", "", parts.path, parts.query, parts.fragment))
        )
    except ValueError:
        return None


def episode_navigation(request, episode):
    candidate = request.POST.get("return_to", request.GET.get("return_to"))
    source = (
        _return_path(candidate) if candidate is not None else _source_referer(request)
    )
    default = reverse("vehicles:list")
    source = source or default
    query = "?" + urlencode({"return_to": source}) if source != default else ""
    return {
        "return_to": source,
        "episode_detail_url": reverse("tracking:detail", args=[episode.pk]) + query,
        "episode_update_url": reverse("tracking:quick_update", args=[episode.pk])
        + query,
    }
