from django.conf import settings
from django.db import models
from django.core.validators import RegexValidator


class SupplierVisit(models.Model):
    supplier = models.ForeignKey(
        "vehicles.Supplier", on_delete=models.PROTECT, related_name="visits"
    )
    visited_at = models.DateField("data da visita", db_index=True)
    visited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="supplier_visits",
    )
    visit_type = models.CharField(
        max_length=20,
        choices=[("presencial", "Presencial"), ("remota", "Remota")],
        default="presencial",
    )
    notes = models.TextField("observações", blank=True)
    nps_discussed = models.BooleanField("NPS discutido", default=False)
    action = models.TextField("ação combinada", blank=True)
    action_owner = models.CharField("responsável pela ação", max_length=120, blank=True)
    action_due = models.DateField("prazo da ação", null=True, blank=True)
    vehicle_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-visited_at", "-created_at"]
        permissions = [("view_all_visits", "Pode ver todas as visitas")]


class NPSSnapshot(models.Model):
    supplier = models.ForeignKey(
        "vehicles.Supplier", on_delete=models.PROTECT, related_name="nps_snapshots"
    )
    reference_period = models.DateField(db_index=True)
    nps = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    responses = models.PositiveIntegerField(default=0)
    promoters = models.PositiveIntegerField(default=0)
    neutrals = models.PositiveIntegerField(default=0)
    detractors = models.PositiveIntegerField(default=0)
    imported_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-reference_period"]
        constraints = [
            models.UniqueConstraint(
                fields=["supplier", "reference_period"], name="uniq_supplier_nps_period"
            )
        ]


class NPSResponse(models.Model):
    supplier = models.ForeignKey(
        "vehicles.Supplier", on_delete=models.PROTECT, related_name="nps_responses"
    )
    response_date = models.DateField(db_index=True)
    score = models.PositiveSmallIntegerField(db_index=True)
    comment = models.TextField(blank=True)
    service_order = models.CharField(max_length=40, blank=True)
    plate = models.CharField(max_length=7, blank=True)
    normalized_plate = models.CharField(max_length=7, blank=True, db_index=True)
    segment = models.CharField(max_length=80, blank=True)
    service = models.CharField(max_length=120, blank=True)
    survey_type = models.CharField(max_length=100, blank=True)
    origin = models.CharField(max_length=100, blank=True)
    cluster = models.CharField(max_length=100, blank=True)
    source_key = models.CharField(max_length=64, unique=True)
    imported_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-response_date", "-id"]
        indexes = [
            models.Index(fields=["supplier", "response_date"]),
            models.Index(fields=["score"]),
        ]

    @property
    def classification(self):
        if self.score >= 9:
            return "Promotor"
        if self.score >= 7:
            return "Neutro"
        return "Detrator"


class NPSImportBatch(models.Model):
    source_name = models.CharField(max_length=255)
    imported_at = models.DateTimeField(auto_now_add=True, db_index=True)
    responses = models.ManyToManyField(NPSResponse, related_name="import_batches")

    class Meta:
        ordering = ["-imported_at", "-pk"]


class SupplierNPSCatalog(models.Model):
    supplier = models.OneToOneField(
        "vehicles.Supplier", on_delete=models.PROTECT, related_name="nps_catalog"
    )
    display_name = models.CharField(max_length=180)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=2, blank=True)
    district = models.CharField(max_length=80, blank=True)
    owner_name = models.CharField(max_length=150, blank=True)
    source_name = models.CharField(max_length=255)
    imported_at = models.DateTimeField()
    import_batch = models.ForeignKey(
        NPSImportBatch,
        on_delete=models.PROTECT,
        related_name="catalog_entries",
        null=True,
        blank=True,
    )
    plate_count = models.PositiveIntegerField(default=0)
    latest_reference_period = models.DateField(null=True, blank=True)
    latest_nps = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    latest_nps_responses = models.PositiveIntegerField(default=0)


class SupplierImportSource(models.Model):
    """Latest confirmed daily workbook metadata; original files remain on ImportJob."""

    supplier = models.OneToOneField(
        "vehicles.Supplier", on_delete=models.PROTECT, related_name="import_source"
    )
    import_job = models.ForeignKey("imports_app.ImportJob", on_delete=models.PROTECT)
    observed_at = models.DateTimeField(db_index=True)
    sheet = models.CharField(max_length=255)
    row_numbers = models.JSONField(default=list)
    display_name = models.CharField(max_length=180, blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=2, blank=True)
    districts = models.JSONField(default=list)
    activity_branch = models.CharField(max_length=100, blank=True)
    technician_name = models.CharField(max_length=150, blank=True)
    technician_candidates = models.JSONField(default=list)


class Technician(models.Model):
    name = models.CharField("Nome do técnico", max_length=150)
    name_key = models.CharField(max_length=300, editable=False)
    origin_region = models.ForeignKey(
        "vehicles.Region", on_delete=models.PROTECT, related_name="technicians"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["origin_region__code", "name", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["origin_region", "name_key"], name="uniq_technician_origin_name"
            )
        ]

    def __str__(self):
        return f"{self.name} · {self.origin_region.code}"


class TechnicianAlias(models.Model):
    """Retain source spellings' identities when an administrator edits a technician."""

    technician = models.ForeignKey(
        Technician, on_delete=models.PROTECT, related_name="aliases"
    )
    origin_region = models.ForeignKey("vehicles.Region", on_delete=models.PROTECT)
    name_key = models.CharField(max_length=300)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["origin_region", "name_key"],
                name="uniq_technician_source_alias",
            )
        ]


class TechnicianWeeklyGoal(models.Model):
    """Negotiated plates per week, effective from a Monday until a later entry."""

    technician = models.ForeignKey(
        Technician, on_delete=models.PROTECT, related_name="weekly_goals"
    )
    valid_from = models.DateField("Válida a partir da semana")
    # Null ends a previous goal without rewriting the weeks it covered.
    plates = models.PositiveIntegerField(
        "Placas negociadas por semana", null=True, blank=True
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="technician_goal_changes",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["technician_id", "valid_from"]
        constraints = [
            models.UniqueConstraint(
                fields=["technician", "valid_from"], name="uniq_technician_goal_week"
            )
        ]


class SupplierTechnicianReference(models.Model):
    automatically_linked = models.BooleanField(default=False)
    tax_id = models.CharField(
        max_length=14,
        unique=True,
        validators=[RegexValidator(r"^[0-9]{14}$", "Informe um CNPJ de 14 dígitos.")],
    )
    technician_name = models.CharField(max_length=150)
    technician = models.ForeignKey(
        Technician,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="supplier_references",
    )
    reason = models.CharField(max_length=500)
    source_fingerprint = models.CharField(max_length=64)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="supplier_reference_reviews",
    )
    reviewed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["tax_id"]
