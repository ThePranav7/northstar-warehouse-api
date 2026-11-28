import os
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from warehouse.models import OccupancySnapshot, Pallet, PalletMovement, Shuttle, User, WarehouseLocation
from warehouse.views import current_occupancy, record_today_snapshot


DEMO_USERS = [
    ("ADMIN", "EVAL_ADMIN_USERNAME", "EVAL_ADMIN_PASSWORD", "demo_admin"),
    ("AUDITOR", "EVAL_AUDITOR_USERNAME", "EVAL_AUDITOR_PASSWORD", "demo_auditor"),
    ("TECHNICIAN", "EVAL_TECHNICIAN_USERNAME", "EVAL_TECHNICIAN_PASSWORD", "demo_technician"),
]

SAMPLE_PALLETS = [
    ("PAL-1001", "8901001001001", "Industrial fasteners", 48, "A2"),
    ("PAL-1002", "8901001001002", "Safety gloves", 120, "B2"),
    ("PAL-1003", "8901001001003", "Packing cartons", 36, "C3"),
    ("PAL-1004", "8901001001004", "Hydraulic fittings", 64, "D3"),
    ("PAL-1005", "8901001001005", "Work lamps", 18, "E4"),
    ("PAL-1006", "8901001001006", "Cable reels", 12, "B4"),
]


class Command(BaseCommand):
    help = "Idempotently create/update evaluation users and synthetic warehouse data."

    @transaction.atomic
    def handle(self, *args, **options):
        credentials = []
        for role, user_key, password_key, default_username in DEMO_USERS:
            username = os.environ.get(user_key, default_username).strip()
            password = os.environ.get(password_key, "")
            if not username:
                raise CommandError(f"{user_key} must not be empty.")
            if not 12 <= len(password) <= 128 or any(char.isspace() for char in password):
                raise CommandError(f"{password_key} must be 12–128 characters with no whitespace.")
            credentials.append((role, username, password))
        if len({password for _, _, password in credentials}) != len(credentials):
            raise CommandError("Each evaluation account must use a different password.")

        for column in "ABCDE":
            for row in range(1, 6):
                code = f"{column}{row}"
                WarehouseLocation.objects.get_or_create(code=code, defaults={"is_transfer": code == "A1"})
        # Repair A1 if an older local database was created before the transfer marker existed.
        WarehouseLocation.objects.filter(code="A1").update(is_transfer=True)
        WarehouseLocation.objects.exclude(code="A1").update(is_transfer=False)

        for role, username, password in credentials:
            user, created = User.objects.get_or_create(username=username, defaults={"role": role, "is_active": True})
            user.role = role
            user.is_active = True
            user.set_password(password)
            user.save()
        Shuttle.objects.get_or_create(identifier="SH-01", defaults={"status": "IDLE", "battery_percent": 84})

        for pallet_number, barcode, product, quantity, code in SAMPLE_PALLETS:
            location = WarehouseLocation.objects.get(code=code)
            if Pallet.objects.filter(pallet_number__iexact=pallet_number).exists():
                continue
            if Pallet.objects.filter(location=location, is_active=True).exists():
                continue
            pallet = Pallet.objects.create(
                pallet_number=pallet_number, barcode=barcode, product_name=product,
                quantity=quantity, location=location,
            )
            PalletMovement.objects.create(
                pallet=pallet, pallet_number=pallet.pallet_number, product_name=pallet.product_name,
                quantity=pallet.quantity, action=PalletMovement.Action.LOAD,
                from_location="A1", to_location=code,
            )

        today = timezone.localdate()
        # Reproducible, explicitly synthetic end-of-day snapshots for the six preceding days.
        synthetic_counts = [5, 6, 7, 6, 8, 7]
        for offset, count in zip(range(6, 0, -1), synthetic_counts):
            day = today - timedelta(days=offset)
            OccupancySnapshot.objects.get_or_create(
                day=day, defaults={"occupied_count": count, "source": "synthetic"}
            )
        record_today_snapshot()
        self.stdout.write(self.style.SUCCESS(
            f"Seeded {WarehouseLocation.objects.count()} locations, {Pallet.objects.filter(is_active=True).count()} active pallets, and {len(credentials)} evaluation users."
        ))
