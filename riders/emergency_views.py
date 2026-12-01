
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from riders.emergency_serializers import RiderEmergencyAlertSerializer
from riders.models import RiderEmergencyAlert
from riders.permissions import IsRider


class RiderEmergencyAlertListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderEmergencyAlertSerializer

    def get_queryset(self):
        return (
            RiderEmergencyAlert.objects
            .filter(rider=self.request.user)
            .select_related("assignment", "rider")
            .order_by("-created_at")
        )
