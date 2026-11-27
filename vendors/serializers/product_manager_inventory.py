from rest_framework import serializers
from vendors.models import Product, ProductVariant


class StoreManagerProductInventorySerializer(serializers.ModelSerializer):
    """
    Dedicated inventory serializer for Store Managers.

    Only stock_quantity, track_inventory, and
    low_stock_threshold may be updated.

    Product pricing, category, ownership, publication, and other
    product fields remain outside this serializer.
    """

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "sku",
            "stock_quantity",
            "track_inventory",
            "low_stock_threshold",
            "is_low_stock",
            "availability_status",
            "is_available",
        ]
        read_only_fields = [
            "id",
            "name",
            "sku",
            "is_low_stock",
            "availability_status",
            "is_available",
        ]

    def validate_stock_quantity(self, value):
        if value < 0:
            raise serializers.ValidationError(
                "Stock quantity cannot be negative."
            )

        return value

    def validate_low_stock_threshold(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError(
                "Low-stock threshold cannot be negative."
            )

        return value


class StoreManagerVariantInventorySerializer(serializers.ModelSerializer):
    """
    Dedicated inventory serializer for Store Managers.

    Only stock_quantity, track_inventory, and
    low_stock_threshold may be updated on a product variant.
    """

    class Meta:
        model = ProductVariant
        fields = [
            "id",
            "product",
            "name",
            "sku",
            "stock_quantity",
            "track_inventory",
            "low_stock_threshold",
            "is_low_stock",
            "is_in_stock",
            "can_be_purchased",
            "is_available",
        ]
        read_only_fields = [
            "id",
            "product",
            "name",
            "sku",
            "is_low_stock",
            "is_in_stock",
            "can_be_purchased",
            "is_available",
        ]

    def validate_stock_quantity(self, value):
        if value < 0:
            raise serializers.ValidationError(
                "Stock quantity cannot be negative."
            )

        return value

    def validate_low_stock_threshold(self, value):
        if value is not None and value < 0:
            raise serializers.ValidationError(
                "Low-stock threshold cannot be negative."
            )

        return value
