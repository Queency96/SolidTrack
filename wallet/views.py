
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from administration.permissions import HasAdminPermission

from .models import Wallet
from .serializers import (
    WalletSerializer,
    WalletTransactionSerializer,
)
from .service.wallet_service import WalletService


class WalletView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        wallet = get_object_or_404(
            Wallet,
            user=request.user,
        )

        serializer = WalletSerializer(wallet)

        return Response(serializer.data)


class WalletTransactionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        wallet = get_object_or_404(
            Wallet,
            user=request.user,
        )

        transactions = (
            wallet.transactions
            .all()
            .order_by("-created_at")
        )

        serializer = WalletTransactionSerializer(
            transactions,
            many=True,
        )

        return Response(serializer.data)


class AdminWalletListView(APIView):
    """
    List all wallets.

    Requires administration.view_wallets.
    """

    permission_classes = [
        IsAuthenticated,
        HasAdminPermission,
    ]

    required_permission = "administration.view_wallets"

    def get(self, request):
        wallets = (
            Wallet.objects
            .select_related("user")
            .all()
            .order_by("-created_at")
        )

        serializer = WalletSerializer(
            wallets,
            many=True,
        )

        return Response({
            "success": True,
            "data": serializer.data,
        })


class AdminWalletDetailView(APIView):
    """
    Retrieve a wallet and its transaction history.

    Requires administration.view_wallets.
    """

    permission_classes = [
        IsAuthenticated,
        HasAdminPermission,
    ]

    required_permission = "administration.view_wallets"

    def get(self, request, wallet_id):
        wallet = get_object_or_404(
            Wallet.objects.select_related("user"),
            pk=wallet_id,
        )

        transactions = (
            wallet.transactions
            .all()
            .order_by("-created_at")
        )

        return Response({
            "success": True,
            "data": {
                "wallet": WalletSerializer(wallet).data,
                "transactions": WalletTransactionSerializer(
                    transactions,
                    many=True,
                ).data,
            },
        })


class AdminWalletAdjustmentView(APIView):
    """
    Perform an administrative wallet credit or debit.

    Requires administration.manage_wallets.

    All balance mutations go through WalletService.
    """

    permission_classes = [
        IsAuthenticated,
        HasAdminPermission,
    ]

    required_permission = "administration.manage_wallets"

    def post(self, request, wallet_id):
        wallet = get_object_or_404(
            Wallet,
            pk=wallet_id,
        )

        adjustment_type = request.data.get("type")
        raw_amount = request.data.get("amount")
        reference = request.data.get("reference")
        description = request.data.get("description", "")

        if adjustment_type not in ("CREDIT", "DEBIT"):
            raise ValidationError({
                "type": "Type must be CREDIT or DEBIT."
            })

        if raw_amount is None or isinstance(raw_amount, bool):
            raise ValidationError({
                "amount": "A valid amount is required."
            })

        try:
            amount = Decimal(str(raw_amount))
        except (InvalidOperation, TypeError, ValueError):
            raise ValidationError({
                "amount": "Enter a valid decimal amount."
            })

        if not amount.is_finite():
            raise ValidationError({
                "amount": "Amount must be a finite number."
            })

        if not isinstance(reference, str) or not reference.strip():
            raise ValidationError({
                "reference": "A transaction reference is required."
            })

        if not isinstance(description, str):
            raise ValidationError({
                "description": "Description must be text."
            })

        try:
            if adjustment_type == "CREDIT":
                transaction = WalletService.credit(
                    wallet=wallet,
                    amount=amount,
                    reference=reference.strip(),
                    description=description.strip(),
                )
            else:
                transaction = WalletService.debit(
                    wallet=wallet,
                    amount=amount,
                    reference=reference.strip(),
                    description=description.strip(),
                )

        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                detail = exc.message_dict
            else:
                detail = exc.messages

            raise ValidationError(detail) from exc

        wallet.refresh_from_db()

        return Response(
            {
                "success": True,
                "message": "Wallet adjustment processed successfully.",
                "data": {
                    "wallet": WalletSerializer(wallet).data,
                    "transaction": WalletTransactionSerializer(
                        transaction
                    ).data,
                },
            },
            status=status.HTTP_200_OK,
        )
