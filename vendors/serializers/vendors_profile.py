from django.utils import timezone
from rest_framework import serializers

from vendors.models import VendorProfile


class VendorProfileSerializer(serializers.ModelSerializer):
    """
    Serializer for vendor self-service CRUD.

    Vendors can create their own profile and update business information,
    but cannot modify ownership or verification fields.
    """

    user = serializers.PrimaryKeyRelatedField(read_only=True)
    approved_by = serializers.PrimaryKeyRelatedField(read_only=True)
    approved_at = serializers.DateTimeField(read_only=True)
    verification_status = serializers.ChoiceField(
        choices=VendorProfile.VerificationStatus.choices,
        read_only=True,
    )
    rejection_reason = serializers.CharField(read_only=True)

    class Meta:
        model = VendorProfile
        fields = [
            "id",
            "user",
            "approved_by",
            "approved_at",
            "rejection_reason",
            "company_name",
            "business_registration_number",
            "tax_number",
            "company_logo",
            "verification_status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "user",
            "approved_by",
            "approved_at",
            "rejection_reason",
            "verification_status",
            "created_at",
            "updated_at",
        ]

    def validate_company_name(self, value):
        if (
            self.instance
            and self.instance.verification_status
            == VendorProfile.VerificationStatus.APPROVED
            and not value.strip()
        ):
            raise serializers.ValidationError(
                "Approved vendors must have a company name."
            )

        return value

    def create(self, validated_data):
        request = self.context.get("request")

        if request is None or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Authentication is required to create a vendor profile."
            )

        if VendorProfile.objects.filter(user=request.user).exists():
            raise serializers.ValidationError(
                {"user": "You already have a vendor profile."}
            )

        return VendorProfile.objects.create(
            user=request.user,
            **validated_data,
        )


class VendorVerificationSerializer(serializers.ModelSerializer):
    """
    Serializer for staff-controlled vendor approval and rejection.
    """

    verification_status = serializers.ChoiceField(
        choices=[
            (
                VendorProfile.VerificationStatus.APPROVED,
                "Approved",
            ),
            (
                VendorProfile.VerificationStatus.REJECTED,
                "Rejected",
            ),
        ]
    )

    class Meta:
        model = VendorProfile
        fields = [
            "verification_status",
            "rejection_reason",
            "approved_by",
            "approved_at",
        ]
        read_only_fields = [
            "approved_by",
            "approved_at",
        ]

    def validate(self, attrs):
        status = attrs.get(
            "verification_status",
            self.instance.verification_status, # type: ignore
        )

        rejection_reason = attrs.get(
            "rejection_reason",
            self.instance.rejection_reason, # type: ignore
        )

        if status == VendorProfile.VerificationStatus.APPROVED:
            company_name = self.instance.company_name # type: ignore

            if not company_name.strip():
                raise serializers.ValidationError({
                    "company_name": (
                        "A company name is required before approval."
                    )
                })

        if status == VendorProfile.VerificationStatus.REJECTED:
            if not rejection_reason.strip():
                raise serializers.ValidationError({
                    "rejection_reason": (
                        "A rejection reason is required."
                    )
                })

        return attrs

    def update(self, instance, validated_data):
        status = validated_data["verification_status"]

        instance.verification_status = status

        if status == VendorProfile.VerificationStatus.APPROVED:
            instance.approved_by = self.context["request"].user
            instance.approved_at = timezone.now()
            instance.rejection_reason = ""
        else:
            instance.approved_by = None
            instance.approved_at = None
            instance.rejection_reason = validated_data[
                "rejection_reason"
            ].strip()

        instance.save()
        return instance
