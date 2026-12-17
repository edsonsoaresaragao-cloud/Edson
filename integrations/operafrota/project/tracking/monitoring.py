from django.utils import timezone


def monitoring_state(episode, now=None):
    now = now or timezone.now()
    if not episode.last_update_at:
        return "unmonitored"
    if not episode.next_action_at or episode.next_action_at < now:
        return "overdue"
    return "on_time"
