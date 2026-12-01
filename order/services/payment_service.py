
"""
Payment service for order settlement.

Responsibilities
----------------
- Generate Dedicated Virtual Accounts (DVAs) for CASH orders
- Initialize card / bank-transfer payments via Paystack
- Verify transactions as a backup for the webhook
- Process Paystack webhooks (charge.success, etc.)

Contract used by CheckoutService
--------------------------------
CheckoutService calls:

    PaymentService.generate_dva(order=..., customer=...)

which returns:

    {
        "reference": "...",
        "account_number": "8xxxxxx",
        "bank_name": "Paystack-Titan",
        "account_name": "Paystack-Titan / <Business> - <Customer>",
    }

Idempotency
-----------
generate_dva is idempotent per order.
Webhook settlement is protected by payment row locking and
successful-payment status checks.
"""

import hashlib
import hmac
import json
import logging
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from order.models import (
    Order,
    OrderPayment,
)

from .exceptions import (
    InvalidWebhookSignature,
    PaymentProviderError,
    WebhookPayloadError,
)

from .paystack_client import PaystackClient


logger = logging.getLogger(__name__)


class PaymentService:
    """
    Order-facing payment operations.
    """

    TRANSACTION_REFERENCE_PREFIX = "TX-"

    # ==================================================
    # DVA generation
    # ==================================================

    @classmethod
    @transaction.atomic
    def generate_dva(
        cls,
        *,
        order,
        customer,
    ):
        """
        Generate a Paystack Dedicated Virtual Account
        for a CASH order.
        """

        if order is None:
            raise ValueError("Order is required.")

        if customer is None:
            raise ValueError("Customer is required.")

        payment = (
            OrderPayment.objects
            .select_for_update(of=("self",))
            .filter(
                order=order,
                status=OrderPayment.PaymentStatus.PENDING,
            )
            .order_by("-created_at")
            .first()
        )

        if payment is None:
            raise ValueError(
                "Order does not have a pending payment."
            )

        existing = cls._extract_dva_details(payment)

        if existing:
            return existing

        first_name, last_name = cls._split_name(
            customer.get_full_name()
            or customer.email
        )

        reference = f"DVA-{payment.pk}"

        try:
            response = PaystackClient.create_dedicated_account(
                customer_email=customer.email,
                first_name=first_name,
                last_name=last_name,
                phone=getattr(
                    customer,
                    "phone_number",
                    "",
                ) or "",
                preferred_bank="paystack-titan",
                metadata={
                    "order_id": str(order.pk),
                    "order_number": order.order_number,
                    "payment_id": str(payment.pk),
                    "reference": reference,
                },
            )

        except PaymentProviderError as exc:
            logger.exception(
                "DVA generation failed for order %s: %s",
                order.pk,
                exc,
            )
            raise

        data = response.get("data") or {}

        account_number = data.get("account_number")
        bank = data.get("bank") or {}

        bank_name = bank.get("name") or "Paystack-Titan"

        account_name = data.get("account_name") or (
            f"Paystack-Titan / {customer.get_full_name()}"
        )

        if not account_number:
            raise PaymentProviderError(
                "Paystack did not return an account number."
            )

        payment.provider_reference = reference

        gateway_response = dict(
            payment.gateway_response or {}
        )

        gateway_response["dva"] = {
            "account_number": account_number,
            "bank_name": bank_name,
            "account_name": account_name,
            "paystack_id": data.get("id"),
            "generated_at": timezone.now().isoformat(),
        }

        payment.gateway_response = gateway_response

        payment.save(
            update_fields=[
                "provider_reference",
                "gateway_response",
                "updated_at",
            ],
        )

        return {
            "reference": reference,
            "account_number": account_number,
            "bank_name": bank_name,
            "account_name": account_name,
        }

    # ==================================================
    # Card / transfer initialization
    # ==================================================

    @classmethod
    @transaction.atomic
    def initialize_transaction(
        cls,
        *,
        order,
        customer,
    ):
        """
        Initialize a Paystack transaction for CARD or
        BANK_TRANSFER orders.
        """

        if order is None:
            raise ValueError("Order is required.")

        if customer is None:
            raise ValueError("Customer is required.")

        payment = (
            OrderPayment.objects
            .select_for_update(of=("self",))
            .filter(
                order=order,
                status=OrderPayment.PaymentStatus.PENDING,
            )
            .order_by("-created_at")
            .first()
        )

        if payment is None:
            raise ValueError(
                "Order does not have a pending payment."
            )

        existing = cls._extract_authorization_url(payment)

        if existing:
            return existing

        reference = f"{cls.TRANSACTION_REFERENCE_PREFIX}{payment.pk}"

        callback_url = getattr(
            settings,
            "PAYSTACK_CALLBACK_URL",
            None,
        )

        response = PaystackClient.initialize_transaction(
            email=customer.email,
            amount_kobo=cls._to_kobo(payment.amount),
            reference=reference,
            callback_url=callback_url,
            metadata={
                "order_id": str(order.pk),
                "order_number": order.order_number,
                "payment_id": str(payment.pk),
            },
        )

        data = response.get("data") or {}

        authorization_url = data.get("authorization_url")

        if not authorization_url:
            raise PaymentProviderError(
                "Paystack did not return an authorization URL."
            )

        payment.provider_reference = reference

        gateway_response = dict(
            payment.gateway_response or {}
        )

        gateway_response["transaction"] = {
            "authorization_url": authorization_url,
            "access_code": data.get("access_code"),
            "reference": data.get("reference") or reference,
            "initialized_at": timezone.now().isoformat(),
        }

        payment.gateway_response = gateway_response

        payment.save(
            update_fields=[
                "provider_reference",
                "gateway_response",
                "updated_at",
            ],
        )

        return {
            "authorization_url": authorization_url,
            "access_code": data.get("access_code"),
            "reference": data.get("reference") or reference,
        }

    # ==================================================
    # Transaction verification
    # ==================================================

    @classmethod
    @transaction.atomic
    def verify_transaction(
        cls,
        *,
        order,
    ):
        """
        Verify a payment directly with Paystack.
        """

        payment = (
            OrderPayment.objects
            .select_for_update(of=("self",))
            .filter(order=order)
            .order_by("-created_at")
            .first()
        )

        if payment is None:
            raise ValueError(
                "Order does not have a payment."
            )

        if payment.status == (
            OrderPayment.PaymentStatus.SUCCESSFUL
        ):
            return payment

        reference = payment.provider_reference

        if not reference:
            raise ValueError(
                "Payment does not have a provider reference."
            )

        response = PaystackClient.verify_transaction(
            reference=reference,
        )

        data = response.get("data") or {}

        if data.get("status") != "success":
            return payment

        cls._settle_order_payment(
            payment=payment,
            provider_payload=data,
        )

        return payment

    # ==================================================
    # Webhook handling
    # ==================================================

    @classmethod
    def handle_webhook(
        cls,
        *,
        payload: bytes,
        signature: str,
    ) -> None:
        """
        Verify and process a Paystack webhook.

        Invalid signatures raise InvalidWebhookSignature.
        Structurally invalid payloads raise WebhookPayloadError.
        """

        cls._verify_signature(
            payload=payload,
            signature=signature,
        )

        try:
            body = json.loads(payload)

        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise WebhookPayloadError(
                "Payload is not valid JSON."
            ) from exc

        if not isinstance(body, dict):
            raise WebhookPayloadError(
                "Webhook payload must be a JSON object."
            )

        event_type = body.get("event")

        if (
            not isinstance(event_type, str)
            or not event_type.strip()
        ):
            raise WebhookPayloadError(
                "Missing or invalid event type."
            )

        event_type = event_type.strip()

        handler = cls._EVENT_HANDLERS.get(event_type)

        if handler is None:
            logger.info(
                "Ignoring unhandled Paystack event: %s",
                event_type,
            )
            return

        data = body.get("data")

        if not isinstance(data, dict):
            raise WebhookPayloadError(
                "Webhook event data must be a JSON object."
            )

        # Execute each supported event exactly once.
        handler(data)

    # ==================================================
    # Charge success
    # ==================================================

    @classmethod
    @transaction.atomic
    def _handle_charge_success(cls, data):
        """
        Handle charge.success for DVA and card payments.
        """

        if not isinstance(data, dict):
            raise WebhookPayloadError(
                "Charge event data must be an object."
            )

        reference = data.get("reference")

        if (
            not isinstance(reference, str)
            or not reference.strip()
        ):
            raise WebhookPayloadError(
                "Charge event is missing its reference."
            )

        reference = reference.strip()

        metadata = data.get("metadata")

        if metadata is None:
            metadata = {}

        if not isinstance(metadata, dict):
            raise WebhookPayloadError(
                "Charge event metadata must be an object."
            )

        payment_id = metadata.get("payment_id")

        payment = (
            OrderPayment.objects
            .select_for_update(of=("self",))
            .filter(provider_reference=reference)
            .first()
        )

        if payment is None and payment_id is not None:
            if not isinstance(payment_id, (str, int)):
                raise WebhookPayloadError(
                    "Charge event payment ID is invalid."
                )

            if isinstance(payment_id, bool):
                raise WebhookPayloadError(
                    "Charge event payment ID is invalid."
                )

            payment = (
                OrderPayment.objects
                .select_for_update(of=("self",))
                .filter(pk=payment_id)
                .first()
            )

        if payment is None:
            logger.warning(
                "Paystack webhook did not match any "
                "OrderPayment (reference=%s).",
                reference,
            )
            return

        if payment.status == (
            OrderPayment.PaymentStatus.SUCCESSFUL
        ):
            return

        # The reference must match the payment being settled.
        if payment.provider_reference != reference:
            raise WebhookPayloadError(
                "Charge reference does not match the payment."
            )

        cls._settle_order_payment(
            payment=payment,
            provider_payload=data,
        )

    # ==================================================
    # Settlement
    # ==================================================


    @classmethod
    def _settle_order_payment(
        cls,
        *,
        payment,
        provider_payload,
    ):
        """
        Mark an OrderPayment SUCCESSFUL and update its Order.

        Settlement requires matching provider reference,
        amount, and currency.
        """

        if not isinstance(provider_payload, dict):
            raise WebhookPayloadError(
                "Payment provider data must be an object."
            )

        provider_reference = provider_payload.get("reference")

        if (
            not isinstance(provider_reference, str)
            or not provider_reference.strip()
        ):
            raise WebhookPayloadError(
                "Payment provider reference is missing."
            )

        if provider_reference.strip() != payment.provider_reference:
            raise WebhookPayloadError(
                "Payment provider reference does not match."
            )

        provider_amount = provider_payload.get("amount")

        try:
            provider_amount = int(provider_amount)

        except (TypeError, ValueError, OverflowError) as exc:
            raise WebhookPayloadError(
                "Payment provider amount is invalid."
            ) from exc

        expected_amount = cls._to_kobo(payment.amount)

        if provider_amount != expected_amount:
            raise WebhookPayloadError(
                "Payment provider amount does not match the order payment."
            )

        # Paystack must explicitly confirm the payment currency.
        provider_currency = provider_payload.get("currency")

        if (
            not isinstance(provider_currency, str)
            or not provider_currency.strip()
        ):
            raise WebhookPayloadError(
                "Payment provider currency is missing or invalid."
            )

        provider_currency = provider_currency.strip().upper()
        expected_currency = (payment.currency or "").strip().upper()

        if provider_currency != expected_currency:
            raise WebhookPayloadError(
                "Payment provider currency does not match the order payment."
            )

        now = timezone.now()

        payment.status = (
            OrderPayment.PaymentStatus.SUCCESSFUL
        )
        payment.paid_at = now

        gateway_response = dict(
            payment.gateway_response or {}
        )

        gateway_response["settlement"] = {
            "settled_at": now.isoformat(),
            "provider_reference": provider_reference,
            "amount": str(provider_amount),
            "currency": provider_currency,
            "channel": provider_payload.get("channel"),
        }

        payment.gateway_response = gateway_response

        payment.save(
            update_fields=[
                "status",
                "paid_at",
                "gateway_response",
                "updated_at",
            ],
        )

        order = (
            Order.objects
            .select_for_update(of=("self",))
            .get(pk=payment.order_id)
        )

        if order.payment_status != Order.PaymentStatus.PAID:
            order.payment_status = Order.PaymentStatus.PAID
            order.paid_at = now

            if order.status == Order.Status.PENDING:
                order.status = Order.Status.CONFIRMED
                order.confirmed_at = now

            order.save(
                update_fields=[
                    "payment_status",
                    "paid_at",
                    "status",
                    "confirmed_at",
                    "updated_at",
                ],
            )

 
    # ==================================================
    # Signature verification
    # ==================================================

    @staticmethod
    def _verify_signature(
        *,
        payload: bytes,
        signature: str,
    ) -> None:
        """
        Verify the Paystack HMAC-SHA512 signature.
        """

        secret = getattr(
            settings,
            "PAYSTACK_SECRET_KEY",
            "",
        )

        if not secret:
            raise InvalidWebhookSignature(
                "PAYSTACK_SECRET_KEY is not configured."
            )

        if not isinstance(payload, bytes):
            raise WebhookPayloadError(
                "Webhook payload must be bytes."
            )

        if not isinstance(signature, str) or not signature:
            raise InvalidWebhookSignature(
                "Webhook signature is missing."
            )

        computed = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha512,
        ).hexdigest()

        if not hmac.compare_digest(computed, signature):
            raise InvalidWebhookSignature(
                "Signature mismatch."
            )

    # ==================================================
    # Helpers
    # ==================================================

    @staticmethod
    def _extract_dva_details(payment):
        gateway_response = payment.gateway_response or {}

        dva = gateway_response.get("dva")

        if not dva:
            return None

        account_number = dva.get("account_number")

        if not account_number:
            return None

        return {
            "reference": payment.provider_reference,
            "account_number": account_number,
            "bank_name": dva.get("bank_name", ""),
            "account_name": dva.get("account_name", ""),
        }

    @staticmethod
    def _extract_authorization_url(payment):
        gateway_response = payment.gateway_response or {}

        transaction_data = gateway_response.get("transaction")

        if not transaction_data:
            return None

        url = transaction_data.get("authorization_url")

        if not url:
            return None

        return {
            "authorization_url": url,
            "access_code": transaction_data.get("access_code"),
            "reference": transaction_data.get("reference"),
        }

    @staticmethod
    def _split_name(full_name):
        parts = (full_name or "").strip().split()

        if not parts:
            return "", ""

        if len(parts) == 1:
            return parts[0], ""

        return parts[0], " ".join(parts[1:])

    @staticmethod
    def _to_kobo(amount) -> int:
        return int(
            (Decimal(str(amount)) * Decimal("100"))
            .quantize(Decimal("1"))
        )

    # ==================================================
    # Event dispatch table
    # ==================================================

    _EVENT_HANDLERS = {}

    # ==================================================
    # Rider withdrawal transfer events
    # ==================================================

    @classmethod
    def _handle_transfer_success(cls, data):
        cls._handle_transfer_event(
            data,
            event_type="transfer.success",
        )

    @classmethod
    def _handle_transfer_failed(cls, data):
        cls._handle_transfer_event(
            data,
            event_type="transfer.failed",
        )

    @classmethod
    def _handle_transfer_reversed(cls, data):
        cls._handle_transfer_event(
            data,
            event_type="transfer.reversed",
        )

    @classmethod
    def _handle_transfer_event(
        cls,
        data,
        *,
        event_type,
    ):
        """
        Route transfer events to the rider withdrawal service.

        The withdrawal service independently verifies the
        transfer with Paystack before applying any changes.
        """

        if not isinstance(data, dict):
            raise WebhookPayloadError(
                "Transfer event data must be an object."
            )

        reference = data.get("reference")

        if (
            not isinstance(reference, str)
            or not reference.strip()
        ):
            raise WebhookPayloadError(
                "Transfer event is missing its reference."
            )

        from riders.withdrawal_services import (
            RiderWithdrawalService,
        )

        RiderWithdrawalService.handle_transfer_webhook(
            reference=reference.strip(),
            event_type=event_type,
        )


# ==================================================
# Bind handlers to event names
# ==================================================

PaymentService._EVENT_HANDLERS = {
    "charge.success": PaymentService._handle_charge_success,

    "transfer.success": PaymentService._handle_transfer_success,
    "transfer.failed": PaymentService._handle_transfer_failed,
    "transfer.reversed": PaymentService._handle_transfer_reversed,
}
