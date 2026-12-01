
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from riders.models import RiderEmergencyAlert


class RiderEmergencyAlertService:
    """
    Centralized service for managing rider emergency alerts.

    Only authenticated staff administrators can manage
    emergency alert status transitions.
    """

    @staticmethod
    def _validate_admin(actor):
        if not (
            actor
            and actor.is_authenticated
            and actor.is_active
            and actor.is_staff
        ):
            raise PermissionDenied(
                "Only authorized administrators can manage emergency alerts."
            )

    @staticmethod
    def _get_locked_alert(alert_id):
        try:
            return (
                RiderEmergencyAlert.objects
                .select_for_update()
                .get(pk=alert_id)
            )
        except RiderEmergencyAlert.DoesNotExist:
            raise ValidationError(
                "Emergency alert not found."
            )

    @classmethod
    @transaction.atomic
    def acknowledge(cls, *, alert_id, actor):
        """
        Acknowledge an open emergency alert.
        """

        cls._validate_admin(actor)

        alert = cls._get_locked_alert(alert_id)

        if alert.status != RiderEmergencyAlert.Status.OPEN:
            raise ValidationError(
                "Only open emergency alerts can be acknowledged."
            )

        alert.status = RiderEmergencyAlert.Status.ACKNOWLEDGED
        alert.acknowledged_by = actor
        alert.acknowledged_at = timezone.now()

        alert.save(
            update_fields=[
                "status",
                "acknowledged_by",
                "acknowledged_at",
                "updated_at",
            ]
        )

        return alert

    @classmethod
    @transaction.atomic
    def resolve(cls, *, alert_id, actor):
        """
        Resolve an acknowledged emergency alert.
        """

        cls._validate_admin(actor)

        alert = cls._get_locked_alert(alert_id)

        if alert.status != RiderEmergencyAlert.Status.ACKNOWLEDGED:
            raise ValidationError(
                "Only acknowledged emergency alerts can be resolved."
            )

        alert.status = RiderEmergencyAlert.Status.RESOLVED
        alert.resolved_by = actor
        alert.resolved_at = timezone.now()

        alert.save(
            update_fields=[
                "status",
                "resolved_by",
                "resolved_at",
                "updated_at",
            ]
        )

        return alert

    @classmethod
    @transaction.atomic
    def cancel(cls, *, alert_id, actor):
        """
        Cancel an open or acknowledged emergency alert.

        Cancellation is restricted to administrators.
        """

        cls._validate_admin(actor)

        alert = cls._get_locked_alert(alert_id)

        cancellable_statuses = {
            RiderEmergencyAlert.Status.OPEN,
            RiderEmergencyAlert.Status.ACKNOWLEDGED,
        }

        if alert.status not in cancellable_statuses:
            raise ValidationError(
                "Only open or acknowledged emergency alerts can be cancelled."
            )

        alert.status = RiderEmergencyAlert.Status.CANCELLED

        alert.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )

        return alert
