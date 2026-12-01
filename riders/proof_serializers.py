
from django.db import IntegrityError, transaction

from rest_framework import serializers

from deliveries.models import DeliveryAssignment
from riders.models import RiderDeliveryProof


class RiderDeliveryProofSerializer(serializers.ModelSerializer):
    assignment_id = serializers.UUIDField(write_only=True)

    class Meta:
        model = RiderDeliveryProof
        fields = (
            "id",
            "assignment_id",
            "photo",
            "signature",
            "notes",
            "submitted_at",
        )
        read_only_fields = ("id", "submitted_at")

    def validate_assignment_id(self, value):
        rider = self.context["request"].user

        try:
            assignment = DeliveryAssignment.objects.get(
                pk=value,
                rider=rider,
            )
        except DeliveryAssignment.DoesNotExist:
            raise serializers.ValidationError(
                "Delivery assignment not found."
            )

        if (
            assignment.status
            != DeliveryAssignment.AssignmentStatus.ARRIVED_DESTINATION
        ):
            raise serializers.ValidationError(
                "Proof can only be submitted after arriving "
                "at the delivery destination."
            )

        if hasattr(assignment, "delivery_proof"):
            raise serializers.ValidationError(
                "Proof has already been submitted for this delivery."
            )

        return value

    def validate_photo(self, value):
        if value.size > 5 * 1024 * 1024:
            raise serializers.ValidationError(
                "Photo must not exceed 5 MB."
            )
        return value

    def validate_signature(self, value):
        if value.size > 2 * 1024 * 1024:
            raise serializers.ValidationError(
                "Signature must not exceed 2 MB."
            )
        return value

    def create(self, validated_data):
        assignment_id = validated_data.pop("assignment_id")
        rider = self.context["request"].user

        try:
            with transaction.atomic():
                assignment = (
                    DeliveryAssignment.objects
                    .select_for_update()
                    .get(
                        pk=assignment_id,
                        rider=rider,
                    )
                )

                if (
                    assignment.status
                    != DeliveryAssignment.AssignmentStatus.ARRIVED_DESTINATION
                ):
                    raise serializers.ValidationError(
                        "Proof can only be submitted after arriving "
                        "at the delivery destination."
                    )

                if RiderDeliveryProof.objects.filter(
                    assignment=assignment,
                ).exists():
                    raise serializers.ValidationError(
                        "Proof has already been submitted for this delivery."
                    )

                return RiderDeliveryProof.objects.create(
                    assignment=assignment,
                    **validated_data,
                )

        except DeliveryAssignment.DoesNotExist:
            raise serializers.ValidationError(
                "Delivery assignment not found."
            )
        except IntegrityError:
            raise serializers.ValidationError(
                "Proof has already been submitted for this delivery."
            )
