
from rest_framework import serializers
from riders.models import RiderProfile
from accounts.models import User
from vendors.models import VendorProfile
from deliveries.models import Delivery
from order.models import OrderPayment


class AdminUserSerializer(serializers.ModelSerializer):
    """
    Read-only user representation for SolidTrack administration.
    """

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "phone_number",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "is_staff",
            "is_superuser",
            "date_joined",
            "last_login",
        ]
        read_only_fields = fields


class AdminUserStatusSerializer(serializers.Serializer):
    """
    Validate administrator requests to activate or deactivate accounts.
    """

    is_active = serializers.BooleanField(required=True)


class AdminUserRoleSerializer(serializers.Serializer):
    """
    Validate administrator requests to change a user's application role.

    ADMIN assignment is deliberately excluded.
    """

    ALLOWED_ROLES = (
        ("CUSTOMER", "Customer"),
        ("VENDOR", "Vendor"),
        ("RIDER", "Rider"),
        ("STORE_MANAGER", "Store Manager"),
    )

    role = serializers.ChoiceField(
        choices=ALLOWED_ROLES,
        required=True,
    )


# ============================================================
# Vendor Management
# ============================================================

class AdminVendorSerializer(serializers.ModelSerializer):
    """
    Read-only vendor representation for SolidTrack administrators.
    """

    user_email = serializers.EmailField(
        source="user.email",
        read_only=True,
    )

    user_phone = serializers.CharField(
        source="user.phone_number",
        read_only=True,
    )

    approved_by_email = serializers.EmailField(
        source="approved_by.email",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = VendorProfile
        fields = [
            "id",
            "user",
            "user_email",
            "user_phone",
            "company_name",
            "business_registration_number",
            "tax_number",
            "company_logo",
            "verification_status",
            "approved_by",
            "approved_by_email",
            "approved_at",
            "rejection_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class AdminVendorVerificationSerializer(serializers.Serializer):
    """
    Validate administrator vendor approval or rejection decisions.
    """

    ALLOWED_STATUSES = (
        ("APPROVED", "Approved"),
        ("REJECTED", "Rejected"),
    )

    verification_status = serializers.ChoiceField(
        choices=ALLOWED_STATUSES,
        required=True,
    )

    rejection_reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=1000,
    )

    def validate(self, attrs):
        vendor = self.context.get("vendor")

        if not vendor:
            raise serializers.ValidationError(
                "Vendor context is required."
            )

        verification_status = attrs["verification_status"]
        rejection_reason = attrs.get("rejection_reason", "").strip()

        if verification_status == "APPROVED":
            if not vendor.company_name or not vendor.company_name.strip():
                raise serializers.ValidationError({
                    "company_name": (
                        "A company name is required before "
                        "approving this vendor."
                    )
                })

            attrs["rejection_reason"] = ""

        elif verification_status == "REJECTED":
            if not rejection_reason:
                raise serializers.ValidationError({
                    "rejection_reason": (
                        "A rejection reason is required."
                    )
                })

            attrs["rejection_reason"] = rejection_reason

        return attrs




class AdminRiderLocationSerializer(serializers.Serializer):
    latitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        read_only=True,
    )
    longitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        read_only=True,
    )
    speed = serializers.DecimalField(
        max_digits=7,
        decimal_places=2,
        read_only=True,
    )
    heading = serializers.IntegerField(read_only=True)
    accuracy = serializers.DecimalField(
        max_digits=7,
        decimal_places=2,
        read_only=True,
    )
    last_seen = serializers.DateTimeField(read_only=True)


class AdminRiderStatisticsSerializer(serializers.Serializer):
    acceptance_rate = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        read_only=True,
    )
    completion_rate = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        read_only=True,
    )
    cancellation_rate = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        read_only=True,
    )
    completed_deliveries = serializers.IntegerField(read_only=True)


class AdminRiderSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(
        source="user.email",
        read_only=True,
    )
    user_phone = serializers.CharField(
        source="user.phone_number",
        read_only=True,
    )
    user_first_name = serializers.CharField(
        source="user.first_name",
        read_only=True,
    )
    user_last_name = serializers.CharField(
        source="user.last_name",
        read_only=True,
    )
    approved_by_email = serializers.EmailField(
        source="approved_by.email",
        read_only=True,
        allow_null=True,
    )
    location = AdminRiderLocationSerializer(
        source="user.location",
        read_only=True,
        allow_null=True,
    )
    statistics = AdminRiderStatisticsSerializer(
        source="user.rider_statistics",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = RiderProfile
        fields = [
            "id",
            "user",
            "user_email",
            "user_phone",
            "user_first_name",
            "user_last_name",
            "vehicle_type",
            "vehicle_plate_number",
            "driver_license",
            "nin",
            "verification_status",
            "approved_by",
            "approved_by_email",
            "approved_at",
            "rejection_reason",
            "is_online",
            "is_available",
            "rating",
            "location",
            "statistics",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class AdminRiderVerificationSerializer(serializers.Serializer):
    ALLOWED_STATUSES = (
        ("APPROVED", "Approved"),
        ("REJECTED", "Rejected"),
    )

    verification_status = serializers.ChoiceField(
        choices=ALLOWED_STATUSES,
        required=True,
    )
    rejection_reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=1000,
    )

    def validate(self, attrs):
        verification_status = attrs["verification_status"]
        rejection_reason = attrs.get("rejection_reason", "").strip()

        if verification_status == "APPROVED":
            attrs["rejection_reason"] = ""

        elif verification_status == "REJECTED":
            if not rejection_reason:
                raise serializers.ValidationError({
                    "rejection_reason": (
                        "A rejection reason is required."
                    )
                })

            attrs["rejection_reason"] = rejection_reason

        return attrs


class AdminDeliverySerializer(serializers.ModelSerializer):
    customer_email = serializers.EmailField(
        source="customer.email",
        read_only=True,
    )
    customer_phone = serializers.CharField(
        source="customer.phone_number",
        read_only=True,
    )
    vendor_name = serializers.CharField(
        source="vendor.company_name",
        read_only=True,
        allow_null=True,
    )
    pickup_store_name = serializers.CharField(read_only=True)

    class Meta:
        model = Delivery
        fields = [
            "id",
            "tracking_number",
            "customer",
            "customer_email",
            "customer_phone",
            "vendor",
            "vendor_name",
            "pickup_store",
            "pickup_store_name",
            "fulfillment",
            "delivery_type",
            "status",
            "payment_status",
            "vehicle_type",
            "package_size",
            "total_package_weight",
            "package_count",
            "distance_km",
            "estimated_duration_minutes",
            "scheduled_at",
            "estimated_price",
            "actual_price",
            "base_price",
            "distance_price",
            "weight_price",
            "surge_price",
            "discount",
            "insurance_fee",
            "service_fee",
            "total_price",
            "currency",
            "notes",
            "waiting_for_rider_at",
            "rider_assigned_at",
            "rider_accepted_at",
            "picked_up_at",
            "in_transit_at",
            "delivered_at",
            "cancelled_at",
            "failed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
    



class AdminOrderPaymentSerializer(serializers.ModelSerializer):
    """
    Read-only payment transaction representation for administrators.
    """

    customer_email = serializers.EmailField(
        source="user.email",
        read_only=True,
    )
    customer_phone = serializers.CharField(
        source="user.phone_number",
        read_only=True,
    )
    order_number = serializers.CharField(
        source="order.order_number",
        read_only=True,
    )

    class Meta:
        model = OrderPayment
        fields = [
            "id",
            "order",
            "order_number",
            "user",
            "customer_email",
            "customer_phone",
            "payment_method",
            "provider",
            "status",
            "amount",
            "currency",
            "reference",
            "provider_reference",
            "gateway_response",
            "failure_reason",
            "paid_at",
            "refunded_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
