from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import (
    IsAuthenticated,
    IsAdminUser,
)
from rest_framework.response import Response
from deliveries.models import (
    Delivery,
    DeliveryAssignment,
    DeliveryOffer,
)
from deliveries.serializers import (
    DeliveryOfferResponseSerializer,
    DeliveryAssignmentSerializer,
    DispatchResultSerializer,
    DeliveryOfferSerializer,
)
from deliveries.dispatch.coordinator import DispatchCoordinator
from deliveries.dispatch.assignment import AssignmentService
from deliveries.dispatch.exceptions import (
    InvalidAssignmentState,
    InvalidOfferState,
)

from riders.delivery_serializers import (
    RiderDeliveryAssignmentSerializer,
    RiderDeliveryOfferSerializer,
)

from riders.permissions import IsRider


# ==========================================================
# Admin dispatch endpoints
# ==========================================================

class TriggerDispatchView(GenericAPIView):
    """
    Manually trigger dispatch for a delivery.

    Automatic dispatch normally starts through
    DeliveryService.create_delivery.
    """

    permission_classes = [IsAdminUser]
    serializer_class = DispatchResultSerializer

    def post(self, request, pk):
        delivery = get_object_or_404(Delivery, pk=pk)

        result = DispatchCoordinator.delivery_created(delivery)

        return Response(
            DispatchResultSerializer(result).data,
            status=(
                status.HTTP_200_OK
                if result.success
                else status.HTTP_400_BAD_REQUEST
            ),
        )


class DispatchDeliveryView(GenericAPIView):
    """
    Start dispatch for a delivery that is not terminal.

    Cancelled deliveries must use AdminRetryDispatchView.
    """

    permission_classes = [IsAdminUser]
    serializer_class = DispatchResultSerializer

    def post(self, request, pk):
        delivery = get_object_or_404(Delivery, pk=pk)

        result = DispatchCoordinator.dispatch(delivery)

        return Response(
            DispatchResultSerializer(result).data,
            status=(
                status.HTTP_200_OK
                if result.success
                else status.HTTP_400_BAD_REQUEST
            ),
        )


class AdminRetryDispatchView(GenericAPIView):
    """
    Restart dispatch for a cancelled delivery.

    A cancelled inactive assignment must first be explicitly
    restarted before a new dispatch cycle can begin.
    """

    permission_classes = [IsAdminUser]
    serializer_class = DispatchResultSerializer

    def post(self, request, pk):
        delivery = get_object_or_404(Delivery, pk=pk)

        if delivery.status == Delivery.DeliveryStatus.CANCELLED:

            assignment = (
                DeliveryAssignment.objects
                .filter(delivery=delivery)
                .order_by("-assigned_at")
                .first()
            )

            if assignment is None:
                return Response(
                    {
                        "success": False,
                        "message": (
                            "Delivery has no assignment to restart."
                        ),
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                AssignmentService.restart_cancelled_assignment(
                    assignment=assignment,
                    restarted_by=request.user,
                )
            except InvalidAssignmentState as exc:
                return Response(
                    {
                        "success": False,
                        "message": str(exc),
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            delivery.refresh_from_db()

        result = DispatchCoordinator.dispatch(delivery)

        return Response(
            DispatchResultSerializer(result).data,
            status=(
                status.HTTP_200_OK
                if result.success
                else status.HTTP_400_BAD_REQUEST
            ),
        )


class ExpireDeliveryOfferView(GenericAPIView):
    """
    Force-expire a delivery offer.

    Normally handled automatically by a Celery worker.
    """

    permission_classes = [IsAdminUser]
    serializer_class = DispatchResultSerializer

    def post(self, request, pk):
        offer = get_object_or_404(DeliveryOffer, pk=pk)

        try:
            result = DispatchCoordinator.offer_expired(offer)

        except InvalidOfferState as exc:
            return Response(
                {
                    "success": False,
                    "message": str(exc),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            DispatchResultSerializer(result).data,
            status=(
                status.HTTP_200_OK
                if result.success
                else status.HTTP_400_BAD_REQUEST
            ),
        )


# ==========================================================
# Rider offer response
# ==========================================================

class DeliveryOfferResponseView(GenericAPIView):
    """
    Rider accepts or rejects a delivery offer.
    """

    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = DeliveryOfferResponseSerializer

    def post(self, request, pk):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        offer = get_object_or_404(
            DeliveryOffer,
            pk=pk,
            rider=request.user,
        )

        result = DispatchCoordinator.respond_to_offer(
            offer=offer,
            action=serializer.validated_data["action"],
            rider=request.user,
            reason=serializer.validated_data.get(
                "rejection_reason",
                "",
            ),
        )

        return Response(
            DispatchResultSerializer(result).data,
            status=(
                status.HTTP_200_OK
                if result.success
                else status.HTTP_400_BAD_REQUEST
            ),
        )


# ==========================================================
# Rider assignment and offer reads
# ==========================================================

class DeliveryAssignmentDetailView(GenericAPIView):
    """
    Retrieve assignment details.

    Visibility:
        - The rider who owns the assignment.
        - Staff or superusers.

    Customers access assignment information through
    the delivery detail endpoint.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = RiderDeliveryAssignmentSerializer

    def get(self, request, pk):
        queryset = DeliveryAssignment.objects.all()

        if not (
            getattr(request.user, "is_staff", False)
            or getattr(request.user, "is_superuser", False)
        ):
            queryset = queryset.filter(rider=request.user)

        assignment = get_object_or_404(queryset, pk=pk)

        return Response(self.get_serializer(assignment).data)


class RiderCurrentAssignmentView(GenericAPIView):
    """
    Return the authenticated rider's current active assignment.

    ASSIGNED is intentionally excluded because the rider
    interacts with the offer before accepting the assignment.
    """

    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryAssignmentSerializer

    def get(self, request):
        assignment = (
            DeliveryAssignment.objects
            .filter(
                rider=request.user, # type: ignore
                is_active=True, # type: ignore
            )
            .exclude(
                status__in=[
                    DeliveryAssignment.AssignmentStatus.COMPLETED,
                    DeliveryAssignment.AssignmentStatus.CANCELLED,
                    DeliveryAssignment.AssignmentStatus.REJECTED,
                    DeliveryAssignment.AssignmentStatus.FAILED,
                    DeliveryAssignment.AssignmentStatus.ASSIGNED,
                ]
            )
            .select_related(
                "delivery",
                "rider",
                "assigned_by",
            )
            .order_by("-assigned_at")
            .first()
        )

        if assignment is None:
            return Response(
                {
                    "success": False,
                    "message": "No active assignment.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(self.get_serializer(assignment).data)


class RiderAssignmentsView(GenericAPIView):
    """
    List all assignments belonging to the authenticated rider.
    """

    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryAssignmentSerializer

    def get(self, request):
        assignments = (
            DeliveryAssignment.objects
            .filter(rider=request.user) # type: ignore
            .select_related(
                "delivery",
                "rider",
                "assigned_by",
            )
            .order_by("-created_at")
        )

        return Response(
            self.get_serializer(
                assignments,
                many=True,
            ).data
        )


class DeliveryOffersView(GenericAPIView):
    """
    List offers belonging to the authenticated rider.
    """

    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryOfferSerializer

    def get(self, request):
        offers = (
            DeliveryOffer.objects
            .filter(rider=request.user) # type: ignore
            .select_related(
                "delivery",
                "rider",
            )
            .order_by("-created_at")
        )

        return Response(
            self.get_serializer(
                offers,
                many=True,
            ).data
        )


class DeliveryOfferDetailView(GenericAPIView):
    """
    Retrieve an offer belonging to the authenticated rider.
    """

    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryOfferSerializer

    def get(self, request, pk):
        offer = get_object_or_404(
            DeliveryOffer,
            pk=pk,
            rider=request.user,
        )

        return Response(self.get_serializer(offer).data)


# ==========================================================
# Rider assignment progression
# ==========================================================

class AcceptAssignmentView(GenericAPIView):
    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryAssignmentSerializer

    def post(self, request, pk):
        assignment = get_object_or_404(
            DeliveryAssignment,
            pk=pk,
            rider=request.user,
        )

        assignment = AssignmentService.accept(assignment)

        return Response(self.get_serializer(assignment).data)


class StartPickupView(GenericAPIView):
    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryAssignmentSerializer

    def post(self, request, pk):
        assignment = get_object_or_404(
            DeliveryAssignment,
            pk=pk,
            rider=request.user,
        )

        assignment = AssignmentService.start_pickup(assignment)

        return Response(self.get_serializer(assignment).data)


class ArrivePickupView(GenericAPIView):
    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryAssignmentSerializer

    def post(self, request, pk):
        assignment = get_object_or_404(
            DeliveryAssignment,
            pk=pk,
            rider=request.user,
        )

        assignment = AssignmentService.arrive_pickup(assignment)

        return Response(self.get_serializer(assignment).data)


class PickupCompletedView(GenericAPIView):
    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryAssignmentSerializer

    def post(self, request, pk):
        assignment = get_object_or_404(
            DeliveryAssignment,
            pk=pk,
            rider=request.user,
        )

        assignment = AssignmentService.pickup_completed(assignment)

        return Response(self.get_serializer(assignment).data)


class StartDeliveryView(GenericAPIView):
    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryAssignmentSerializer

    def post(self, request, pk):
        assignment = get_object_or_404(
            DeliveryAssignment,
            pk=pk,
            rider=request.user,
        )

        assignment = AssignmentService.start_delivery(assignment)

        return Response(self.get_serializer(assignment).data)


class ArriveDestinationView(GenericAPIView):
    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryAssignmentSerializer

    def post(self, request, pk):
        assignment = get_object_or_404(
            DeliveryAssignment,
            pk=pk,
            rider=request.user,
        )

        assignment = AssignmentService.arrive_destination(assignment)

        return Response(self.get_serializer(assignment).data)


class CompleteDeliveryView(GenericAPIView):
    """
    Prevent direct assignment completion.

    Final delivery completion must use the order's rider OTP
    verification endpoint:

        POST /orders/rider-otp/<order_uuid>/verify-otp/

    This ensures customer handover is verified before the
    assignment, delivery, fulfillment, and packages are
    marked as delivered.



    The frontend should obtain the order ID from:
    assignment.delivery.fulfillment.order_id

    """

    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryAssignmentSerializer

    def post(self, request, pk):
        return Response(
            {
                "success": False,
                "message": (
                    "Direct completion is disabled. Submit the "
                    "customer's delivery OTP through the order "
                    "rider OTP verification endpoint."
                ),
                "otp_verification_endpoint": (
                    "/orders/rider-otp/{order_id}/verify-otp/"
                ),
            },
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )


# ==========================================================
# Admin assignment cancellation
# ==========================================================

class AdminCancelAssignmentView(GenericAPIView):
    """
    Admin/staff cancellation of an active assignment.

    Riders cannot cancel assignments.
    Cancellation goes through AssignmentService.
    """

    permission_classes = [IsAdminUser]
    serializer_class = DeliveryAssignmentSerializer

    def post(self, request, pk):
        assignment = get_object_or_404(
            DeliveryAssignment,
            pk=pk,
        )

        reason = request.data.get("reason", "")

        assignment = AssignmentService.cancel_by_admin(
            assignment=assignment,
            cancelled_by=request.user,
            reason=reason,
        )

        return Response(self.get_serializer(assignment).data)