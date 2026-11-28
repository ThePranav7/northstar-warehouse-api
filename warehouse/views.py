import re
from datetime import timedelta

from django.contrib.auth import authenticate
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import OccupancySnapshot, Pallet, PalletMovement, Shuttle, User, WarehouseLocation
from .permissions import IsAdminRole, IsTechnicianOrAdmin
from .serializers import LoginSerializer, LocationSerializer, PalletSerializer, ShuttleSerializer, UserSerializer


def current_occupancy():
    return Pallet.objects.filter(is_active=True, location__is_transfer=False).count()


def record_today_snapshot():
    OccupancySnapshot.objects.update_or_create(
        day=timezone.localdate(), defaults={"occupied_count": current_occupancy(), "source": "live"}
    )


class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"status": "ok"})


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(request, **serializer.validated_data)
        if not user or not user.is_active:
            return Response({"detail": "Username or password is incorrect."}, status=status.HTTP_401_UNAUTHORIZED)
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "user": UserSerializer(user).data})


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class LogoutView(APIView):
    def post(self, request):
        request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WarehouseView(APIView):
    def get(self, request):
        locations = WarehouseLocation.objects.select_related("pallet").all()
        return Response({"locations": LocationSerializer(locations, many=True).data, "capacity": 24, "occupied": current_occupancy()})


class LoadPalletView(APIView):
    permission_classes = [IsAuthenticated, IsTechnicianOrAdmin]

    def post(self, request):
        required = ["pallet_number", "barcode", "product_name", "quantity", "destination"]
        missing = [field for field in required if field not in request.data]
        if missing:
            return Response({"detail": f"Missing required fields: {', '.join(missing)}."}, status=400)
        text_fields = ("pallet_number", "barcode", "product_name", "destination")
        if any(not isinstance(request.data[field], str) for field in text_fields):
            return Response({"detail": "Pallet number, barcode, product name and destination must be text."}, status=400)
        pallet_number = request.data["pallet_number"].strip()
        barcode = request.data["barcode"].strip()
        product_name = request.data["product_name"].strip()
        destination = request.data["destination"].strip().upper()
        if not 1 <= len(pallet_number) <= 48 or not re.fullmatch(r"[A-Za-z0-9._/-]+", pallet_number):
            return Response({"detail": "Pallet number must be 1–48 letters, numbers, dots, slashes, dashes or underscores."}, status=400)
        if not 1 <= len(barcode) <= 64 or not re.fullmatch(r"[A-Za-z0-9._/-]+", barcode):
            return Response({"detail": "Barcode must be 1–64 letters, numbers, dots, slashes, dashes or underscores."}, status=400)
        if not product_name or len(product_name) > 120:
            return Response({"detail": "Product name is required and must be at most 120 characters."}, status=400)
        raw_quantity = request.data["quantity"]
        try:
            if isinstance(raw_quantity, bool) or isinstance(raw_quantity, float) and not raw_quantity.is_integer():
                raise ValueError
            if isinstance(raw_quantity, str) and not re.fullmatch(r"\d+", raw_quantity.strip()):
                raise ValueError
            quantity = int(raw_quantity)
        except (TypeError, ValueError):
            return Response({"detail": "Quantity must be a whole number from 1 to 1,000,000."}, status=400)
        if not 1 <= quantity <= 1_000_000:
            return Response({"detail": "Quantity must be a whole number from 1 to 1,000,000."}, status=400)
        location = WarehouseLocation.objects.filter(code=destination, is_transfer=False).first()
        if not location:
            return Response({"detail": "Choose one of the 24 storage locations (A1 is the transfer point)."}, status=400)

        try:
            with transaction.atomic():
                # Lock the destination row on databases that support row locks.
                location = WarehouseLocation.objects.select_for_update().get(pk=location.pk)
                if Pallet.objects.filter(location=location, is_active=True).exists():
                    return Response({"detail": f"Location {destination} is already occupied."}, status=409)
                pallet = Pallet.objects.create(
                    pallet_number=pallet_number, barcode=barcode, product_name=product_name,
                    quantity=quantity, location=location, is_active=True,
                )
                PalletMovement.objects.create(
                    pallet=pallet, pallet_number=pallet.pallet_number, product_name=product_name,
                    quantity=quantity, action=PalletMovement.Action.LOAD, from_location="A1",
                    to_location=destination, actor=request.user,
                )
                record_today_snapshot()
        except IntegrityError:
            return Response({"detail": "The pallet identifiers may already be used or that location was taken at the same time. Refresh and try again."}, status=409)
        return Response(PalletSerializer(pallet).data, status=status.HTTP_201_CREATED)


class UnloadPalletView(APIView):
    permission_classes = [IsAuthenticated, IsTechnicianOrAdmin]

    def post(self, request, code):
        location = get_object_or_404(WarehouseLocation, code=code.upper(), is_transfer=False)
        try:
            with transaction.atomic():
                location = WarehouseLocation.objects.select_for_update().get(pk=location.pk)
                pallet = Pallet.objects.select_for_update().filter(location=location, is_active=True).first()
                if not pallet:
                    return Response({"detail": f"Location {location.code} is already empty."}, status=409)
                PalletMovement.objects.create(
                    pallet=pallet, pallet_number=pallet.pallet_number, product_name=pallet.product_name,
                    quantity=pallet.quantity, action=PalletMovement.Action.UNLOAD,
                    from_location=location.code, to_location="A1", actor=request.user,
                )
                pallet.location = None
                pallet.is_active = False
                pallet.save(update_fields=["location", "is_active", "updated_at"])
                record_today_snapshot()
        except IntegrityError:
            return Response({"detail": "The pallet could not be unloaded. Refresh and try again."}, status=409)
        return Response({"detail": f"Pallet {pallet.pallet_number} returned to A1 and removed from stock."})


class PalletDetailView(APIView):
    def get(self, request, code):
        location = get_object_or_404(WarehouseLocation.objects.select_related("pallet"), code=code.upper())
        if location.is_transfer:
            return Response({"detail": "A1 is a transient transfer point, not a storage location."}, status=404)
        pallet = Pallet.objects.filter(location=location, is_active=True).first()
        if not pallet:
            return Response({"detail": "This location is empty."}, status=404)
        return Response(PalletSerializer(pallet).data)


class ShuttleView(APIView):
    def get(self, request):
        shuttle = Shuttle.objects.first()
        if not shuttle:
            return Response({"detail": "No shuttle has been configured."}, status=503)
        return Response(ShuttleSerializer(shuttle).data)


class DashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role not in {"ADMIN", "AUDITOR"}:
            return Response({"detail": "Auditor or admin access is required."}, status=403)
        today = timezone.localdate()
        start = today - timedelta(days=6)
        counts = {row["day"]: row["occupied_count"] for row in OccupancySnapshot.objects.filter(day__gte=start, day__lte=today).values("day", "occupied_count")}
        history = []
        for offset in range(7):
            day = start + timedelta(days=offset)
            value = current_occupancy() if day == today else counts.get(day, 0)
            history.append({"date": day.isoformat(), "occupied": value, "free": 24 - value})
        pallets = Pallet.objects.filter(is_active=True, location__is_transfer=False).select_related("location").order_by("location__code")
        movements = PalletMovement.objects.select_related("actor").all()[:10]
        return Response({
            "capacity": 24,
            "occupied": current_occupancy(),
            "free": 24 - current_occupancy(),
            "history": history,
            "pallets": PalletSerializer(pallets, many=True).data,
            "recent_movements": [{
                "pallet_number": item.pallet_number, "product_name": item.product_name,
                "quantity": item.quantity, "action": item.action,
                "from_location": item.from_location, "to_location": item.to_location,
                "actor": item.actor.username if item.actor else "Removed user",
                "occurred_at": item.occurred_at,
            } for item in movements],
        })


class UserAdminView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def get(self, request):
        return Response(UserSerializer(User.objects.order_by("username"), many=True).data)

    def post(self, request):
        username = str(request.data.get("username", "")).strip()
        password = request.data.get("password", "")
        role = request.data.get("role")
        if not username or len(username) > 150 or not re.fullmatch(r"[A-Za-z0-9_.@+-]+", username):
            return Response({"detail": "Enter a username using letters, numbers, dots, @, +, - or underscores."}, status=400)
        if User.objects.filter(username__iexact=username).exists():
            return Response({"detail": "That username is already in use."}, status=409)
        if role not in {"AUDITOR", "TECHNICIAN"}:
            return Response({"detail": "New accounts must be Auditor or Technician."}, status=400)
        error = validate_new_password(password)
        if error:
            return Response({"detail": error}, status=400)
        user = User.objects.create_user(username=username, password=password, role=role)
        return Response(UserSerializer(user).data, status=201)

    def patch(self, request, user_id):
        user = get_object_or_404(User, pk=user_id)
        role = request.data.get("role")
        password = request.data.get("password")
        is_active = request.data.get("is_active")
        if role is not None:
            if role not in {"AUDITOR", "TECHNICIAN"} or user.role == "ADMIN":
                return Response({"detail": "Admin accounts cannot be changed here; choose Auditor or Technician."}, status=400)
            user.role = role
        if password is not None:
            error = validate_new_password(password)
            if error:
                return Response({"detail": error}, status=400)
            user.set_password(password)
            Token.objects.filter(user=user).delete()
        if is_active is not None:
            if not isinstance(is_active, bool):
                return Response({"detail": "is_active must be true or false."}, status=400)
            if user.pk == request.user.pk and not is_active:
                return Response({"detail": "You cannot deactivate your own account."}, status=400)
            if user.role == "ADMIN" and not is_active:
                return Response({"detail": "Admin access cannot be removed from this screen."}, status=400)
            user.is_active = is_active
            if not is_active:
                Token.objects.filter(user=user).delete()
        user.save()
        return Response(UserSerializer(user).data)

    def delete(self, request, user_id):
        user = get_object_or_404(User, pk=user_id)
        if user.pk == request.user.pk:
            return Response({"detail": "You cannot remove your own account."}, status=400)
        if user.role == "ADMIN":
            return Response({"detail": "Admin accounts cannot be removed from this screen."}, status=400)
        user.delete()
        return Response(status=204)


def validate_new_password(password):
    if not isinstance(password, str) or not 12 <= len(password) <= 128:
        return "Password must be between 12 and 128 characters."
    if any(character.isspace() for character in password):
        return "Password cannot contain whitespace."
    return None
