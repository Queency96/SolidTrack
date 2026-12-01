
from rest_framework import serializers

from deliveries.models import DeliveryAssignment, DeliveryOffer
from deliveries.serializers import DeliverySerializer


class RiderDeliveryAssignmentSerializer(serializers.ModelSerializer):
    """
    Rider-facing assignment serializer.

    Includes delivery details needed by the rider while
    preserving the existing global assignment serializer.
    """

    delivery = DeliverySerializer(read_only=True)

    class Meta:
        model = DeliveryAssignment # type: ignore

        fields = (
            "id",
            "delivery",
            "status",
            "is_active",
            "assigned_at",
            "accepted_at",
            "rejected_at",
            "en_route_pickup_at",
            "arrived_pickup_at",
            "picked_up_at",
            "out_for_delivery_at",
            "arrived_destination_at",
            "completed_at",
            "cancelled_at",
            "failed_at",
            "rejection_reason",
            "cancellation_reason",
            "failure_reason",
            "notes",
        )

        read_only_fields = fields


class RiderDeliveryOfferSerializer(serializers.ModelSerializer):
    """
    Rider-facing delivery offer serializer.

    Includes the delivery information required to decide
    whether to accept or reject an offer.
    """

    delivery = DeliverySerializer(read_only=True)

    class Meta:
        model = DeliveryOffer # type: ignore

        fields = (
            "id",
            "delivery",
            "status",
            "search_radius",
            "offered_at",
            "responded_at",
            "expires_at",
            "rejection_reason",
        )

        read_only_fields = fields
