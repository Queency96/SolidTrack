
from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import serializers

from .models import RiderProfile


User = get_user_model()


class RiderProfileSerializer(serializers.ModelSerializer):
    """
    Rider's own profile serializer.

    Security:
    - NIN is write-only.
    - Driver's licence is write-only.
    - Document submission is represented by boolean fields.
    - KYC approval fields are read-only.
    - Availability is managed through dedicated endpoints.
    """

    first_name = serializers.CharField(
        source="user.first_name",
        required=False,
    )

    last_name = serializers.CharField(
        source="user.last_name",
        required=False,
    )

    email = serializers.EmailField(
        source="user.email",
        read_only=True,
    )

    phone_number = serializers.CharField(
        source="user.phone_number",
        required=False,
    )

    profile_picture = serializers.ImageField(
        source="user.profile_picture",
        required=False,
        allow_null=True,
    )

    # Sensitive KYC documents must not be returned in
    # ordinary profile responses.
    driver_license = serializers.ImageField(
        write_only=True,
        required=False,
        allow_null=True,
    )

    nin = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=False,
        trim_whitespace=True,
    )

    has_driver_license = serializers.SerializerMethodField()
    has_nin = serializers.SerializerMethodField()

    class Meta:
        model = RiderProfile

        fields = (
            "id",
            "first_name",
            "last_name",
            "email",
            "phone_number",
            "profile_picture",
            "vehicle_type",
            "vehicle_plate_number",
            "driver_license",
            "nin",
            "has_driver_license",
            "has_nin",
            "verification_status",
            "rejection_reason",
            "approved_at",
            "is_online",
            "is_available",
            "rating",
            "created_at",
            "updated_at",
        )

        read_only_fields = (
            "id",
            "verification_status",
            "rejection_reason",
            "approved_at",
            "is_online",
            "is_available",
            "rating",
            "created_at",
            "updated_at",
        )

        extra_kwargs = {
            "vehicle_type": {
                "required": False,
            },
            "vehicle_plate_number": {
                "required": False,
            },
        }

    # ==================================================
    # Document indicators
    # ==================================================

    def get_has_driver_license(self, obj):
        return bool(obj.driver_license)

    def get_has_nin(self, obj):
        return bool(obj.nin)

    # ==================================================
    # Validation
    # ==================================================

    def validate_phone_number(self, value):
        value = value.strip()

        queryset = User.objects.filter(
            phone_number=value,
        )

        if self.instance is not None:
            queryset = queryset.exclude(
                pk=self.instance.user_id,
            )

        if queryset.exists():
            raise serializers.ValidationError(
                "This phone number is already registered."
            )

        return value

    def validate_nin(self, value):
        value = value.strip()

        if not value.isdigit() or len(value) != 11:
            raise serializers.ValidationError(
                "NIN must contain exactly 11 digits."
            )

        return value

    def validate_vehicle_plate_number(self, value):
        return value.strip().upper()

    # ==================================================
    # Update
    # ==================================================

    @transaction.atomic
    def update(self, instance, validated_data):

        user_data = validated_data.pop("user", {})

        # Determine whether sensitive KYC information
        # has actually changed.
        kyc_changed = False

        if "nin" in validated_data:
            new_nin = validated_data["nin"]

            if new_nin != instance.nin:
                kyc_changed = True

        if "driver_license" in validated_data:
            new_license = validated_data["driver_license"]

            if new_license is None:
                if instance.driver_license:
                    kyc_changed = True
            else:
                kyc_changed = True

        # Update the associated account.
        for attribute, value in user_data.items():
            setattr(instance.user, attribute, value)

        if user_data:
            instance.user.save()

        # Update rider profile fields.
        for attribute, value in validated_data.items():
            setattr(instance, attribute, value)

        # Changing KYC documents invalidates a previous
        # approval or rejection. A fresh review is required.
        if kyc_changed:
            instance.verification_status = (
                RiderProfile.VerificationStatus.PENDING
            )
            instance.approved_by = None
            instance.approved_at = None
            instance.rejection_reason = ""

        instance.save()

        return instance
