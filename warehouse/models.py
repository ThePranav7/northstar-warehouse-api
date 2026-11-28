from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        AUDITOR = "AUDITOR", "Auditor"
        TECHNICIAN = "TECHNICIAN", "Technician"

    role = models.CharField(max_length=16, choices=Role.choices, default=Role.TECHNICIAN)


class WarehouseLocation(models.Model):
    code = models.CharField(max_length=2, unique=True)
    is_transfer = models.BooleanField(default=False)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.code


class Pallet(models.Model):
    pallet_number = models.CharField(max_length=48)
    barcode = models.CharField(max_length=64)
    product_name = models.CharField(max_length=120)
    quantity = models.PositiveIntegerField()
    location = models.OneToOneField(
        WarehouseLocation, null=True, blank=True, on_delete=models.PROTECT,
        related_name="pallet",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["pallet_number"]
        constraints = [
            models.UniqueConstraint(Lower("pallet_number"), name="pallet_number_ci_unique"),
            models.UniqueConstraint(Lower("barcode"), name="pallet_barcode_ci_unique"),
        ]


class PalletMovement(models.Model):
    class Action(models.TextChoices):
        LOAD = "LOAD", "Loaded"
        UNLOAD = "UNLOAD", "Unloaded"

    pallet = models.ForeignKey(Pallet, on_delete=models.SET_NULL, null=True, related_name="movements")
    pallet_number = models.CharField(max_length=48)
    product_name = models.CharField(max_length=120)
    quantity = models.PositiveIntegerField()
    action = models.CharField(max_length=8, choices=Action.choices)
    from_location = models.CharField(max_length=2, blank=True)
    to_location = models.CharField(max_length=2, blank=True)
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name="warehouse_movements")
    occurred_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at", "-id"]


class OccupancySnapshot(models.Model):
    day = models.DateField(unique=True)
    occupied_count = models.PositiveSmallIntegerField()
    source = models.CharField(max_length=20, default="synthetic")

    class Meta:
        ordering = ["day"]


class Shuttle(models.Model):
    identifier = models.CharField(max_length=32, unique=True)
    status = models.CharField(max_length=24, default="IDLE")
    battery_percent = models.PositiveSmallIntegerField(default=100)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.identifier
