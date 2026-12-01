
from django.core.exceptions import PermissionDenied, ValidationError

from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied as DRFPermissionDenied
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from riders.emergency_services import RiderEmergencyAlertService
from riders.models import RiderEmergencyAlert


class RiderEmergencyAlertAdminActionView(APIView):
    """
    Administrator endpoint for emergency alert management.

    Supported actions:
    - acknowledge
    - resolve
    - cancel
    """

    permission_classes = [IsAdminUser]

    def post(self, request, pk, action):
        actions = {
            "acknowledge": RiderEmergencyAlertService.acknowledge,
            "resolve": RiderEmergencyAlertService.resolve,
            "cancel": RiderEmergencyAlertService.cancel,
        }

        service_method = actions.get(action)

        if service_method is None:
            return Response(
                {"detail": "Invalid emergency alert action."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            alert = service_method(
                alert_id=pk,
                actor=request.user,
            )

        except PermissionDenied as exc:
            raise DRFPermissionDenied(str(exc))

        except ValidationError as exc:
            messages = getattr(exc, "messages", [str(exc)])

            if messages == ["Emergency alert not found."]:
                raise NotFound(messages[0])

            return Response(
                {"detail": messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "message": (
                    f"Emergency alert {action}d successfully."
                    if action != "cancel"
                    else "Emergency alert cancelled successfully."
                ),
                "alert": {
                    "id": str(alert.pk),
                    "rider": alert.rider.email,
                    "assignment_id": (
                        str(alert.assignment_id)
                        if alert.assignment_id
                        else None
                    ),
                    "status": alert.status,
                    "acknowledged_by": (
                        alert.acknowledged_by.email
                        if alert.acknowledged_by
                        else None
                    ),
                    "acknowledged_at": alert.acknowledged_at,
                    "resolved_by": (
                        alert.resolved_by.email
                        if alert.resolved_by
                        else None
                    ),
                    "resolved_at": alert.resolved_at,
                },
            },
            status=status.HTTP_200_OK,
        )
