from django.db import models
from django.conf import settings
from django.core.validators import RegexValidator
from .validators import normalize_plate
from .segments import SEGMENT_LABELS


class ActiveManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)


class SoftDelete(models.Model):
    is_deleted = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True


class Region(SoftDelete):
    name = models.CharField(max_length=80, unique=True)
    code = models.CharField(max_length=20, unique=True)

    def __str__(self):
        return self.code


class Unit(SoftDelete):
    name = models.CharField(max_length=100)
    city = models.CharField(max_length=100)
    region = models.ForeignKey(Region, on_delete=models.PROTECT, related_name="units")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["name", "region"], name="uniq_unit_region")
        ]

    def __str__(self):
        return f"{self.name} - {self.city}"


class Supplier(SoftDelete):
    tax_id = models.CharField(
        "CNPJ",
        max_length=14,
        unique=True,
        validators=[RegexValidator(r"^\d{14}$", "CNPJ deve ter 14 dígitos.")],
    )
    legal_name = models.CharField(max_length=180)
    display_name = models.CharField(max_length=140)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=2, blank=True)
    region = models.ForeignKey(Region, null=True, blank=True, on_delete=models.SET_NULL)
    network_status = models.CharField(max_length=30, blank=True)
    activity_branch = models.CharField(max_length=100, blank=True)
    activity_branch_synced_at = models.DateTimeField(null=True, blank=True)
    capacity = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    occupancy = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="owned_suppliers",
    )
    owner_source_name = models.CharField(max_length=150, blank=True)
    owner_manual = models.BooleanField(default=False)
    last_network_sync = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["display_name"])]

    def __str__(self):
        return self.display_name


class Vehicle(SoftDelete):
    class Segment(models.TextChoices):
        GF = "GF", "GF"
        MEOO = "MEOO", SEGMENT_LABELS["MEOO"]
        RAC = "RAC", "RAC"

    plate = models.CharField(max_length=7, unique=True, db_index=True)
    model = models.CharField(max_length=180, blank=True)
    segment = models.CharField(max_length=10, choices=Segment.choices)
    customer_name = models.CharField(max_length=180, blank=True)
    customer_phone = models.CharField(max_length=20, blank=True)
    has_reserve_car = models.BooleanField(default=False)

    def clean(self):
        self.plate = normalize_plate(self.plate)

    def save(self, *a, **k):
        self.clean()
        return super().save(*a, **k)

    def __str__(self):
        return self.plate
