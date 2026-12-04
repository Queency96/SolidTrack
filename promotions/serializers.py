
from decimal import Decimal

from rest_framework import serializers

from .models import Coupon, CouponRedemption


class CouponSerializer(serializers.ModelSerializer):
    class Meta:
        model = Coupon
        fields = [
            "id",
            "code",
            "name",
            "description",
            "discount_type",
            "discount_value",
            "currency",
            "minimum_order_amount",
            "maximum_discount_amount",
            "starts_at",
            "expires_at",
            "usage_limit",
            "usage_limit_per_customer",
            "is_active",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        instance = self.instance

        starts_at = attrs.get(
            "starts_at",
            instance.starts_at if instance else None,
        )
        expires_at = attrs.get(
            "expires_at",
            instance.expires_at if instance else None,
        )

        discount_type = attrs.get(
            "discount_type",
            instance.discount_type if instance else None,
        )
        discount_value = attrs.get(
            "discount_value",
            instance.discount_value if instance else None,
        )

        usage_limit = attrs.get(
            "usage_limit",
            instance.usage_limit if instance else None,
        )
        usage_limit_per_customer = attrs.get(
            "usage_limit_per_customer",
            instance.usage_limit_per_customer if instance else None,
        )

        currency = attrs.get(
            "currency",
            instance.currency if instance else "NGN",
        )

        if starts_at and expires_at and expires_at <= starts_at:
            raise serializers.ValidationError({
                "expires_at": "Expiry must be later than the start date."
            })

        if (
            discount_type == Coupon.DiscountType.PERCENTAGE
            and discount_value is not None
            and discount_value > Decimal("100")
        ):
            raise serializers.ValidationError({
                "discount_value": "Percentage discount cannot exceed 100."
            })

        if (
            usage_limit is not None
            and usage_limit_per_customer is not None
            and usage_limit_per_customer > usage_limit
        ):
            raise serializers.ValidationError({
                "usage_limit_per_customer":
                    "Per-customer usage limit cannot exceed the total usage limit."
            })

        currency = (currency or "").strip().upper()

        if len(currency) != 3:
            raise serializers.ValidationError({
                "currency": "Currency must contain exactly three characters."
            })

        attrs["currency"] = currency

        if "code" in attrs:
            attrs["code"] = attrs["code"].strip().upper()

        return attrs


class CouponRedemptionSerializer(serializers.ModelSerializer):
    coupon_code = serializers.CharField(
        source="coupon.code",
        read_only=True,
    )
    customer_email = serializers.EmailField(
        source="customer.email",
        read_only=True,
    )
    order_number = serializers.CharField(
        source="order.order_number",
        read_only=True,
    )

    class Meta:
        model = CouponRedemption
        fields = [
            "id",
            "coupon",
            "coupon_code",
            "order",
            "order_number",
            "customer",
            "customer_email",
            "discount_amount",
            "currency",
            "status",
            "applied_at",
            "reversed_at",
            "reversal_reason",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
