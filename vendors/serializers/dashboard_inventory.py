
from rest_framework import serializers


class VendorDashboardInventorySerializer(serializers.Serializer):
    """
    Read-only representation of a tracked product or variant
    in a vendor's inventory.
    """

    id = serializers.UUIDField(read_only=True)

    item_type = serializers.ChoiceField(
        choices=["PRODUCT", "VARIANT"],
        read_only=True,
    )

    name = serializers.CharField(read_only=True)
    sku = serializers.CharField(read_only=True)

    store_id = serializers.UUIDField(read_only=True)
    store_name = serializers.CharField(read_only=True)

    product_id = serializers.UUIDField(read_only=True)
    product_name = serializers.CharField(read_only=True)

    stock_quantity = serializers.IntegerField(read_only=True)

    low_stock_threshold = serializers.IntegerField(
        read_only=True,
    )

    stock_status = serializers.ChoiceField(
        choices=[
            "OUT_OF_STOCK",
            "LOW_STOCK",
            "HEALTHY",
        ],
        read_only=True,
    )
