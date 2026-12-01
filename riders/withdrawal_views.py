from decimal import InvalidOperation
import logging

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from order.services.paystack_client import PaystackClient
from riders.models import RiderBankAccount, RiderWithdrawal
from riders.withdrawal_serializers import (
    RiderBankAccountCreateSerializer,
    RiderBankAccountSerializer,
    RiderWithdrawalCreateSerializer,
    RiderWithdrawalSerializer,
)
from riders.withdrawal_services import RiderWithdrawalService

logger = logging.getLogger(__name__)


def validation_error_detail(exc):
    """Convert Django validation errors into API-friendly details."""
    if hasattr(exc, "message_dict"):
        return exc.message_dict

    if hasattr(exc, "messages"):
        return exc.messages

    return str(exc)


def provider_data(response):
    """Extract Paystack's data object from a successful response."""
    if not isinstance(response, dict) or response.get("status") is not True:
        raise ValueError("Paystack did not confirm the operation.")

    data = response.get("data")

    if not isinstance(data, dict):
        raise ValueError("Paystack returned an invalid response.")

    return data


class RiderBankAccountListCreateView(APIView):
    """
    GET:
        List the authenticated rider's bank accounts.

    POST:
        Resolve a bank account through Paystack, create a transfer
        recipient, and save the verified beneficiary.
    """

    permission_classes = [IsAuthenticated]

    def _check_rider(self, request):
        if getattr(request.user, "role", None) != "RIDER":
            return Response(
                {"detail": "Only riders can manage withdrawal bank accounts."},
                status=status.HTTP_403_FORBIDDEN,
            )

        return None

    def get(self, request):
        error = self._check_rider(request)
        if error:
            return error

        accounts = RiderBankAccount.objects.filter(
            rider=request.user,
            is_active=True,
        ).order_by("-is_default", "-created_at")

        serializer = RiderBankAccountSerializer(accounts, many=True)

        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        error = self._check_rider(request)
        if error:
            return error

        serializer = RiderBankAccountCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        bank_name = serializer.validated_data["bank_name"].strip() # type: ignore
        bank_code = serializer.validated_data["bank_code"].strip() # type: ignore
        account_number = serializer.validated_data["account_number"].strip() # type: ignore

        # Prevent unnecessary Paystack requests for an existing beneficiary.
        existing = RiderBankAccount.objects.filter(
            rider=request.user,
            bank_code=bank_code,
            account_number=account_number,
        ).first()

        if existing:
            return Response(
                {"detail": "This bank account has already been registered."},
                status=status.HTTP_409_CONFLICT,
            )

        paystack = PaystackClient()

        try:
            # Resolve the account name using Paystack.
            resolution = paystack.resolve_bank_account(
                account_number=account_number,
                bank_code=bank_code,
            )
            resolved_data = provider_data(resolution)

            account_name = str(
                resolved_data.get("account_name") or ""
            ).strip()

            resolved_account_number = str(
                resolved_data.get("account_number") or ""
            ).strip()

            if not account_name or not resolved_account_number:
                return Response(
                    {"detail": "Paystack could not verify this bank account."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if resolved_account_number != account_number:
                return Response(
                    {"detail": "The resolved account number does not match."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Register the verified account as a Paystack transfer recipient.
            recipient_response = paystack.create_transfer_recipient(
                name=account_name,
                account_number=account_number,
                bank_code=bank_code,
                description=f"SolidTrack rider withdrawal - {request.user.pk}",
            )
            recipient_data = provider_data(recipient_response)

            recipient_code = str(
                recipient_data.get("recipient_code") or ""
            ).strip()

            if not recipient_code:
                return Response(
                    {"detail": "Paystack did not return a recipient code."},
                    status=status.HTTP_502_BAD_GATEWAY,
                )

        except Exception:
            logger.exception(
                "Unable to register Paystack beneficiary for rider %s",
                request.user.pk,
            )
            return Response(
                {
                    "detail": (
                        "Bank account verification could not be completed. "
                        "Please try again later."
                    )
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        try:
            with transaction.atomic():
                has_default = RiderBankAccount.objects.filter(
                    rider=request.user,
                    is_active=True,
                    is_default=True,
                ).exists()

                account = RiderBankAccount.objects.create(
                    rider=request.user,
                    bank_name=bank_name,
                    bank_code=bank_code,
                    account_number=account_number,
                    account_name=account_name,
                    recipient_code=recipient_code,
                    is_verified=True,
                    is_active=True,
                    is_default=not has_default,
                )

        except IntegrityError:
            logger.warning(
                "Duplicate bank account registration for rider %s",
                request.user.pk,
            )
            return Response(
                {"detail": "This bank account has already been registered."},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            {
                "detail": "Bank account registered successfully.",
                "bank_account": RiderBankAccountSerializer(account).data,
            },
            status=status.HTTP_201_CREATED,
        )


class RiderWithdrawalListCreateView(APIView):
    """
    GET:
        List the authenticated rider's withdrawal history.

    POST:
        Request a withdrawal. Funds are reserved by RiderWithdrawalService.
    """

    permission_classes = [IsAuthenticated]

    def _check_rider(self, request):
        if getattr(request.user, "role", None) != "RIDER":
            return Response(
                {"detail": "Only riders can access withdrawals."},
                status=status.HTTP_403_FORBIDDEN,
            )

        return None

    def get(self, request):
        error = self._check_rider(request)
        if error:
            return error

        withdrawals = (
            RiderWithdrawal.objects
            .filter(rider=request.user)
            .select_related("bank_account")
            .order_by("-created_at")
        )

        serializer = RiderWithdrawalSerializer(withdrawals, many=True)

        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        error = self._check_rider(request)
        if error:
            return error

        serializer = RiderWithdrawalCreateSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)

        try:
            withdrawal = RiderWithdrawalService.create_withdrawal(
                rider=request.user,
                bank_account_id=serializer.validated_data["bank_account_id"], # type: ignore
                amount=serializer.validated_data["amount"], # type: ignore
            )

        except ValidationError as exc:
            return Response(
                {"detail": validation_error_detail(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        except (ValueError, InvalidOperation) as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        except Exception:
            logger.exception(
                "Withdrawal request failed for rider %s",
                request.user.pk,
            )
            return Response(
                {"detail": "Unable to create withdrawal request."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        withdrawal.refresh_from_db() # type: ignore

        return Response(
            {
                "detail": "Withdrawal request submitted successfully.",
                "withdrawal": RiderWithdrawalSerializer(withdrawal).data,
            },
            status=status.HTTP_201_CREATED,
        )


class RiderWithdrawalAdminActionView(APIView):
    """
    Admin actions:
        POST /admin/withdrawals/<id>/approve/
        POST /admin/withdrawals/<id>/reject/

    Rejection requires a reason.
    """

    permission_classes = [IsAdminUser]

    def post(self, request, withdrawal_id, action):
        if action not in ("approve", "reject"):
            return Response(
                {"detail": "Unsupported withdrawal action."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            if action == "approve":
                withdrawal = RiderWithdrawalService.approve_withdrawal(
                    withdrawal_id=withdrawal_id,
                    reviewer=request.user,
                )

            else:
                reason = str(request.data.get("reason") or "").strip()

                if not reason:
                    return Response(
                        {"detail": "A rejection reason is required."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                withdrawal = RiderWithdrawalService.reject_withdrawal(
                    withdrawal_id=withdrawal_id,
                    reviewer=request.user,
                    reason=reason,
                )

        except ValidationError as exc:
            return Response(
                {"detail": validation_error_detail(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        except RiderWithdrawal.DoesNotExist:
            return Response(
                {"detail": "Withdrawal not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        except Exception:
            logger.exception(
                "Admin withdrawal action failed: %s (%s)",
                withdrawal_id,
                action,
            )
            return Response(
                {"detail": "Unable to process this withdrawal action."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        withdrawal.refresh_from_db() # type: ignore

        return Response(
            {
                "detail": f"Withdrawal {action}d successfully.",
                "withdrawal": RiderWithdrawalSerializer(withdrawal).data,
            },
            status=status.HTTP_200_OK,
        )


class RiderWithdrawalPayoutView(APIView):
    """
    Admin payout operations.

    POST /admin/withdrawals/<id>/payout/
        Initiate an approved Paystack transfer.

    POST /admin/withdrawals/<id>/reconcile/
        Verify the existing transfer by its reference.
    """

    permission_classes = [IsAdminUser]

    def post(self, request, withdrawal_id, action):
        if action not in ("payout", "reconcile"):
            return Response(
                {"detail": "Unsupported payout action."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            if action == "payout":
                withdrawal = RiderWithdrawalService.initiate_payout(
                    withdrawal_id=withdrawal_id,
                )
            else:
                withdrawal = RiderWithdrawalService.reconcile_payout(
                    withdrawal_id=withdrawal_id,
                )

        except ValidationError as exc:
            return Response(
                {"detail": validation_error_detail(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        except RiderWithdrawal.DoesNotExist:
            return Response(
                {"detail": "Withdrawal not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        except Exception:
            logger.exception(
                "Withdrawal payout operation failed: %s (%s)",
                withdrawal_id,
                action,
            )
            return Response(
                {
                    "detail": (
                        "The payout operation could not be completed. "
                        "Check the withdrawal status before taking further action."
                    )
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        withdrawal.refresh_from_db() # type: ignore

        return Response(
            {
                "detail": "Payout operation processed.",
                "withdrawal": RiderWithdrawalSerializer(withdrawal).data,
            },
            status=status.HTTP_200_OK,
        )
