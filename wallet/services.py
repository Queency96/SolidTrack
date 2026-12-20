
"""
Refund orchestration for fulfillment failures.

RefundService calculates the refundable amount and delegates
all wallet mutations to WalletService.

Refund rules
------------
For a fulfillment that cannot be completed:

    refundable_subtotal = sum of subtotals of all
                          UNAVAILABLE items where
                          item.is_refundable is True

    refund              = refundable_subtotal
                        + 100% of fulfillment delivery_fee
                        + 100% of fulfillment service_fee
                        + 100% of fulfillment insurance_fee
                        - fulfillment discount_amount

Perishable/non-refundable items are excluded according to
the OrderItem.is_refundable policy.

Fees are returned in full because the fulfillment did not
complete and no delivery occurred.

WalletService is the sole authority for wallet balance
mutations and transaction creation.
"""

import logging

from decimal import Decimal

from order.models import OrderItem
from wallet.service.wallet_service import WalletService


logger = logging.getLogger(__name__)


class RefundService:
    """Idempotent refund orchestration for failed fulfillments."""

    REFUND_REFERENCE_PREFIX = "REF-FULFILLMENT-"

    # ==================================================
    # Public API
    # ==================================================

    @classmethod
    def refund_fulfillment(
        cls,
        *,
        fulfillment,
        reason="",
    ):
        """
        Refund the customer for a failed fulfillment.

        Repeated calls with the same fulfillment return the
        original successful WalletTransaction without
        crediting the wallet again.

        Refunds are permitted even when the customer's wallet
        is inactive. WalletService controls this exception.

        Returns:
            WalletTransaction | None
            None when the computed refund is zero.
        """

        if fulfillment is None:
            raise ValueError("Fulfillment is required.")

        if fulfillment.order is None:
            raise ValueError("Fulfillment has no order.")

        customer = fulfillment.order.customer

        if customer is None:
            raise ValueError(
                "Fulfillment order has no customer."
            )

        # --------------------------------------------------
        # Compute refund.
        # --------------------------------------------------

        amount, breakdown = cls.compute_refund(
            fulfillment=fulfillment,
        )

        if amount <= Decimal("0.00"):
            logger.info(
                "Refund for fulfillment %s computed to zero "
                "(refundable=%s, non_refundable=%s)",
                fulfillment.pk,
                breakdown["refundable_subtotal"],
                breakdown["non_refundable_subtotal"],
            )
            return None

        # --------------------------------------------------
        # Build deterministic reference.
        # --------------------------------------------------

        reference = cls._idempotency_reference(
            fulfillment=fulfillment,
        )

        description = cls._build_description(
            fulfillment=fulfillment,
            breakdown=breakdown,
            reason=reason,
        )

        # --------------------------------------------------
        # Delegate the actual balance mutation and transaction
        # creation to WalletService.
        #
        # WalletService handles:
        # - Wallet row locking
        # - Inactive-wallet refund exception
        # - Reference-based idempotency
        # - Conflicting reference rejection
        # - Amount and balance limits
        # - Transaction creation
        # - Safe IntegrityError recovery
        # --------------------------------------------------

        wallet = WalletService.get_or_create_wallet(
            user=customer,
        )

        transaction_row = WalletService.refund(
            wallet=wallet,
            amount=amount,
            reference=reference,
            description=description,
        )

        logger.info(
            "Refunded %s to wallet %s for fulfillment %s",
            amount,
            wallet.pk,
            fulfillment.pk,
        )

        return transaction_row

    # ==================================================
    # Refund computation
    # ==================================================

    @classmethod
    def compute_refund(cls, *, fulfillment):
        """
        Compute the refund amount and its breakdown.

        Returns:
            tuple:
                Decimal: refund amount
                dict: refund calculation breakdown
        """

        unavailable_items = list(
            OrderItem.objects.filter(
                fulfillment=fulfillment,
                fulfillment_status=(
                    OrderItem
                    .FulfillmentStatus
                    .UNAVAILABLE
                ),
            )
        )

        refundable_subtotal = Decimal("0.00")
        non_refundable_subtotal = Decimal("0.00")

        for item in unavailable_items:
            subtotal = Decimal(str(item.subtotal))

            if item.is_refundable:
                refundable_subtotal += subtotal
            else:
                non_refundable_subtotal += subtotal

        # --------------------------------------------------
        # Fees: 100% refunded on fulfillment failure.
        # --------------------------------------------------

        delivery_fee = Decimal(
            str(fulfillment.delivery_fee or 0)
        )

        service_fee = Decimal(
            str(fulfillment.service_fee or 0)
        )

        insurance_fee = Decimal(
            str(fulfillment.insurance_fee or 0)
        )

        discount_amount = Decimal(
            str(fulfillment.discount_amount or 0)
        )

        fees_refunded = (
            delivery_fee
            + service_fee
            + insurance_fee
        )

        amount = (
            refundable_subtotal
            + fees_refunded
            - discount_amount
        )

        if amount < Decimal("0.00"):
            amount = Decimal("0.00")

        amount = amount.quantize(Decimal("0.01"))

        return amount, {
            "refundable_subtotal": (
                refundable_subtotal.quantize(
                    Decimal("0.01")
                )
            ),
            "non_refundable_subtotal": (
                non_refundable_subtotal.quantize(
                    Decimal("0.01")
                )
            ),
            "delivery_fee": delivery_fee.quantize(
                Decimal("0.01")
            ),
            "service_fee": service_fee.quantize(
                Decimal("0.01")
            ),
            "insurance_fee": insurance_fee.quantize(
                Decimal("0.01")
            ),
            "fees_refunded": fees_refunded.quantize(
                Decimal("0.01")
            ),
            "discount_amount": discount_amount.quantize(
                Decimal("0.01")
            ),
            "total": amount,
        }

    # ==================================================
    # Helpers
    # ==================================================

    @classmethod
    def _idempotency_reference(cls, *, fulfillment):
        return (
            f"{cls.REFUND_REFERENCE_PREFIX}"
            f"{fulfillment.pk}"
        )

    @staticmethod
    def _build_description(
        *,
        fulfillment,
        breakdown,
        reason,
    ):
        parts = [
            f"Refund for fulfillment {fulfillment.pk}",
        ]

        if reason:
            parts.append(f"Reason: {reason}")

        parts.append(
            "Refundable items: "
            f"{breakdown['refundable_subtotal']}"
        )

        if (
            breakdown["non_refundable_subtotal"]
            > Decimal("0.00")
        ):
            parts.append(
                "Non-refundable items: "
                f"{breakdown['non_refundable_subtotal']}"
            )

        parts.append(
            f"Fees refunded: {breakdown['fees_refunded']}"
        )

        parts.append(
            f"Discount deducted: {breakdown['discount_amount']}"
        )

        return " | ".join(parts)
