from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone
from vehicles.models import SoftDelete
from vehicles.segments import SEGMENT_LABELS


class Stage(SoftDelete):
    name = models.CharField(max_length=100, unique=True)
    order = models.PositiveSmallIntegerField(default=0)
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Status(SoftDelete):
    name = models.CharField(max_length=100, unique=True)
    stage = models.ForeignKey(Stage, null=True, blank=True, on_delete=models.SET_NULL)
    is_critical = models.BooleanField(default=False)
    closes_case = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class CriticalityParameter(models.Model):
    name = models.CharField(max_length=80, unique=True)
    yellow_days = models.PositiveIntegerField(default=8)
    red_days = models.PositiveIntegerField(default=16)
    stale_yellow_hours = models.PositiveIntegerField(default=24)
    stale_red_hours = models.PositiveIntegerField(default=48)
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class Episode(SoftDelete):
    class Severity(models.TextChoices):
        LOW = "low", "Baixa"
        MEDIUM = "medium", "Média"
        HIGH = "high", "Alta"
        SEVERE = "severe", "Grave"

    vehicle = models.ForeignKey(
        "vehicles.Vehicle", on_delete=models.PROTECT, related_name="episodes"
    )
    service_order = models.CharField("SS", max_length=40, db_index=True)
    region = models.ForeignKey("vehicles.Region", on_delete=models.PROTECT)
    unit = models.ForeignKey(
        "vehicles.Unit", null=True, blank=True, on_delete=models.SET_NULL
    )
    supplier = models.ForeignKey(
        "vehicles.Supplier", null=True, blank=True, on_delete=models.SET_NULL
    )
    stage = models.ForeignKey(Stage, on_delete=models.PROTECT)
    status = models.ForeignKey(Status, on_delete=models.PROTECT)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_episodes",
    )
    main_service = models.CharField(max_length=100, blank=True)
    bi_idle_days = models.PositiveIntegerField(
        default=0, help_text="Tempo parado informado pelo BI"
    )
    bi_last_sync = models.DateTimeField(null=True, blank=True)
    bi_present = models.BooleanField(default=True, db_index=True)
    bi_vehicle_status = models.CharField(max_length=3, blank=True)
    bi_tow = models.BooleanField(null=True, blank=True)
    # Historical stage columns remain for migration and data compatibility.
    bi_primary_stage = models.CharField(max_length=180, blank=True)
    bi_secondary_stage = models.CharField(max_length=180, blank=True)
    bi_odometer = models.PositiveIntegerField(null=True, blank=True)
    bi_age_days = models.PositiveIntegerField(null=True, blank=True)
    bi_deactivated = models.CharField(max_length=180, blank=True)
    bi_fipe = models.CharField(max_length=180, blank=True)
    bi_previous_situation = models.CharField(max_length=180, blank=True)
    bi_current_situation = models.CharField(max_length=180, blank=True)
    bi_agency = models.CharField(max_length=180, blank=True)
    bi_service_complexity = models.CharField(max_length=180, blank=True)
    bi_maintenance_total = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True
    )
    segment_detail = models.CharField(max_length=80, blank=True)
    odometer = models.PositiveIntegerField(null=True, blank=True)
    service_order_type = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=2, blank=True)
    tracker_status = models.CharField(max_length=80, blank=True)
    last_position_at = models.DateTimeField(null=True, blank=True)
    armored = models.BooleanField(default=False)
    entry_at = models.DateTimeField(db_index=True)
    expected_at = models.DateTimeField(null=True, blank=True, db_index=True)
    next_action_at = models.DateTimeField(null=True, blank=True)
    last_update_at = models.DateTimeField(null=True, blank=True, db_index=True)
    closed_at = models.DateTimeField(null=True, blank=True, db_index=True)
    closing_reason = models.CharField(max_length=200, blank=True)
    severity = models.CharField(
        max_length=10, choices=Severity.choices, default=Severity.LOW, db_index=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_episodes",
    )

    class Meta:
        permissions = [
            ("reopen_episode", "Pode reabrir episódio"),
            ("view_all_episodes", "Pode ver todos os episódios"),
            ("export_episode", "Pode exportar episódios"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["vehicle", "service_order"],
                condition=Q(closed_at__isnull=True, is_deleted=False),
                name="unique_active_plate_ss",
            )
        ]
        indexes = [
            models.Index(fields=["status", "assigned_to"]),
            models.Index(fields=["entry_at", "closed_at"]),
        ]

    def save(self, *args, **kwargs):
        fields = kwargs.get("update_fields")
        check_status = self.pk and (
            fields is None or "status" in fields or "status_id" in fields
        )
        previous = (
            type(self).all_objects.filter(pk=self.pk).values_list("status_id", flat=True).first()
            if check_status else None
        )
        if previous is not None and previous != self.status_id:
            with transaction.atomic():
                result = super().save(*args, **kwargs)
                self.delivery_confirmations.filter(resolved_at__isnull=True).exclude(
                    confirmed_status_id=self.status_id
                ).update(
                    resolved_at=timezone.now()
                )
                return result
        return super().save(*args, **kwargs)

    @property
    def days_idle(self):
        return max(
            0, (timezone.localdate() - timezone.localtime(self.entry_at).date()).days
        )

    @property
    def operational_criticality(self):
        d = self.bi_idle_days or 0
        if d >= 60:
            return "severe"
        if d >= 30:
            return "high"
        if d >= 20:
            return "medium"
        return "low"

    @property
    def is_active(self):
        return not self.closed_at and not self.is_deleted

    def clean(self):
        if self.expected_at and self.expected_at < self.entry_at:
            raise ValidationError(
                {"expected_at": "A previsão não pode ser anterior à entrada."}
            )

    def __str__(self):
        return f"{self.vehicle.plate} / {self.service_order}"


class Update(models.Model):
    class Origin(models.TextChoices):
        WEB = "web", "Web"
        MOBILE = "mobile", "Celular"
        IMPORT = "import", "Importação"
        ADMIN = "admin", "Administração"

    episode = models.ForeignKey(
        Episode, on_delete=models.PROTECT, related_name="updates"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="tracking_updates",
    )
    comment = models.TextField()
    origin = models.CharField(max_length=10, choices=Origin.choices, default=Origin.WEB)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    status_before = models.ForeignKey(
        Status, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    status_after = models.ForeignKey(
        Status, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    assignee_before = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    assignee_after = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    expected_before = models.DateTimeField(null=True, blank=True)
    expected_after = models.DateTimeField(null=True, blank=True)
    next_action_at = models.DateTimeField(null=True, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    contact_name = models.CharField(
        "Pessoa contatada na oficina", max_length=160, blank=True
    )
    contact_phone = models.CharField("Telefone / WhatsApp", max_length=30, blank=True)
    contact_role = models.CharField("Cargo / função", max_length=80, blank=True)

    class Meta:
        ordering = ["-created_at"]
        default_permissions = ("add", "view")


class DailySnapshot(models.Model):
    segment = models.CharField(
        max_length=10,
        default="GF",
        choices=list(SEGMENT_LABELS.items()),
        db_index=True,
    )
    snapshot_date = models.DateField(db_index=True)
    stock = models.PositiveIntegerField(default=0)
    entries = models.PositiveIntegerField(default=0)
    exits = models.PositiveIntegerField(default=0)
    unchanged = models.PositiveIntegerField(default=0)
    returns = models.PositiveIntegerField(default=0)
    imported_at = models.DateTimeField(auto_now_add=True)
    attribution_captured = models.BooleanField(default=False)

    class Meta:
        ordering = ["-snapshot_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["snapshot_date", "segment"], name="uniq_snapshot_date_segment"
            )
        ]


class DailySnapshotItem(models.Model):
    snapshot = models.ForeignKey(
        DailySnapshot, on_delete=models.CASCADE, related_name="items"
    )
    plate = models.CharField(max_length=7)
    service_order = models.CharField(max_length=40)
    region = models.ForeignKey(
        "vehicles.Region", null=True, blank=True, on_delete=models.PROTECT
    )
    supplier = models.ForeignKey(
        "vehicles.Supplier", null=True, blank=True, on_delete=models.PROTECT
    )
    classification = models.CharField(
        max_length=12,
        choices=[("new", "Nova"), ("present", "Permaneceu"), ("return", "Retorno")],
        default="present",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["snapshot", "plate", "service_order"],
                name="uniq_snapshot_plate_ss",
            )
        ]
        indexes = [
            models.Index(fields=["plate", "service_order"], name="snapshot_plate_ss_idx")
        ]


class FirstDailySnapshot(models.Model):
    """Immutable first confirmed source used only by supplier evolution."""

    snapshot_date = models.DateField(db_index=True)
    segment = models.CharField(
        max_length=10, choices=list(SEGMENT_LABELS.items()), db_index=True
    )
    source = models.ForeignKey(
        "imports_app.ImportJob",
        on_delete=models.PROTECT,
        related_name="first_daily_bases",
    )
    stock = models.PositiveIntegerField(default=0)
    attribution_captured = models.BooleanField(default=False)

    class Meta:
        ordering = ["snapshot_date", "segment"]
        constraints = [
            models.UniqueConstraint(
                fields=["snapshot_date", "segment"], name="uniq_first_daily_segment"
            )
        ]


class FirstDailySnapshotItem(models.Model):
    snapshot = models.ForeignKey(
        FirstDailySnapshot, on_delete=models.CASCADE, related_name="items"
    )
    plate = models.CharField(max_length=7)
    service_order = models.CharField(max_length=40)
    region = models.ForeignKey(
        "vehicles.Region", null=True, blank=True, on_delete=models.PROTECT
    )
    supplier = models.ForeignKey(
        "vehicles.Supplier", null=True, blank=True, on_delete=models.PROTECT
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["snapshot", "plate", "service_order"],
                name="uniq_first_daily_plate_ss",
            )
        ]


class UpdatePhoto(models.Model):
    update = models.ForeignKey(Update, on_delete=models.PROTECT, related_name="photos")
    image = models.ImageField(upload_to="tracking/%Y/%m/%d/")
    caption = models.CharField("Descrição da foto", max_length=200, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        default_permissions = ("add", "view")


class DeliveryConfirmation(models.Model):
    confirmed_supplier = models.ForeignKey(
        "vehicles.Supplier", null=True, blank=True, on_delete=models.PROTECT,
        related_name="confirmed_deliveries",
    )
    supplier_captured = models.BooleanField(default=False)
    episode = models.ForeignKey(
        Episode, on_delete=models.PROTECT, related_name="delivery_confirmations"
    )
    confirmed_update = models.OneToOneField(
        Update, null=True, blank=True, on_delete=models.PROTECT,
        related_name="delivery_confirmation",
    )
    plate = models.CharField(max_length=7)
    service_order = models.CharField(max_length=40)
    segment = models.CharField(max_length=10, choices=list(SEGMENT_LABELS.items()))
    confirmed_status = models.ForeignKey(Status, on_delete=models.PROTECT, related_name="+")
    confirmed_at = models.DateTimeField(default=timezone.now, db_index=True)
    confirmed_date = models.DateField(db_index=True)
    checked_import = models.ForeignKey(
        "imports_app.ImportJob", null=True, blank=True, on_delete=models.PROTECT,
        related_name="checked_deliveries",
    )
    prorrogated_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-confirmed_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["episode", "confirmed_date"], name="uniq_delivery_episode_day"
            )
        ]
        indexes = [
            models.Index(fields=["plate", "service_order"], name="delivery_plate_ss_idx")
        ]
