
from rest_framework import generics
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import IsAuthenticated

from riders.permissions import IsRider
from riders.proof_serializers import RiderDeliveryProofSerializer


class RiderDeliveryProofSubmissionView(generics.CreateAPIView):
    """
    Submit photo and signature proof for an assigned delivery.

    Only the assigned rider can submit proof, and only after
    reaching the delivery destination.

    Proof submission does not complete the delivery.
    Customer OTP verification remains mandatory.
    """

    permission_classes = [IsAuthenticated, IsRider]
    serializer_class = RiderDeliveryProofSerializer
    parser_classes = [MultiPartParser, FormParser]
