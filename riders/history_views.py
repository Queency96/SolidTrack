
from django.db.models import QuerySet

from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from deliveries.models import DeliveryAssignment
from riders.delivery_serializers import (
    RiderDeliveryAssignmentSerializer,
)
from riders.permissions import IsRider


class RiderDeliveryHistoryView(generics.ListAPIView):
    """
    Paginated delivery history for the authenticated rider.

    Includes all assignment statuses so riders can review
    completed and unsuccessful delivery attempts.
    """

    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryAssignmentSerializer

    def get_queryset(self) -> QuerySet:
        queryset = (
            DeliveryAssignment.objects
            .filter(rider=self.request.user)
            .select_related(
                "delivery",
                "rider",
                "assigned_by",
            )
            .order_by("-assigned_at")
        )

        assignment_status = self.request.query_params.get(
            "status",
        )

        if assignment_status:
            valid_statuses = {
                value
                for value, _label
                in DeliveryAssignment.AssignmentStatus.choices
            }

            if assignment_status not in valid_statuses:
                return queryset.none()

            queryset = queryset.filter(
                status=assignment_status,
            )

        return queryset
