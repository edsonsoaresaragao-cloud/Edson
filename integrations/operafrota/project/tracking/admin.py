from django.contrib import admin
from .models import Episode, Update, Stage, Status, CriticalityParameter


@admin.register(Episode)
class EpisodeAdmin(admin.ModelAdmin):
    list_display = (
        "vehicle",
        "service_order",
        "status",
        "assigned_to",
        "entry_at",
        "closed_at",
    )
    list_filter = ("status", "region", "severity")
    search_fields = ("vehicle__plate", "service_order")


admin.site.register([Update, Stage, Status, CriticalityParameter])
