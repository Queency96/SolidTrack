
import hashlib
import hmac
import json
from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from django.test import TestCase, override_settings

from accounts.models import User
from order.models import Order, OrderPayment
from order.services.exceptions import WebhookPayloadError
from order.services.payment_service import PaymentService


@override_settings(
    PAYSTACK_SECRET_KEY="sk_test_solidtrack_webhook_secret"
)
class PaymentServiceTests(TestCase):
    """
    Regression tests for Paystack order payment processing.
    """

    def setUp(self):
        self.customer = User.objects.create(
            email="payment-customer@example.com",
            first_name="Payment",
            last_name="Customer",
            phone_number="08030000001",
            role=User.Roles.CUSTOMER,
        )

        self.order = Order.objects.create(
            customer=self.customer,
            order_number="ST-PAY-TEST-001",
            subtotal=Decimal("125.00"),
            total_amount=Decimal("125.00"),
            currency="NGN",
            status=Order.Status.PENDING,
            payment_status=Order.PaymentStatus.PENDING,
        )

        self.payment = OrderPayment.objects.create(
            order=self.order,
            user=self.customer,
            payment_method=OrderPayment.PaymentMethod.CARD,
            provider=OrderPayment.PaymentProvider.PAYSTACK,
            status=OrderPayment.PaymentStatus.PENDING,
            amount=Decimal("125.00"),
            currency="NGN",
            provider_reference="TX-ST-PAY-TEST-001",
        )

    # ==================================================
    # Helpers
    # ==================================================

    def make_payload(self, event_type, data):
        return json.dumps({
            "event": event_type,
            "data": data,
        }).encode("utf-8")

    def sign_payload(self, payload):
        return hmac.new(
            settings.PAYSTACK_SECRET_KEY.encode("utf-8"),
            payload,
            hashlib.sha512,
        ).hexdigest()

    def send_webhook(self, event_type, data):
        payload = self.make_payload(
            event_type,
            data,
        )

        PaymentService.handle_webhook(
            payload=payload,
            signature=self.sign_payload(payload),
        )

    def successful_charge_data(self, **overrides):
        data = {
            "status": "success",
            "reference": self.payment.provider_reference,
            "amount": 12500,
            "currency": "NGN",
            "channel": "card",
            "metadata": {
                "payment_id": str(self.payment.pk),
                "order_id": str(self.order.pk),
            },
        }

        data.update(overrides)

        return data

    # ==================================================
    # Successful settlement
    # ==================================================

    def test_successful_charge_webhook_settles_payment_and_order(self):
        self.send_webhook(
            "charge.success",
            self.successful_charge_data(),
        )

        self.payment.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.SUCCESSFUL,
        )

        self.assertIsNotNone(self.payment.paid_at)

        self.assertEqual(
            self.order.payment_status,
            Order.PaymentStatus.PAID,
        )

        self.assertEqual(
            self.order.status,
            Order.Status.CONFIRMED,
        )

        self.assertIsNotNone(self.order.paid_at)
        self.assertIsNotNone(self.order.confirmed_at)

    # ==================================================
    # Idempotency
    # ==================================================

    def test_duplicate_charge_webhook_does_not_settle_twice(self):
        data = self.successful_charge_data()

        self.send_webhook("charge.success", data)

        self.payment.refresh_from_db()

        original_paid_at = self.payment.paid_at

        self.send_webhook("charge.success", data)

        self.payment.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.SUCCESSFUL,
        )

        self.assertEqual(
            self.payment.paid_at,
            original_paid_at,
        )

        self.assertEqual(
            self.order.payment_status,
            Order.PaymentStatus.PAID,
        )

    # ==================================================
    # Reference validation
    # ==================================================

    def test_charge_webhook_rejects_mismatched_reference(self):
        data = self.successful_charge_data(
            reference="TX-ANOTHER-PAYMENT",
        )

        with self.assertRaises(WebhookPayloadError):
            self.send_webhook(
                "charge.success",
                data,
            )

        self.payment.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.PENDING,
        )

        self.assertEqual(
            self.order.payment_status,
            Order.PaymentStatus.PENDING,
        )

    # ==================================================
    # Amount validation
    # ==================================================

    def test_charge_webhook_rejects_incorrect_amount(self):
        data = self.successful_charge_data(
            amount=10000,
        )

        with self.assertRaises(WebhookPayloadError):
            self.send_webhook(
                "charge.success",
                data,
            )

        self.payment.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.PENDING,
        )

        self.assertEqual(
            self.order.payment_status,
            Order.PaymentStatus.PENDING,
        )

    # ==================================================
    # Metadata validation
    # ==================================================

    def test_charge_webhook_rejects_non_object_metadata(self):
        data = self.successful_charge_data(
            metadata=["invalid", "metadata"],
        )

        with self.assertRaises(WebhookPayloadError):
            self.send_webhook(
                "charge.success",
                data,
            )

        self.payment.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.PENDING,
        )

    # ==================================================
    # Invalid charge data
    # ==================================================

    def test_charge_webhook_rejects_missing_reference(self):
        data = self.successful_charge_data(
            reference=None,
        )

        with self.assertRaises(WebhookPayloadError):
            self.send_webhook(
                "charge.success",
                data,
            )

        self.payment.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.PENDING,
        )

    def test_charge_webhook_rejects_invalid_amount(self):
        data = self.successful_charge_data(
            amount="invalid",
        )

        with self.assertRaises(WebhookPayloadError):
            self.send_webhook(
                "charge.success",
                data,
            )

        self.payment.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.PENDING,
        )

    # ==================================================
    # Unsupported events
    # ==================================================

    def test_unsupported_webhook_event_is_ignored(self):
        self.send_webhook(
            "customeridentification.success",
            {
                "id": 123,
            },
        )

        self.payment.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.PENDING,
        )

        self.assertEqual(
            self.order.payment_status,
            Order.PaymentStatus.PENDING,
        )

    # ==================================================
    # Direct Paystack verification
    # ==================================================

    @patch(
        "order.services.payment_service.PaystackClient.verify_transaction"
    )
    def test_successful_transaction_verification_settles_order(
        self,
        mock_verify,
    ):
        mock_verify.return_value = {
            "status": True,
            "data": {
                "status": "success",
                "reference": self.payment.provider_reference,
                "amount": 12500,
                "currency": "NGN",
                "channel": "card",
            },
        }

        PaymentService.verify_transaction(
            order=self.order,
        )

        mock_verify.assert_called_once_with(
            reference=self.payment.provider_reference,
        )

        self.payment.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.SUCCESSFUL,
        )

        self.assertIsNotNone(self.payment.paid_at)

        self.assertEqual(
            self.order.payment_status,
            Order.PaymentStatus.PAID,
        )

    @patch(
        "order.services.payment_service.PaystackClient.verify_transaction"
    )
    def test_unsuccessful_transaction_verification_does_not_settle(
        self,
        mock_verify,
    ):
        mock_verify.return_value = {
            "status": True,
            "data": {
                "status": "failed",
                "reference": self.payment.provider_reference,
                "amount": 12500,
                "currency": "NGN",
            },
        }

        PaymentService.verify_transaction(
            order=self.order,
        )

        self.payment.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.PENDING,
        )

        self.assertEqual(
            self.order.payment_status,
            Order.PaymentStatus.PENDING,
        )

        self.assertIsNone(self.payment.paid_at)

    # ==================================================
    # Invalid provider verification response
    # ==================================================

    @patch(
        "order.services.payment_service.PaystackClient.verify_transaction"
    )
    def test_verification_rejects_mismatched_reference(
        self,
        mock_verify,
    ):
        mock_verify.return_value = {
            "status": True,
            "data": {
                "status": "success",
                "reference": "TX-WRONG-REFERENCE",
                "amount": 12500,
                "currency": "NGN",
            },
        }

        with self.assertRaises(WebhookPayloadError):
            PaymentService.verify_transaction(
                order=self.order,
            )

        self.payment.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.PENDING,
        )

        self.assertEqual(
            self.order.payment_status,
            Order.PaymentStatus.PENDING,
        )
        
    def test_charge_success_rejects_currency_mismatch(self):
        data = self.successful_charge_data()
        data["currency"] = "USD"

        with self.assertRaises(WebhookPayloadError):
            self.send_webhook("charge.success", data)

        self.payment.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.PENDING,
        )
        self.assertIsNone(self.payment.paid_at)

        self.assertEqual(
            self.order.payment_status,
            Order.PaymentStatus.PENDING,
        )
        self.assertIsNone(self.order.paid_at)

    def test_charge_success_rejects_missing_currency(self):
        data = self.successful_charge_data()
        data.pop("currency", None)

        with self.assertRaises(WebhookPayloadError):
            self.send_webhook("charge.success", data)

        self.payment.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(
            self.payment.status,
            OrderPayment.PaymentStatus.PENDING,
        )
        self.assertIsNone(self.payment.paid_at)

        self.assertEqual(
            self.order.payment_status,
            Order.PaymentStatus.PENDING,
        )
        self.assertIsNone(self.order.paid_at)
