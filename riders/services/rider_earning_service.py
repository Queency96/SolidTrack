
"""
Rider earning settlement service.

Credits riders for completed assignments through WalletService.

Every settlement uses a deterministic reference so retries
cannot double-credit a rider.
"""

import logging
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from riders.models import RiderEarning
from wallet.models import Wallet
from wallet.service.wallet_service import WalletService


logger = logging.getLogger(__name__)


class RiderEarningService:
    """
    Idempotent settlement service for RiderEarning rows.

    WalletService remains the sole authority for wallet
    balance mutations and transaction creation.
    """

    SETTLEMENT_REFERENCE_PREFIX = "RIDER-EARNING-"

    # ==================================================
    # Public API
    # ==================================================

    @classmethod
    @transaction.atomic
    def settle(cls, *, earning):
        """
        Settle one pending rider earning.

        Returns:
            WalletTransaction | None

            None when the earning cannot currently be settled,
            has zero value, or has already been settled without
            a linked wallet transaction.
        """

        if earning is None:
            raise ValueError("Earning is required.")

        earning = (
            RiderEarning.objects
            .select_for_update(of=("self",))
            .select_related(
                "rider",
                "assignment",
                "wallet_transaction",
            )
            .get(pk=earning.pk)
        )

        # --------------------------------------------------
        # Already settled.
        # --------------------------------------------------

        if earning.status == RiderEarning.Status.SETTLED:

            if earning.wallet_transaction_id is None:
                return None

            expected_reference = cls._settlement_reference(
                earning=earning,
            )

            if earning.wallet_transaction.reference != expected_reference:
                raise ValidationError(
                    "The earning is linked to an unexpected "
                    "wallet transaction."
                )

            return earning.wallet_transaction

        # --------------------------------------------------
        # Only pending earnings can be settled.
        # --------------------------------------------------

        if earning.status != RiderEarning.Status.PENDING:

            logger.warning(
                "Cannot settle earning %s in status %s.",
                earning.pk,
                earning.status,
            )

            return None

        rider = earning.rider

        # --------------------------------------------------
        # Check wallet existence.
        #
        # Missing wallets remain retryable. Do not permanently
        # fail an earning because wallet provisioning may be
        # temporarily unavailable.
        # --------------------------------------------------

        wallet = Wallet.objects.filter(
            user=rider,
        ).first()

        if wallet is None:

            logger.warning(
                "Rider %s has no wallet; earning %s remains PENDING.",
                rider.pk,
                earning.pk,
            )

            return None

        # --------------------------------------------------
        # Zero-value earning.
        # --------------------------------------------------

        if earning.net_amount <= Decimal("0.00"):

            earning.status = RiderEarning.Status.SETTLED
            earning.settled_at = timezone.now()

            earning.save(
                update_fields=[
                    "status",
                    "settled_at",
                    "updated_at",
                ],
            )

            return None

        # --------------------------------------------------
        # Deterministic reference.
        # --------------------------------------------------

        reference = cls._settlement_reference(
            earning=earning,
        )

        description = (
            f"Delivery earnings for assignment "
            f"{earning.assignment_id}"
        )

        # --------------------------------------------------
        # Credit through WalletService.
        # --------------------------------------------------

        wallet_transaction = WalletService.credit(
            wallet=wallet,
            amount=earning.net_amount,
            reference=reference,
            description=description,
        )

        # --------------------------------------------------
        # Mark earning settled atomically with wallet credit.
        # --------------------------------------------------

        earning.status = RiderEarning.Status.SETTLED
        earning.settled_at = timezone.now()
        earning.wallet_transaction = wallet_transaction

        earning.save(
            update_fields=[
                "status",
                "settled_at",
                "wallet_transaction",
                "updated_at",
            ],
        )

        logger.info(
            "Settled %s to rider %s for earning %s.",
            earning.net_amount,
            rider.pk,
            earning.pk,
        )

        return wallet_transaction

    # ==================================================
    # Helpers
    # ==================================================

    @classmethod
    def _settlement_reference(cls, *, earning):
        return (
            f"{cls.SETTLEMENT_REFERENCE_PREFIX}"
            f"{earning.pk}"
        )
