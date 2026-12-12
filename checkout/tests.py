
import hashlib
import hmac
import json
from decimal import Decimal
from datetime import timedelta
from types import SimpleNamespace
import uuid
from unittest.mock import Mock, patch

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from order.services import PaymentService
from order.services.exceptions import (
    InvalidWebhookSignature,
    WebhookPayloadError,
)
from checkout.web_hook_view import MAX_WEBHOOK_BODY_SIZE
from checkout.services.checkout_service import CheckoutService
from promotions.models import Coupon, CouponRedemption

from django.contrib.auth import get_user_model

from cart.models import Cart, CartItem
from order.models import (
    Order,
    OrderItem,
    OrderFulfillment,
    OrderAddress,
)
from vendors.models import (
    Product,
    ProductCategory,
    VendorStore,
)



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


class CheckoutCouponCalculationTests(TestCase):
    """Unit tests for coupon discount calculation and allocation."""

    def test_percentage_coupon_calculates_expected_discount(self):
        coupon = SimpleNamespace(
            discount_type=Coupon.DiscountType.PERCENTAGE,
            discount_value=Decimal("15.00"),
            maximum_discount_amount=None,
        )

        discount = CheckoutService._calculate_coupon_discount(
            coupon=coupon,
            subtotal=Decimal("200.00"),
        )

        self.assertEqual(discount, Decimal("30.00"))

    def test_fixed_amount_coupon_calculates_expected_discount(self):
        coupon = SimpleNamespace(
            discount_type=Coupon.DiscountType.FIXED_AMOUNT,
            discount_value=Decimal("25.00"),
            maximum_discount_amount=None,
        )

        discount = CheckoutService._calculate_coupon_discount(
            coupon=coupon,
            subtotal=Decimal("200.00"),
        )

        self.assertEqual(discount, Decimal("25.00"))

    def test_coupon_discount_respects_maximum_discount_cap(self):
        coupon = SimpleNamespace(
            discount_type=Coupon.DiscountType.PERCENTAGE,
            discount_value=Decimal("50.00"),
            maximum_discount_amount=Decimal("20.00"),
        )

        discount = CheckoutService._calculate_coupon_discount(
            coupon=coupon,
            subtotal=Decimal("100.00"),
        )

        self.assertEqual(discount, Decimal("20.00"))

    def test_coupon_discount_cannot_exceed_product_subtotal(self):
        coupon = SimpleNamespace(
            discount_type=Coupon.DiscountType.FIXED_AMOUNT,
            discount_value=Decimal("150.00"),
            maximum_discount_amount=None,
        )

        discount = CheckoutService._calculate_coupon_discount(
            coupon=coupon,
            subtotal=Decimal("100.00"),
        )

        self.assertEqual(discount, Decimal("100.00"))

    def test_unsupported_discount_type_is_rejected(self):
        coupon = SimpleNamespace(
            discount_type="UNSUPPORTED",
            discount_value=Decimal("10.00"),
            maximum_discount_amount=None,
        )

        with self.assertRaisesMessage(
            ValueError,
            "This coupon has an unsupported discount type.",
        ):
            CheckoutService._calculate_coupon_discount(
                coupon=coupon,
                subtotal=Decimal("100.00"),
            )

    def test_coupon_discount_is_allocated_proportionally_across_stores(self):
        cart_items = [
            SimpleNamespace(
                product=SimpleNamespace(store_id=1),
                unit_price=Decimal("60.00"),
                quantity=1,
            ),
            SimpleNamespace(
                product=SimpleNamespace(store_id=2),
                unit_price=Decimal("40.00"),
                quantity=1,
            ),
        ]
        pricing_by_store = {
            1: {"total": Decimal("15.00")},
            2: {"total": Decimal("10.00")},
        }

        CheckoutService._allocate_coupon_discount(
            pricing_by_store=pricing_by_store,
            cart_items=cart_items,
            discount_amount=Decimal("10.00"),
        )

        self.assertEqual(
            pricing_by_store[1]["coupon_discount_amount"],
            Decimal("6.00"),
        )
        self.assertEqual(
            pricing_by_store[2]["coupon_discount_amount"],
            Decimal("4.00"),
        )
        self.assertEqual(
            pricing_by_store[1]["total"],
            Decimal("9.00"),
        )
        self.assertEqual(
            pricing_by_store[2]["total"],
            Decimal("6.00"),
        )

    def test_coupon_allocation_assigns_rounding_remainder_without_losing_value(self):
        cart_items = [
            SimpleNamespace(
                product=SimpleNamespace(store_id=1),
                unit_price=Decimal("1.00"),
                quantity=1,
            ),
            SimpleNamespace(
                product=SimpleNamespace(store_id=2),
                unit_price=Decimal("1.00"),
                quantity=1,
            ),
            SimpleNamespace(
                product=SimpleNamespace(store_id=3),
                unit_price=Decimal("1.00"),
                quantity=1,
            ),
        ]
        pricing_by_store = {
            1: {"total": Decimal("10.00")},
            2: {"total": Decimal("10.00")},
            3: {"total": Decimal("10.00")},
        }

        CheckoutService._allocate_coupon_discount(
            pricing_by_store=pricing_by_store,
            cart_items=cart_items,
            discount_amount=Decimal("1.00"),
        )

        allocations = [
            pricing_by_store[store_id]["coupon_discount_amount"]
            for store_id in (1, 2, 3)
        ]

        self.assertEqual(sum(allocations), Decimal("1.00"))
        self.assertEqual(allocations, [
            Decimal("0.33"),
            Decimal("0.33"),
            Decimal("0.34"),
        ])

    def test_zero_coupon_discount_initializes_store_allocations(self):
        cart_items = [
            SimpleNamespace(
                product=SimpleNamespace(store_id=1),
                unit_price=Decimal("50.00"),
                quantity=1,
            ),
        ]
        pricing_by_store = {
            1: {"total": Decimal("12.00")},
        }

        CheckoutService._allocate_coupon_discount(
            pricing_by_store=pricing_by_store,
            cart_items=cart_items,
            discount_amount=Decimal("0.00"),
        )

        self.assertEqual(
            pricing_by_store[1]["coupon_discount_amount"],
            Decimal("0.00"),
        )
        self.assertEqual(
            pricing_by_store[1]["total"],
            Decimal("12.00"),
        )


class CheckoutCouponEligibilityTests(TestCase):
    """Tests for coupon lookup, validity dates, and usage limits."""

    def setUp(self):
        self.now = timezone.now()

        # Customer is a UUID because CouponRedemption.customer
        # references the UUID-based accounts.User model.
        self.customer = uuid.uuid4()

    def create_coupon(self, **overrides):
        values = {
            "code": "SAVE10",
            "name": "Save ten",
            "discount_type": Coupon.DiscountType.PERCENTAGE,
            "discount_value": Decimal("10.00"),
            "currency": "NGN",
            "minimum_order_amount": Decimal("0.00"),
            "starts_at": self.now - timedelta(days=1),
            "expires_at": self.now + timedelta(days=1),
            "is_active": True,
        }
        values.update(overrides)
        return Coupon.objects.create(**values)

    def test_coupon_code_is_normalized_and_valid_coupon_is_returned(self):
        coupon = self.create_coupon(code="save10")

        result = CheckoutService._lock_and_validate_coupon(
            coupon="  save10 ",
            customer=self.customer,
            subtotal=Decimal("100.00"),
        )

        self.assertEqual(result.pk, coupon.pk)

    def test_coupon_model_instance_is_accepted(self):
        coupon = self.create_coupon()

        result = CheckoutService._lock_and_validate_coupon(
            coupon=coupon,
            customer=self.customer,
            subtotal=Decimal("100.00"),
        )

        self.assertEqual(result.pk, coupon.pk)

    def test_missing_coupon_code_is_rejected(self):
        self.create_coupon()

        with self.assertRaisesMessage(
            ValueError,
            "The coupon code is invalid.",
        ):
            CheckoutService._lock_and_validate_coupon(
                coupon="DOESNOTEXIST",
                customer=self.customer,
                subtotal=Decimal("100.00"),
            )

    def test_inactive_coupon_is_rejected(self):
        self.create_coupon(is_active=False)

        with self.assertRaisesMessage(
            ValueError,
            "This coupon is no longer active.",
        ):
            CheckoutService._lock_and_validate_coupon(
                coupon="SAVE10",
                customer=self.customer,
                subtotal=Decimal("100.00"),
            )

    def test_coupon_that_has_not_started_is_rejected(self):
        self.create_coupon(
            starts_at=self.now + timedelta(days=1),
            expires_at=self.now + timedelta(days=2),
        )

        with self.assertRaisesMessage(
            ValueError,
            "This coupon is not active yet.",
        ):
            CheckoutService._lock_and_validate_coupon(
                coupon="SAVE10",
                customer=self.customer,
                subtotal=Decimal("100.00"),
            )

    def test_expired_coupon_is_rejected(self):
        self.create_coupon(
            starts_at=self.now - timedelta(days=2),
            expires_at=self.now - timedelta(seconds=1),
        )

        with self.assertRaisesMessage(
            ValueError,
            "This coupon has expired.",
        ):
            CheckoutService._lock_and_validate_coupon(
                coupon="SAVE10",
                customer=self.customer,
                subtotal=Decimal("100.00"),
            )

    def test_coupon_with_insufficient_order_subtotal_is_rejected(self):
        self.create_coupon(
            minimum_order_amount=Decimal("100.00"),
        )

        with self.assertRaisesMessage(
            ValueError,
            "The order subtotal does not meet this coupon's minimum amount.",
        ):
            CheckoutService._lock_and_validate_coupon(
                coupon="SAVE10",
                customer=self.customer,
                subtotal=Decimal("99.99"),
            )

    def test_coupon_with_non_ngn_currency_is_rejected(self):
        self.create_coupon(currency="USD")

        with self.assertRaisesMessage(
            ValueError,
            "This coupon is not valid for NGN orders.",
        ):
            CheckoutService._lock_and_validate_coupon(
                coupon="SAVE10",
                customer=self.customer,
                subtotal=Decimal("100.00"),
            )

    @patch("checkout.services.checkout_service.CouponRedemption.objects.filter")
    def test_coupon_total_usage_limit_is_enforced(self, mock_filter):
        self.create_coupon(usage_limit=2)

        applied_redemptions = Mock()
        applied_redemptions.count.return_value = 2
        mock_filter.return_value = applied_redemptions

        with self.assertRaisesMessage(
            ValueError,
            "This coupon has reached its usage limit.",
        ):
            CheckoutService._lock_and_validate_coupon(
                coupon="SAVE10",
                customer=self.customer,
                subtotal=Decimal("100.00"),
            )

    @patch("checkout.services.checkout_service.CouponRedemption.objects.filter")
    def test_coupon_per_customer_usage_limit_is_enforced(self, mock_filter):
        self.create_coupon(usage_limit_per_customer=1)

        applied_redemptions = Mock()
        customer_redemptions = Mock()
        customer_redemptions.count.return_value = 1
        applied_redemptions.filter.return_value = customer_redemptions
        mock_filter.return_value = applied_redemptions

        with self.assertRaisesMessage(
            ValueError,
            "You have reached the usage limit for this coupon.",
        ):
            CheckoutService._lock_and_validate_coupon(
                coupon="SAVE10",
                customer=self.customer,
                subtotal=Decimal("100.00"),
            )



class CheckoutCouponRedemptionIntegrationTests(TestCase):
    """
    Database integration tests for coupon redemption during checkout.

    Covers:
        1. Successful checkout creates one applied redemption.
        2. Failed checkout rolls back the order, redemption,
           inventory changes, and related records.
    """

    def setUp(self):
        self.now = timezone.now()
        self.User = get_user_model()

        self.customer = self.User.objects.create_user(
            email="coupon.customer@example.com",
            password="test-password",
            first_name="Test",
            last_name="Customer",
            phone_number="+2348000000101",
            role=self.User.Roles.CUSTOMER,
        )

        self.vendor_user = self.User.objects.create_user(
            email="coupon.vendor@example.com",
            password="test-password",
            first_name="Test",
            last_name="Vendor",
            phone_number="+2348000000102",
            role=self.User.Roles.VENDOR,
        )

        self.admin_user = self.User.objects.create_user(
            email="coupon.admin@example.com",
            password="test-password",
            first_name="Test",
            last_name="Admin",
            phone_number="+2348000000103",
            role=self.User.Roles.ADMIN,
        )

        # VendorProfile is automatically created by the
        # existing vendor-profile creation signal.
        self.vendor = self.vendor_user.vendor_profile

        self.vendor.company_name = "Integration Test Vendor"
        self.vendor.verification_status = (
            self.vendor.VerificationStatus.APPROVED
        )
        self.vendor.approved_by = self.admin_user
        self.vendor.approved_at = self.now

        self.vendor.save(
            update_fields=[
                "company_name",
                "verification_status",
                "approved_by",
                "approved_at",
                "updated_at",
            ],
        )

        self.store = VendorStore.objects.create(
            vendor=self.vendor,
            name="Integration Test Store",
            slug="integration-test-store",
            address_line_1="10 Test Street",
            city="Lagos",
            state="Lagos",
            country="Nigeria",
            latitude=Decimal("6.5244000"),
            longitude=Decimal("3.3792000"),
            is_active=True,
            is_verified=True,
            accepting_orders=True,
            accepting_pickups=True,
        )

        self.category = ProductCategory.objects.create(
            name="Integration Test Category",
            slug="integration-test-category",
        )

        self.product = Product.objects.create(
            vendor=self.vendor,
            store=self.store,
            category=self.category,
            name="Integration Test Product",
            slug="integration-test-product",
            sku="INTEGRATION-TEST-001",
            price=Decimal("100.00"),
            stock_quantity=10,
            track_inventory=True,
            is_active=True,
            is_published=True,
        )

        self.cart = Cart.objects.create(
            customer=self.customer,
            is_active=True,
        )

        self.cart_item = CartItem.objects.create(
            cart=self.cart,
            product=self.product,
            quantity=2,
        )

        self.coupon = Coupon.objects.create(
            code="SAVE10",
            name="Integration Test Coupon",
            discount_type=Coupon.DiscountType.PERCENTAGE,
            discount_value=Decimal("10.00"),
            currency="NGN",
            minimum_order_amount=Decimal("0.00"),
            starts_at=self.now - timedelta(days=1),
            expires_at=self.now + timedelta(days=1),
            is_active=True,
        )

        self.shipping_address = {
            "recipient_name": "Test Customer",
            "phone_number": "+2348000000101",
            "address_line_1": "20 Customer Street",
            "address_line_2": "",
            "city": "Lagos",
            "state": "Lagos",
            "country": "Nigeria",
            "postal_code": "",
            "landmark": "",
            "latitude": Decimal("6.5244000"),
            "longitude": Decimal("3.3792000"),
        }

        self.pricing_result = {
            "subtotal": "0.00",
            "surge_fee": "0.00",
            "service_fee": "0.00",
            "insurance_fee": "0.00",
            "discount": "0.00",
            "distance": "1.00",
            "distance_price": "0.00",
            "package_fee": "0.00",
            "vehicle_multiplier": "1.00",
        }

    def perform_checkout(self):
        return CheckoutService.create_order(
            customer=self.customer,
            cart=self.cart,
            shipping_address=self.shipping_address,
            payment_method=Order.PaymentMethod.CARD,
            coupon="SAVE10",
        )

    @patch(
        "checkout.services.checkout_service.PricingService.estimate"
    )
    def test_successful_checkout_creates_coupon_redemption(
        self,
        mock_estimate,
    ):
        mock_estimate.return_value = self.pricing_result

        original_stock = self.product.stock_quantity

        result = self.perform_checkout()

        order = result["order"]

        redemptions = CouponRedemption.objects.filter(
            coupon=self.coupon,
            order=order,
            customer=self.customer,
        )

        self.assertEqual(redemptions.count(), 1)

        redemption = redemptions.get()

        self.assertEqual(redemption.status, "APPLIED")
        self.assertEqual(
            redemption.discount_amount,
            Decimal("20.00"),
        )
        self.assertEqual(redemption.currency, "NGN")

        self.assertEqual(
            order.subtotal,
            Decimal("200.00"),
        )
        self.assertEqual(
            order.discount_amount,
            Decimal("20.00"),
        )

        self.product.refresh_from_db()

        self.assertEqual(
            self.product.stock_quantity,
            original_stock - 2,
        )

        self.cart.refresh_from_db()

        self.assertFalse(self.cart.is_active)

        self.assertEqual(
            OrderItem.objects.filter(order=order).count(),
            1,
        )
        self.assertEqual(
            OrderFulfillment.objects.filter(order=order).count(),
            1,
        )
        self.assertEqual(
            OrderAddress.objects.filter(order=order).count(),
            1,
        )

        mock_estimate.assert_called_once()

    @patch(
        "checkout.services.checkout_service.PricingService.estimate"
    )
    @patch.object(
        CheckoutService,
        "_create_payment",
        side_effect=RuntimeError(
            "Forced payment creation failure."
        ),
    )
    def test_failed_checkout_rolls_back_redemption_order_and_inventory(
        self,
        mock_create_payment,
        mock_estimate,
    ):
        mock_estimate.return_value = self.pricing_result

        original_stock = self.product.stock_quantity

        with self.assertRaisesMessage(
            RuntimeError,
            "Forced payment creation failure.",
        ):
            self.perform_checkout()

        # The order must not survive the failed transaction.
        self.assertFalse(
            Order.objects.filter(
                customer=self.customer,
            ).exists()
        )

        # Coupon redemption must roll back with the order.
        self.assertFalse(
            CouponRedemption.objects.filter(
                coupon=self.coupon,
                customer=self.customer,
            ).exists()
        )

        # Order-related records must also roll back.
        self.assertFalse(
            OrderItem.objects.filter(
                product=self.product,
            ).exists()
        )

        self.assertFalse(
            OrderFulfillment.objects.filter(
                store=self.store,
            ).exists()
        )

        self.assertFalse(
            OrderAddress.objects.filter(
                user=self.customer,
            ).exists()
        )

        # Inventory decrement must be reversed.
        self.product.refresh_from_db()

        self.assertEqual(
            self.product.stock_quantity,
            original_stock,
        )

        # Cart must remain available for another attempt.
        self.cart.refresh_from_db()

        self.assertTrue(self.cart.is_active)

        mock_estimate.assert_called_once()
        mock_create_payment.assert_called_once()
