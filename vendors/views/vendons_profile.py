from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework.response import Response

from vendors.models import VendorProfile
from vendors.serializers.vendors_profile import (
    VendorProfileSerializer,
    VendorVerificationSerializer,
)


class VendorProfileViewSet(viewsets.ModelViewSet):
    """
    CRUD endpoints for vendor profiles.

    Vendors:
        - Create their own profile.
        - List and retrieve their own profile.
        - Update their own business information.
        - Cannot delete profiles or change verification status.

    Staff:
        - View all vendor profiles.
        - Delete vendor profiles.
        - Approve or reject vendor verification.
    """

    serializer_class = VendorProfileSerializer
    permission_classes = [IsAuthenticated]
    queryset = VendorProfile.objects.all()
    lookup_field = "id"

    def get_queryset(self):
        user = self.request.user
        queryset = VendorProfile.objects.select_related(
            "user",
            "approved_by",
        )

        if user.is_staff or user.is_superuser:
            return queryset

        return queryset.filter(user=user)

    def get_serializer_class(self):
        if self.action == "verify":
            return VendorVerificationSerializer

        return VendorProfileSerializer

    def get_permissions(self):
        if self.action in {"destroy", "verify"}:
            return [IsAdminUser()]

        return [IsAuthenticated()]

    def perform_create(self, serializer):
        serializer.save()

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        self.perform_destroy(instance)

        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=True,
        methods=["patch"],
        url_path="verify",
        permission_classes=[IsAdminUser],
    )
    def verify(self, request, *args, **kwargs):
        """
        Approve or reject a vendor profile.

        PATCH /api/vendors/profiles/{id}/verify/

        Approval payload:
        {
            "verification_status": "APPROVED"
        }

        Rejection payload:
        {
            "verification_status": "REJECTED",
            "rejection_reason": "Required documents are missing."
        }
        """
        instance = self.get_object()

        serializer = VendorVerificationSerializer(
            instance,
            data=request.data,
            context=self.get_serializer_context(),
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        response_serializer = VendorProfileSerializer(
            instance,
            context=self.get_serializer_context(),
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_200_OK,
        )
