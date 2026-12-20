
"""
Rider withdrawal and payout service.

Responsibilities:
- Reserve rider wallet funds when a withdrawal is requested.
- Approve or reject withdrawal requests.
- Initiate Paystack transfers.
- Reconcile transfer outcomes.
- Release reserved funds after rejection or confirmed payout failure.

WalletService remains the sole authority for wallet balance changes.

Important:
A Paystack timeout or uncertain response must never trigger
an automatic second transfer. The existing transfer reference
must be reconciled first.
"""

import logging

from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from riders.models import (
    RiderBankAccount,
    RiderWithdrawal,
)

from wallet.models import WalletTransaction
from wallet.service.wallet_service import WalletService

from order.services.paystack_client import PaystackClient


logger = logging.getLogger(__name__)


class RiderWithdrawalService:
    """
    Business logic for rider wallet withdrawals.
    """

    MIN_AMOUNT = Decimal("0.01")
    MAX_AMOUNT = Decimal("10000000.00")

    # ==================================================
    # Withdrawal request
    # ==================================================

    @classmethod
    @transaction.atomic
    def create_withdrawal(
        cls,
        *,
        rider,
        bank_account_id,
        amount,
    ):
        """
        Create a withdrawal request and reserve its funds.

        The reservation is an immediate wallet debit.
        If withdrawal creation or reservation fails, the
        enclosing database transaction rolls back.
        """

        cls._validate_rider(rider)

        amount = cls._normalize_amount(amount)

        try:
            bank_account = (
                RiderBankAccount.objects
                .select_for_update()
                .get(
                    pk=bank_account_id,
                    rider=rider,
                    is_active=True,
                    is_verified=True,
                )
            )
        except RiderBankAccount.DoesNotExist:
            raise ValidationError(
                "A verified, active bank account belonging "
                "to this rider is required."
            )

        if not bank_account.recipient_code:
            raise ValidationError(
                "The bank account has not been registered "
                "as a Paystack transfer recipient."
            )

        withdrawal = RiderWithdrawal.objects.create(
            rider=rider,
            bank_account=bank_account,
            amount=amount,
            currency="NGN",
            status=RiderWithdrawal.Status.PENDING,
        )

        wallet = WalletService.get_or_create_wallet(
            user=rider,
        )

        reservation = WalletService.debit(
            wallet=wallet,
            amount=amount,
            reference=cls._reservation_reference(withdrawal),
            description=(
                f"Reserved funds for rider withdrawal "
                f"{withdrawal.reference}."
            ),
            transaction_type=(
                WalletTransaction.TransactionType.DEBIT
            ),
        )

        withdrawal.reservation_transaction = reservation
        withdrawal.save(
            update_fields=[
                "reservation_transaction",
                "updated_at",
            ],
        )

        logger.info(
            "Rider withdrawal %s created for rider %s.",
            withdrawal.reference,
            rider.pk,
        )

        return withdrawal

    # ==================================================
    # Admin approval
    # ==================================================

    @classmethod
    @transaction.atomic
    def approve_withdrawal(
        cls,
        *,
        withdrawal_id,
        reviewer,
    ):
        """
        Approve a pending withdrawal.

        Approval does not initiate a Paystack transfer.
        """

        cls._validate_reviewer(reviewer)

        withdrawal = cls._lock_withdrawal(
            withdrawal_id=withdrawal_id,
        )

        if withdrawal.status != RiderWithdrawal.Status.PENDING:
            raise ValidationError(
                "Only pending withdrawals can be approved."
            )

        withdrawal.status = RiderWithdrawal.Status.APPROVED
        withdrawal.reviewed_by = reviewer
        withdrawal.reviewed_at = timezone.now()

        withdrawal.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "updated_at",
            ],
        )

        logger.info(
            "Withdrawal %s approved by %s.",
            withdrawal.reference,
            reviewer.pk,
        )

        return withdrawal

    # ==================================================
    # Admin rejection
    # ==================================================

    @classmethod
    @transaction.atomic
    def reject_withdrawal(
        cls,
        *,
        withdrawal_id,
        reviewer,
        reason,
    ):
        """
        Reject a pending or approved withdrawal.

        Reserved funds are returned through WalletService.
        Processing or completed payouts cannot be rejected.
        """

        cls._validate_reviewer(reviewer)

        reason = str(reason or "").strip()

        if not reason:
            raise ValidationError(
                {"reason": "A rejection reason is required."}
            )

        withdrawal = cls._lock_withdrawal(
            withdrawal_id=withdrawal_id,
        )

        if withdrawal.status == RiderWithdrawal.Status.REJECTED:
            return withdrawal

        if withdrawal.status not in (
            RiderWithdrawal.Status.PENDING,
            RiderWithdrawal.Status.APPROVED,
        ):
            raise ValidationError(
                "This withdrawal can no longer be rejected."
            )

        cls._release_reserved_funds(
            withdrawal=withdrawal,
            description=(
                f"Funds released for rejected rider withdrawal "
                f"{withdrawal.reference}."
            ),
        )

        withdrawal.status = RiderWithdrawal.Status.REJECTED
        withdrawal.reviewed_by = reviewer
        withdrawal.reviewed_at = timezone.now()
        withdrawal.rejection_reason = reason

        withdrawal.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "rejection_reason",
                "release_transaction",
                "updated_at",
            ],
        )

        logger.info(
            "Withdrawal %s rejected by %s.",
            withdrawal.reference,
            reviewer.pk,
        )

        return withdrawal

    # ==================================================
    # Paystack transfer initiation
    # ==================================================

    @classmethod
    def initiate_payout(
        cls,
        *,
        withdrawal_id,
    ):
        """
        Initiate an approved withdrawal through Paystack.

        The database is committed to PROCESSING before the
        outbound request. This prevents concurrent workers
        from initiating the same withdrawal.

        A timeout or connection failure leaves the withdrawal
        in PROCESSING for reconciliation. It is not refunded
        and must not be submitted again automatically.
        """

        with transaction.atomic():
            withdrawal = cls._lock_withdrawal(
                withdrawal_id=withdrawal_id,
            )

            if withdrawal.status != RiderWithdrawal.Status.APPROVED:
                raise ValidationError(
                    "Only approved withdrawals can be paid."
                )

            bank_account = withdrawal.bank_account

            if (
                not bank_account.is_active
                or not bank_account.is_verified
                or not bank_account.recipient_code
            ):
                raise ValidationError(
                    "The withdrawal bank beneficiary is not "
                    "available for payout."
                )

            transfer_reference = cls._transfer_reference(
                withdrawal,
            )

            withdrawal.status = RiderWithdrawal.Status.PROCESSING
            withdrawal.paystack_transfer_reference = (
                transfer_reference
            )

            withdrawal.save(
                update_fields=[
                    "status",
                    "paystack_transfer_reference",
                    "updated_at",
                ],
            )

            amount_kobo = int(
                withdrawal.amount * Decimal("100")
            )

            recipient_code = bank_account.recipient_code
            reason = (
                f"SolidTrack rider withdrawal "
                f"{withdrawal.reference}"
            )

        # Do not hold a database transaction open during
        # the external Paystack HTTP request.
        #
        # If this request times out, the withdrawal remains
        # PROCESSING and must be reconciled by reference.
        response = PaystackClient.initiate_transfer(
            amount_kobo=amount_kobo,
            recipient=recipient_code,
            reference=transfer_reference,
            reason=reason,
        )

        data = response.get("data") or {}

        with transaction.atomic():
            withdrawal = cls._lock_withdrawal(
                withdrawal_id=withdrawal_id,
            )

            if withdrawal.status != RiderWithdrawal.Status.PROCESSING:
                return withdrawal

            withdrawal.paystack_response = response
            withdrawal.paystack_transfer_code = (
                data.get("transfer_code") or ""
            )

            withdrawal.save(
                update_fields=[
                    "paystack_response",
                    "paystack_transfer_code",
                    "updated_at",
                ],
            )

        logger.info(
            "Paystack transfer initiated for withdrawal %s.",
            withdrawal.reference,
        )

        # Initiation is not final payout confirmation.
        return withdrawal

    # ==================================================
    # Transfer reconciliation
    # ==================================================

    @classmethod
    def reconcile_payout(
        cls,
        *,
        withdrawal_id,
    ):
        """
        Query Paystack for the existing transfer reference.

        Recognized final outcomes:
        - success: mark payout successful.
        - failed/reversed: release reserved wallet funds.

        Pending, queued, OTP, and unknown statuses remain
        PROCESSING. No second transfer is initiated here.
        """

        withdrawal = RiderWithdrawal.objects.get(
            pk=withdrawal_id,
        )

        if withdrawal.status in (
            RiderWithdrawal.Status.SUCCESS,
            RiderWithdrawal.Status.FAILED,
            RiderWithdrawal.Status.REJECTED,
        ):
            return withdrawal

        if withdrawal.status != RiderWithdrawal.Status.PROCESSING:
            raise ValidationError(
                "Only processing withdrawals can be reconciled."
            )

        if not withdrawal.paystack_transfer_reference:
            raise ValidationError(
                "No Paystack transfer reference exists."
            )

        response = PaystackClient.verify_transfer(
            reference=withdrawal.paystack_transfer_reference,
        )

        data = response.get("data") or {}
        provider_status = str(
            data.get("status") or ""
        ).strip().lower()

        if provider_status == "success":
            return cls._complete_success(
                withdrawal_id=withdrawal_id,
                response=response,
            )

        if provider_status in ("failed", "reversed"):
            return cls._complete_failure(
                withdrawal_id=withdrawal_id,
                response=response,
                reason=(
                    data.get("failure_reason")
                    or data.get("reason")
                    or f"Paystack transfer {provider_status}."
                ),
            )

        # Pending, queued, OTP, and unknown provider states
        # must not release funds or trigger another transfer.
        with transaction.atomic():
            withdrawal = cls._lock_withdrawal(
                withdrawal_id=withdrawal_id,
            )

            if withdrawal.status == RiderWithdrawal.Status.PROCESSING:
                withdrawal.paystack_response = response
                withdrawal.save(
                    update_fields=[
                        "paystack_response",
                        "updated_at",
                    ],
                )

        return withdrawal
    

    @classmethod
    def handle_transfer_webhook(
        cls,
        *,
        reference,
        event_type,
    ):
        """
        Handle a Paystack transfer webhook.

        The webhook only triggers reconciliation. The
        actual transfer status is verified independently
        against Paystack.

        A SUCCESS withdrawal is normally terminal. The
        exception is a transfer.reversed event, which
        requires fresh provider verification and may
        require releasing the reserved funds.
        """

        withdrawal = (
            RiderWithdrawal.objects
            .filter(
                paystack_transfer_reference=reference,
            )
            .only("pk", "status")
            .first()
        )

        if withdrawal is None:
            logger.warning(
                "Paystack transfer webhook did not match "
                "a rider withdrawal (reference=%s, event=%s).",
                reference,
                event_type,
            )
            return

        if withdrawal.status == RiderWithdrawal.Status.PROCESSING:
            return cls.reconcile_payout(
                withdrawal_id=withdrawal.pk,
            )

        if (
            withdrawal.status == RiderWithdrawal.Status.SUCCESS
            and event_type == "transfer.reversed"
        ):
            response = PaystackClient.verify_transfer(
                reference=reference,
            )

            data = response.get("data") or {}

            if str(data.get("status") or "").strip().lower() != "reversed":
                logger.warning(
                    "Ignoring unconfirmed Paystack reversal "
                    "for withdrawal %s (provider_status=%s).",
                    withdrawal.pk,
                    data.get("status"),
                )
                return

            cls._complete_reversal(
                withdrawal_id=withdrawal.pk,
                response=response,
            )

            return

        logger.info(
            "Ignoring transfer webhook for terminal "
            "withdrawal %s (status=%s, event=%s).",
            withdrawal.pk,
            withdrawal.status,
            event_type,
        )

    # ==================================================
    # Successful payout
    # ==================================================

    @classmethod
    @transaction.atomic
    def _complete_success(
        cls,
        *,
        withdrawal_id,
        response,
    ):
        withdrawal = cls._lock_withdrawal(
            withdrawal_id=withdrawal_id,
        )

        if withdrawal.status == RiderWithdrawal.Status.SUCCESS:
            return withdrawal

        if withdrawal.status != RiderWithdrawal.Status.PROCESSING:
            return withdrawal

        withdrawal.status = RiderWithdrawal.Status.SUCCESS
        withdrawal.paystack_response = response
        withdrawal.payout_completed_at = timezone.now()

        data = response.get("data") or {}

        withdrawal.paystack_transfer_code = (
            data.get("transfer_code")
            or withdrawal.paystack_transfer_code
        )

        withdrawal.save(
            update_fields=[
                "status",
                "paystack_response",
                "payout_completed_at",
                "paystack_transfer_code",
                "updated_at",
            ],
        )

        logger.info(
            "Rider withdrawal %s successfully paid.",
            withdrawal.reference,
        )

        return withdrawal

    # ==================================================
    # Failed payout and refund
    # ==================================================

    @classmethod
    @transaction.atomic
    def _complete_failure(
        cls,
        *,
        withdrawal_id,
        response,
        reason,
    ):
        withdrawal = cls._lock_withdrawal(
            withdrawal_id=withdrawal_id,
        )

        if withdrawal.status == RiderWithdrawal.Status.FAILED:
            return withdrawal

        if withdrawal.status != RiderWithdrawal.Status.PROCESSING:
            return withdrawal

        cls._release_reserved_funds(
            withdrawal=withdrawal,
            description=(
                f"Funds released after failed Paystack payout "
                f"{withdrawal.reference}."
            ),
        )

        withdrawal.status = RiderWithdrawal.Status.FAILED
        withdrawal.paystack_response = response
        withdrawal.failure_reason = str(reason or "Payout failed.")

        withdrawal.save(
            update_fields=[
                "status",
                "paystack_response",
                "failure_reason",
                "release_transaction",
                "updated_at",
            ],
        )

        logger.warning(
            "Rider withdrawal %s failed: %s",
            withdrawal.reference,
            withdrawal.failure_reason,
        )

        return withdrawal
    

    @classmethod
    @transaction.atomic
    def _complete_reversal(
        cls,
        *,
        withdrawal_id,
        response,
    ):
        """
        Handle a Paystack transfer reversal after a payout
        had previously been marked SUCCESS.

        Only a verified Paystack reversal may trigger this
        transition.

        The reserved wallet funds are released exactly once.
        """

        withdrawal = cls._lock_withdrawal(
            withdrawal_id=withdrawal_id,
        )

        # Idempotent replay.
        if withdrawal.status == RiderWithdrawal.Status.FAILED:
            return withdrawal

        # A late reversal is only valid for a previously
        # successful payout. Other states are not changed.
        if withdrawal.status != RiderWithdrawal.Status.SUCCESS:
            return withdrawal

        data = response.get("data") or {}

        provider_status = str(
            data.get("status") or ""
        ).strip().lower()

        if provider_status != "reversed":
            return withdrawal

        release_transaction = cls._release_reserved_funds(
            withdrawal=withdrawal,
            description=(
                f"Refund for reversed rider withdrawal "
                f"{withdrawal.reference}"
            ),
        )

        withdrawal.status = RiderWithdrawal.Status.FAILED
        withdrawal.paystack_response = response
        withdrawal.failure_reason = (
            data.get("reason")
            or data.get("failure_reason")
            or "Paystack reversed the completed transfer."
        )
        withdrawal.release_transaction = release_transaction

        withdrawal.save(
            update_fields=[
                "status",
                "paystack_response",
                "failure_reason",
                "release_transaction",
                "updated_at",
            ],
        )

        logger.warning(
            "Paystack reversed previously successful rider "
            "withdrawal %s. Reserved funds were released.",
            withdrawal.reference,
        )

        return withdrawal

    # ==================================================
    # Wallet reservation release
    # ==================================================

    @classmethod
    def _release_reserved_funds(
        cls,
        *,
        withdrawal,
        description,
    ):
        """
        Return previously reserved funds to the rider.

        This is a system-generated refund, so WalletService.refund()
        must be used instead of WalletService.credit().

        WalletService enforces row locking and idempotency.
        This method must be called inside an atomic block.
        """

        if withdrawal.release_transaction_id:
            return withdrawal.release_transaction

        if not withdrawal.reservation_transaction_id:
            raise ValidationError(
                "The withdrawal has no wallet reservation."
            )

        wallet = WalletService.get_or_create_wallet(
            user=withdrawal.rider,
        )

        release = WalletService.refund(
            wallet=wallet,
            amount=withdrawal.amount,
            reference=cls._release_reference(withdrawal),
            description=description,
        )

        withdrawal.release_transaction = release

        return release

    # ==================================================
    # Internal helpers
    # ==================================================

    @staticmethod
    def _lock_withdrawal(*, withdrawal_id):
        try:
            return (
                RiderWithdrawal.objects
                .select_for_update(of=("self",))
                .select_related(
                    "rider",
                    "bank_account",
                    "reservation_transaction",
                    "release_transaction",
                )
                .get(pk=withdrawal_id)
            )
        except RiderWithdrawal.DoesNotExist:
            raise ValidationError(
                "Rider withdrawal does not exist."
            )

    @staticmethod
    def _validate_rider(rider):
        if rider is None or getattr(rider, "role", None) != "RIDER":
            raise ValidationError(
                "Only registered rider accounts can withdraw."
            )

        from riders.models import RiderProfile

        approved = RiderProfile.objects.filter(
            user=rider,
            verification_status="APPROVED",
        ).exists()

        if not approved:
            raise ValidationError(
                "Your rider account must be approved before "
                "you can request a withdrawal."
            )

    @staticmethod
    def _validate_reviewer(reviewer):
        if reviewer is None or not reviewer.is_staff:
            raise ValidationError(
                "Only authorized staff can review withdrawals."
            )

    @classmethod
    def _normalize_amount(cls, amount):
        try:
            normalized = Decimal(str(amount)).quantize(
                Decimal("0.01")
            )
        except (InvalidOperation, TypeError, ValueError):
            raise ValidationError(
                {"amount": "Enter a valid withdrawal amount."}
            )

        if normalized < cls.MIN_AMOUNT:
            raise ValidationError(
                {"amount": "Withdrawal amount must be positive."}
            )

        if normalized > cls.MAX_AMOUNT:
            raise ValidationError(
                {
                    "amount": (
                        f"Withdrawal amount cannot exceed "
                        f"{cls.MAX_AMOUNT}."
                    )
                }
            )

        return normalized

    @staticmethod
    def _reservation_reference(withdrawal):
        return f"RIDER-WD-RESERVE-{withdrawal.pk}"

    @staticmethod
    def _release_reference(withdrawal):
        return f"RIDER-WD-RELEASE-{withdrawal.pk}"

    @staticmethod
    def _transfer_reference(withdrawal):
        return f"{withdrawal.reference}-TRANSFER"
