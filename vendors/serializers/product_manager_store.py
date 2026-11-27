
from rest_framework import serializers

from vendors.models import VendorStore


class StoreManagerStoreSerializer(serializers.ModelSerializer):
    """
    Read-only store details for the manager assigned to that store.

    Vendor ownership and store administration remain vendor-controlled.
    """

    class Meta:
        model = VendorStore
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "phone",
            "email",
            "address_line_1",
            "address_line_2",
            "city",
            "state",
            "state_code",
            "country",
            "postal_code",
            "latitude",
            "longitude",
            "is_active",
            "is_verified",
            "accepting_orders",
            "accepting_pickups",
            "pickup_instructions",
            "preparation_time_minutes",
            "image",
            "is_default",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
