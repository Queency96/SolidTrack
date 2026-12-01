import hashlib
import hmac
import json
from unittest.mock import patch
from order.services import PaymentService
from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from order.services.exceptions import (
    InvalidWebhookSignature,
    WebhookPayloadError,
)
from checkout.web_hook_view import MAX_WEBHOOK_BODY_SIZE


class PaystackWebhookViewTests(TestCase):
    """Tests for the Paystack HTTP webhook endpoint."""

    def setUp(self):
        self.url = reverse("paystack-webhook")
        self.signature = "test-paystack-signature"

    def post_webhook(self, payload, signature=None):
        headers = {}

        if signature is not None:
            headers["HTTP_X_PAYSTACK_SIGNATURE"] = signature

        return self.client.post(
            self.url,
            data=payload,
            content_type="application/json",
            **headers,
        )

    @patch("checkout.web_hook_view.PaymentService.handle_webhook")
    def test_valid_webhook_passes_raw_payload_and_signature(
        self,
        mock_handle_webhook,
    ):
        payload = json.dumps({
            "event": "transfer.success",
            "data": {
                "reference": "RIDER-WITHDRAWAL-123",
                "status": "success",
            },
        }).encode("utf-8")

        response = self.post_webhook(
            payload,
            signature=self.signature,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": True})

        mock_handle_webhook.assert_called_once_with(
            payload=payload,
            signature=self.signature,
        )

    @patch("checkout.web_hook_view.PaymentService.handle_webhook")
    def test_missing_signature_returns_401(
        self,
        mock_handle_webhook,
    ):
        payload = b'{"event": "transfer.success"}'

        response = self.post_webhook(payload)

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.json(),
            {"error": "Missing signature."},
        )
        mock_handle_webhook.assert_not_called()

    @patch("checkout.web_hook_view.PaymentService.handle_webhook")
    def test_invalid_signature_returns_401(
        self,
        mock_handle_webhook,
    ):
        mock_handle_webhook.side_effect = (
            InvalidWebhookSignature()
        )

        response = self.post_webhook(
            b'{"event": "transfer.success"}',
            signature=self.signature,
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.json(),
            {"error": "Invalid signature."},
        )

    @patch("checkout.web_hook_view.PaymentService.handle_webhook")
    def test_malformed_payload_returns_400(
        self,
        mock_handle_webhook,
    ):
        mock_handle_webhook.side_effect = (
            WebhookPayloadError("Missing transfer reference.")
        )

        response = self.post_webhook(
            b'{"event": "transfer.success"}',
            signature=self.signature,
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"error": "Malformed payload."},
        )

    @patch("checkout.web_hook_view.PaymentService.handle_webhook")
    def test_unexpected_processing_error_returns_500(
        self,
        mock_handle_webhook,
    ):
        mock_handle_webhook.side_effect = RuntimeError(
            "Unexpected processing failure."
        )

        response = self.post_webhook(
            b'{"event": "transfer.success"}',
            signature=self.signature,
        )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.json(),
            {"error": "Webhook processing failed."},
        )

    @patch("checkout.web_hook_view.PaymentService.handle_webhook")
    def test_unsupported_content_type_returns_400(
        self,
        mock_handle_webhook,
    ):
        response = self.client.post(
            self.url,
            data=b'{"event": "transfer.success"}',
            content_type="text/plain",
            HTTP_X_PAYSTACK_SIGNATURE=self.signature,
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {"error": "Unsupported content type."},
        )
        mock_handle_webhook.assert_not_called()

    @patch("checkout.web_hook_view.PaymentService.handle_webhook")
    def test_oversized_payload_returns_413(
        self,
        mock_handle_webhook,
    ):
        payload = b"x" * (MAX_WEBHOOK_BODY_SIZE + 1)

        response = self.post_webhook(
            payload,
            signature=self.signature,
        )

        self.assertEqual(response.status_code, 413)
        self.assertEqual(
            response.json(),
            {"error": "Payload too large."},
        )
        mock_handle_webhook.assert_not_called()

    @patch("checkout.web_hook_view.PaymentService.handle_webhook")
    def test_get_request_is_not_allowed(
        self,
        mock_handle_webhook,
    ):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 405)
        mock_handle_webhook.assert_not_called()


class PaystackTransferWebhookIntegrationTests(TestCase):
    """
    Exercise the real HTTP endpoint and PaymentService
    transfer-event dispatch.

    The withdrawal service is mocked here because its
    reconciliation behavior is already tested separately
    in riders.tests.RiderWithdrawalServiceTests.
    """

    def setUp(self):
        self.url = reverse("paystack-webhook")

    def sign_payload(self, payload):
        secret = settings.PAYSTACK_SECRET_KEY

        return hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha512,
        ).hexdigest()

    def post_signed_payload(self, payload):
        signature = self.sign_payload(payload)

        return self.client.post(
            self.url,
            data=payload,
            content_type="application/json",
            HTTP_X_PAYSTACK_SIGNATURE=signature,
        )

    def post_signed_event(self, event_type):
        payload = json.dumps({
            "event": event_type,
            "data": {
                "reference": "RIDER-WITHDRAWAL-INTEGRATION-123",
                "status": "success",
            },
        }).encode("utf-8")

        return self.post_signed_payload(payload)
        
    @patch(
        "riders.withdrawal_services."
        "RiderWithdrawalService.handle_transfer_webhook"
    )
    def test_transfer_success_reaches_withdrawal_service(
        self,
        mock_handle_transfer,
    ):
        response = self.post_signed_event("transfer.success")

        self.assertEqual(response.status_code, 200)

        mock_handle_transfer.assert_called_once_with(
            reference="RIDER-WITHDRAWAL-INTEGRATION-123",
            event_type="transfer.success",
        )

    @patch(
        "riders.withdrawal_services."
        "RiderWithdrawalService.handle_transfer_webhook"
    )
    def test_transfer_failed_reaches_withdrawal_service(
        self,
        mock_handle_transfer,
    ):
        response = self.post_signed_event("transfer.failed")

        self.assertEqual(response.status_code, 200)

        mock_handle_transfer.assert_called_once_with(
            reference="RIDER-WITHDRAWAL-INTEGRATION-123",
            event_type="transfer.failed",
        )

    @patch(
        "riders.withdrawal_services."
        "RiderWithdrawalService.handle_transfer_webhook"
    )
    def test_transfer_reversed_reaches_withdrawal_service(
        self,
        mock_handle_transfer,
    ):
        response = self.post_signed_event("transfer.reversed")

        self.assertEqual(response.status_code, 200)

        mock_handle_transfer.assert_called_once_with(
            reference="RIDER-WITHDRAWAL-INTEGRATION-123",
            event_type="transfer.reversed",
        )
    
    def test_service_rejects_signed_non_object_json_payloads(self):
        invalid_values = [
            [],
            "invalid",
            123,
            None,
        ]

        for value in invalid_values:
            with self.subTest(value=value):
                payload = json.dumps(value).encode("utf-8")
                signature = self.sign_payload(payload)

                with self.assertRaises(WebhookPayloadError):
                    PaymentService.handle_webhook(
                        payload=payload,
                        signature=signature,
                    )


    def test_http_endpoint_returns_400_for_signed_non_object_json(self):
        invalid_values = [
            [],
            "invalid",
            123,
            None,
        ]

        for value in invalid_values:
            with self.subTest(value=value):
                payload = json.dumps(value).encode("utf-8")

                response = self.post_signed_payload(payload)

                self.assertEqual(response.status_code, 400)
                self.assertEqual(
                    response.json(),
                    {"error": "Malformed payload."},
                )