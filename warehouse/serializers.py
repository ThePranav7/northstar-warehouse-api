from rest_framework import serializers

from .models import Pallet, Shuttle, User, WarehouseLocation


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "role", "is_active", "date_joined"]


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class PalletSerializer(serializers.ModelSerializer):
    location = serializers.CharField(source="location.code", read_only=True, allow_null=True)

    class Meta:
        model = Pallet
        fields = ["id", "pallet_number", "barcode", "product_name", "quantity", "location", "created_at", "updated_at"]


class LocationSerializer(serializers.ModelSerializer):
    occupied = serializers.SerializerMethodField()
    pallet = serializers.SerializerMethodField()

    class Meta:
        model = WarehouseLocation
        fields = ["code", "is_transfer", "occupied", "pallet"]

    def get_occupied(self, obj):
        return hasattr(obj, "pallet") and obj.pallet.is_active

    def get_pallet(self, obj):
        if hasattr(obj, "pallet") and obj.pallet.is_active:
            return PalletSerializer(obj.pallet).data
        return None


class ShuttleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shuttle
        fields = ["identifier", "status", "battery_percent", "updated_at"]
