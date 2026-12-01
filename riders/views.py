
from django.db import transaction
from django.shortcuts import get_object_or_404

from rest_framework import generics, serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import RiderLocation, RiderProfile
from .permissions import IsRider
from .serializers import RiderProfileSerializer


# ==================================================
# Rider Profile
# ==================================================

class RiderProfileView(generics.RetrieveUpdateAPIView):
    """
    Retrieve or update the authenticated rider's profile.
    """

    serializer_class = RiderProfileSerializer
    permission_classes = [IsAuthenticated, IsRider]
    http_method_names = ["get", "put", "patch", "head", "options"]

    def get_object(self):
        return get_object_or_404(
            RiderProfile.objects.select_related("user"),
            user=self.request.user,
        )


# ==================================================
# KYC Submission
# ==================================================

class RiderKYCSubmissionView(APIView):
    """
    Confirm that required KYC documents are present.
    Admin approval remains a separate operation.
    """

    permission_classes = [IsAuthenticated, IsRider]

    def post(self, request):
        rider_profile = get_object_or_404(
            RiderProfile,
            user=request.user,
        )

        missing_documents = []

        if not rider_profile.driver_license:
            missing_documents.append("driver_license")

        if not rider_profile.nin:
            missing_documents.append("nin")

        if missing_documents:
            raise ValidationError({
                "missing_documents": missing_documents,
                "detail": (
                    "Upload your driver's licence and provide "
                    "your NIN before submitting KYC."
                ),
            })

        if (
            rider_profile.verification_status
            == RiderProfile.VerificationStatus.APPROVED
        ):
            raise ValidationError(
                "Your KYC has already been approved."
            )

        if (
            rider_profile.verification_status
            == RiderProfile.VerificationStatus.REJECTED
        ):
            raise ValidationError(
                "Update your rejected KYC information before resubmitting."
            )

        return Response({
            "detail": (
                "KYC documents are present and awaiting admin review."
            ),
            "verification_status": rider_profile.verification_status,
        })


# ==================================================
# Online / Offline Status
# ==================================================

class RiderOnlineStatusSerializer(serializers.Serializer):
    is_online = serializers.BooleanField(required=True)


class RiderOnlineStatusView(APIView):
    """
    Allows an approved and verified rider to go online or offline.

    This endpoint changes is_online only.

    is_available is controlled by AssignmentService and
    must not be manually overridden by the rider.
    """

    permission_classes = [IsAuthenticated, IsRider]

    @transaction.atomic
    def patch(self, request):
        serializer = RiderOnlineStatusSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        is_online = serializer.validated_data["is_online"] # type: ignore

        rider_profile = get_object_or_404(
            RiderProfile.objects.select_for_update(),
            user=request.user,
        )

        if is_online:
            if (
                rider_profile.verification_status
                != RiderProfile.VerificationStatus.APPROVED
            ):
                raise ValidationError(
                    "Your KYC must be approved before going online."
                )

            if not request.user.is_email_verified:
                raise ValidationError(
                    "Verify your email before going online."
                )

            if not request.user.is_phone_verified:
                raise ValidationError(
                    "Verify your phone number before going online."
                )

        rider_profile.is_online = is_online # type: ignore

        rider_profile.save(
            update_fields=[
                "is_online",
                "updated_at",
            ],
        )

        return Response({
            "detail": (
                "You are now online."
                if is_online
                else "You are now offline."
            ),
            "is_online": rider_profile.is_online,
            "is_available": rider_profile.is_available,
        }, status=status.HTTP_200_OK)


# ==================================================
# GPS Location
# ==================================================

class RiderLocationUpdateSerializer(serializers.Serializer):
    latitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=-90,
        max_value=90,
    )

    longitude = serializers.DecimalField(
        max_digits=9,
        decimal_places=6,
        min_value=-180,
        max_value=180,
    )

    speed = serializers.DecimalField(
        max_digits=7,
        decimal_places=2,
        min_value=0,
        required=False,
        default=0,
    )

    heading = serializers.IntegerField(
        min_value=0,
        max_value=359,
        required=False,
        default=0,
    )

    accuracy = serializers.DecimalField(
        max_digits=7,
        decimal_places=2,
        min_value=0,
        required=False,
        default=0,
    )


class RiderLocationView(APIView):
    """
    Create or update the authenticated rider's latest GPS location.
    """

    permission_classes = [IsAuthenticated, IsRider]

    def post(self, request):
        serializer = RiderLocationUpdateSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        location, created = RiderLocation.objects.update_or_create(
            rider=request.user,
            defaults=serializer.validated_data, # type: ignore
        )

        return Response({
            "detail": "Location updated successfully.",
            "location": {
                "latitude": str(location.latitude),
                "longitude": str(location.longitude),
                "speed": str(location.speed),
                "heading": location.heading,
                "accuracy": str(location.accuracy),
                "last_seen": location.last_seen,
            },
        }, status=(
            status.HTTP_201_CREATED
            if created
            else status.HTTP_200_OK
        ))
