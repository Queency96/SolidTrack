from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q

from rest_framework import serializers

from communications.services import EmailService
from deliveries.models import DeliveryAssignment
from notifications.models import Notification
from notifications.services import NotificationService

from riders.models import RiderEmergencyAlert


class RiderEmergencyAlertSerializer(serializers.ModelSerializer):
    assignment_id = serializers.UUIDField(
        write_only=True,
        required=False,
        allow_null=True,
    )

    assignment = serializers.UUIDField(
        source="assignment_id",
        read_only=True,
    )

    class Meta:
        model = RiderEmergencyAlert
        fields = (
            "id",
            "assignment_id",
            "assignment",
            "latitude",
            "longitude",
            "message",
            "status",
            "created_at",
        )
        read_only_fields = (
            "id",
            "assignment",
            "status",
            "created_at",
        )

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

        inactive_statuses = {
            DeliveryAssignment.AssignmentStatus.COMPLETED,
            DeliveryAssignment.AssignmentStatus.REJECTED,
            DeliveryAssignment.AssignmentStatus.CANCELLED,
            DeliveryAssignment.AssignmentStatus.FAILED,
        }

        if assignment.status in inactive_statuses:
            raise serializers.ValidationError(
                "An emergency alert cannot be linked to an inactive delivery assignment."
            )

        return value

    def validate_latitude(self, value):
        if value is not None and not (
            Decimal("-90") <= value <= Decimal("90")
        ):
            raise serializers.ValidationError(
                "Latitude must be between -90 and 90."
            )

        return value

    def validate_longitude(self, value):
        if value is not None and not (
            Decimal("-180") <= value <= Decimal("180")
        ):
            raise serializers.ValidationError(
                "Longitude must be between -180 and 180."
            )

        return value

    def create(self, validated_data):
        assignment_id = validated_data.pop(
            "assignment_id",
            None,
        )

        rider = self.context["request"].user
        User = get_user_model()

        with transaction.atomic():
            assignment = None

            if assignment_id:
                assignment = DeliveryAssignment.objects.get(
                    pk=assignment_id,
                    rider=rider,
                )

            alert = RiderEmergencyAlert.objects.create(
                rider=rider,
                assignment=assignment,
                **validated_data,
            )

            administrators = (
                User.objects
                .filter(is_active=True)
                .filter(
                    Q(role="ADMIN")
                    | Q(is_staff=True)
                    | Q(is_superuser=True)
                )
                .distinct()
            )

            title = "Rider Emergency Alert"

            message_parts = [
                f"Rider: {rider.email}",
                f"Emergency message: {alert.message or 'No message provided.'}",
            ]

            if alert.assignment_id:
                message_parts.append(
                    f"Assignment ID: {alert.assignment_id}"
                )

            if alert.latitude is not None:
                message_parts.append(
                    f"Latitude: {alert.latitude}"
                )

            if alert.longitude is not None:
                message_parts.append(
                    f"Longitude: {alert.longitude}"
                )

            notification_message = "\n".join(message_parts)

            notification_data = {
                "emergency_alert_id": str(alert.pk),
                "rider_id": str(rider.pk),
                "rider_email": rider.email,
                "assignment_id": (
                    str(alert.assignment_id)
                    if alert.assignment_id
                    else None
                ),
                "latitude": (
                    str(alert.latitude)
                    if alert.latitude is not None
                    else None
                ),
                "longitude": (
                    str(alert.longitude)
                    if alert.longitude is not None
                    else None
                ),
                "status": alert.status,
            }

            for administrator in administrators.iterator():
                NotificationService.notify(
                    user=administrator,
                    title=title,
                    message=notification_message,
                    notification_type=Notification.NotificationType.SYSTEM,
                    data=notification_data,
                    send_email=True,
                    send_sms=False,
                    send_push=True,
                )

        return alert
