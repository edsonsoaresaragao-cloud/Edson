"""Shared portfolio boundaries for lists, direct URLs, updates and attachments."""

from django.db.models import Q


def visible_episodes(user):
    from tracking.models import Episode

    episodes = Episode.objects.all()
    if not user.has_perm("tracking.view_episode"):
        return episodes.none()
    if not user.has_perm("tracking.view_all_episodes"):
        episodes = episodes.filter(Q(supplier__owner=user) | Q(assigned_to=user))
    return episodes


def visible_suppliers(user):
    from vehicles.models import Supplier

    suppliers = Supplier.objects.all()
    if not user.has_perm("tracking.view_episode"):
        return suppliers.none()
    if not user.has_perm("tracking.view_all_episodes"):
        suppliers = suppliers.filter(
            Q(owner=user) | Q(episode__assigned_to=user, episode__is_deleted=False)
        ).distinct()
    return suppliers
