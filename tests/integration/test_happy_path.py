"""
Integration test: full happy path.

Walks:

    checkout → wallet payment → vendor packing →
    dispatch → offer accepted → pickup progression →
    OTP verification → delivered → rider paid

Uses TransactionTestCase so transaction.on_commit callbacks
fire naturally.
"""

from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase

from deliveries.models import (
    Delivery,
    DeliveryAssignment,
    DeliveryOffer,
)
from deliveries.dispatch.coordinator import DispatchCoordinator
from deliveries.dispatch.assignment import AssignmentService
from order.models import (
    Order,
    OrderFulfillment,
    OrderPayment,
)
from order.services import CheckoutService
from order.services.order_fulfillment_service import (
    OrderFulfillmentService,
)
from riders.models import RiderEarning
from riders.services import RiderEarningService

from .base import (
    add_item_to_cart,
    create_active_cart,
    create_customer,
    create_product,
    create_rider,
    create_vendor_with_store,
    default_shipping_address,
    ensure_dispatch_configuration,
    ensure_platform_commission,
    ensure_pricing_configuration,
    fund_wallet,
    get_wallet_balance,
)


def _fake_distance(*args, **kwargs):
    return {
        "distance_km": 5.0,
        "duration_minutes": 15.0,
    }


class FullHappyPathTest(TestCase):

    def setUp(self):
        ensure_dispatch_configuration()
        ensure_pricing_configuration()
        ensure_platform_commission(percentage=Decimal("10.00"))

        self.customer = create_customer()
        fund_wallet(
            user=self.customer,
            amount=Decimal("50000.00"),
            reference="TEST-TOPUP-HAPPY",
        )

        self.vendor_user, self.vendor, self.store = (
            create_vendor_with_store()
        )

        self.product = create_product(
            vendor=self.vendor,
            store=self.store,
            name="Test Happy Product",
            price=Decimal("3000.00"),
            stock_quantity=50,
        )

        self.rider, self.rider_profile = create_rider()

    @patch(
        "deliveries.distance_service.DistanceService.get_distance",
        side_effect=_fake_distance,
    )
    @patch(
        "notifications.services.NotificationService.notify",
        return_value=None,
    )
    def test_full_flow(self, _mock_notify, _mock_distance):

        # --------------------------------------------------
        # 1. Checkout
        # --------------------------------------------------

        cart = create_active_cart(customer=self.customer)

        add_item_to_cart(
            cart=cart,
            product=self.product,
            quantity=2,
        )

        balance_before = get_wallet_balance(user=self.customer)

        result = CheckoutService.create_order(
            customer=self.customer,
            cart=cart,
            shipping_address=default_shipping_address(),
            payment_method=Order.PaymentMethod.WALLET,
            package_size="SMALL",
            delivery_type="INSTANT",
            vehicle_type="BIKE",
        )

        order = result["order"]
        payment = result["payment"]

        self.assertEqual(order.payment_status, Order.PaymentStatus.PAID)
        self.assertEqual(order.status, Order.Status.CONFIRMED)
        self.assertIsNotNone(order.paid_at)

        self.assertEqual(
            payment.status,
            OrderPayment.PaymentStatus.SUCCESSFUL,
        )
        self.assertIsNotNone(payment.paid_at)

        balance_after = get_wallet_balance(user=self.customer)
        self.assertEqual(
            balance_before - balance_after,
            order.total_amount,
        )

        fulfillment = OrderFulfillment.objects.get(order=order)
        self.assertEqual(fulfillment.store_id, self.store.id)
        self.assertEqual(
            fulfillment.status,
            OrderFulfillment.Status.PENDING,
        )

        # --------------------------------------------------
        # 2. Vendor packing
        # --------------------------------------------------

        with self.captureOnCommitCallbacks(execute=True):
            OrderFulfillmentService.start_processing(fulfillment=fulfillment)
            OrderFulfillmentService.start_packing(fulfillment=fulfillment)

            package = OrderFulfillmentService.create_package(
                fulfillment=fulfillment,
                weight=Decimal("1.500"),
                length=Decimal("20.00"),
                width=Decimal("15.00"),
                height=Decimal("10.00"),
                declared_value=Decimal("3000.00"),
            )

            OrderFulfillmentService.mark_package_packed(package=package)
            OrderFulfillmentService.mark_package_ready(package=package)

            fulfillment.refresh_from_db()

            self.assertEqual(
                fulfillment.status,
                OrderFulfillment.Status.READY_FOR_DISPATCH,
            )

            delivery = Delivery.objects.get(fulfillment=fulfillment)

            self.assertEqual(delivery.customer_id, self.customer.id)
            self.assertEqual(delivery.pickup_store_id, self.store.id)

        # --------------------------------------------------
        # 3. Offer was created
        # --------------------------------------------------

        offer = (
            DeliveryOffer.objects
            .filter(
                delivery=delivery,
                rider=self.rider,
                status=DeliveryOffer.Status.PENDING,
            )
            .first()
        )

        self.assertIsNotNone(offer)

        # --------------------------------------------------
        # 4. Rider accepts
        # --------------------------------------------------

        with self.captureOnCommitCallbacks(execute=True):
            accept_result = DispatchCoordinator.respond_to_offer(
                offer=offer,
                action="ACCEPT",
                rider=self.rider,
            )

        self.assertTrue(
            accept_result.success,
            f"Offer acceptance failed: {accept_result.message}",
        )

        assignment = DeliveryAssignment.objects.get(delivery=delivery)

        self.assertEqual(
            assignment.status,
            DeliveryAssignment.AssignmentStatus.ASSIGNED,
        )
        self.assertEqual(assignment.rider_id, self.rider.id)

        delivery.refresh_from_db()
        fulfillment.refresh_from_db()

        self.assertEqual(
            delivery.status,
            Delivery.DeliveryStatus.RIDER_ASSIGNED,
        )
        self.assertEqual(
            fulfillment.status,
            OrderFulfillment.Status.DISPATCHED,
        )

        # --------------------------------------------------
        # 5. Rider progression
        # --------------------------------------------------

        AssignmentService.accept(assignment)
        AssignmentService.start_pickup(assignment)
        AssignmentService.arrive_pickup(assignment)
        AssignmentService.pickup_completed(assignment)
        AssignmentService.start_delivery(assignment)
        AssignmentService.arrive_destination(assignment)

        delivery.refresh_from_db()
        fulfillment.refresh_from_db()

        self.assertEqual(
            delivery.status,
            Delivery.DeliveryStatus.IN_TRANSIT,
        )
        self.assertEqual(
            fulfillment.status,
            OrderFulfillment.Status.OUT_FOR_DELIVERY,
        )

        self.assertTrue(fulfillment.delivery_otp)

        otp = fulfillment.delivery_otp

        # --------------------------------------------------
        # 6. Verify OTP
        # --------------------------------------------------

        delivery.refresh_from_db()

        verified_fulfillment = (
            OrderFulfillmentService.verify_delivery_otp(
                rider=self.rider,
                delivery=delivery,
                otp=otp,
            )
        )

        verified_fulfillment.refresh_from_db()

        assignment.refresh_from_db()

        self.assertEqual(
            assignment.status,
            DeliveryAssignment.AssignmentStatus.COMPLETED,
        )
        self.assertFalse(assignment.is_active)
        self.assertIsNotNone(assignment.completed_at)

        delivery.refresh_from_db()

        self.assertEqual(
            delivery.status,
            Delivery.DeliveryStatus.DELIVERED,
        )
        self.assertIsNotNone(delivery.delivered_at)

        self.assertEqual(
            verified_fulfillment.status,
            OrderFulfillment.Status.DELIVERED,
        )
        self.assertEqual(verified_fulfillment.delivery_otp, "")

        order.refresh_from_db()

        self.assertEqual(order.status, Order.Status.DELIVERED)
        self.assertIsNotNone(order.delivered_at)

        self.rider_profile.refresh_from_db()
        self.assertTrue(self.rider_profile.is_available)

        # --------------------------------------------------
        # 7. Rider earning created
        # --------------------------------------------------

        earning = RiderEarning.objects.get(assignment=assignment)

        self.assertEqual(earning.status, RiderEarning.Status.PENDING)
        self.assertEqual(earning.rider_id, self.rider.id)
        self.assertGreater(earning.gross_amount, Decimal("0.00"))
        self.assertGreater(earning.net_amount, Decimal("0.00"))

        # --------------------------------------------------
        # 8. Settle
        # --------------------------------------------------

        rider_balance_before = get_wallet_balance(user=self.rider)

        RiderEarningService.settle(earning=earning)

        earning.refresh_from_db()

        self.assertEqual(earning.status, RiderEarning.Status.SETTLED)
        self.assertIsNotNone(earning.settled_at)
        self.assertIsNotNone(earning.wallet_transaction)

        rider_balance_after = get_wallet_balance(user=self.rider)

        self.assertEqual(
            rider_balance_after - rider_balance_before,
            earning.net_amount,
        )