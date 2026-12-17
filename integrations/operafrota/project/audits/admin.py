from django.contrib import admin
from .models import AuditEvent


@admin.register(AuditEvent)
class AuditAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "action", "content_type", "object_id")
    readonly_fields = (
        "user",
        "action",
        "content_type",
        "object_id",
        "before",
        "after",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
