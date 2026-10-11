"""
Integration test: offer expiry + redispatch.
"""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import TransactionTestCase
from django.utils import timezone

from deliveries.models import (
    Delivery,
    DeliveryOffer,
)
from deliveries.models.delivery_timeline import DeliveryTimeline
from deliveries.models.dispatch_history import DispatchHistory
from deliveries.tasks import expire_stale_offers
from order.models import (
    Order,
    OrderFulfillment,
)
from order.services import CheckoutService
from order.services.order_fulfillment_service import (
    OrderFulfillmentService,
)

from .base import (
    add_item_to_cart,
    create_active_cart,
    create_customer,
    create_product,
    create_rider,
    create_vendor_with_store,
    default_shipping_address,
    ensure_dispatch_configuration,
    ensure_pricing_configuration,
    fund_wallet,
)


def _fake_distance(*args, **kwargs):
    return {
        "distance_km": Decimal("5.0"),
        "duration_minutes": Decimal("15.0"),
    }


class OfferExpiryRedispatchTest(TransactionTestCase):

    def setUp(self):

        self.config = ensure_dispatch_configuration()
        ensure_pricing_configuration()

        self.customer = create_customer()
        fund_wallet(
            user=self.customer,
            amount=Decimal("50000.00"),
            reference="TEST-TOPUP-EXPIRY",
        )

        self.vendor_user, self.vendor, self.store = (
            create_vendor_with_store()
        )

        self.product = create_product(
            vendor=self.vendor,
            store=self.store,
            name="Expiry Product",
            price=Decimal("3000.00"),
            stock_quantity=10,
        )

        self.rider_a, _ = create_rider()
        self.rider_b, _ = create_rider()

    # ==========================================================
    # Helpers
    # ==========================================================

    def _advance_to_ready_for_dispatch(self, *, fulfillment):
        """
        Run the packing pipeline so the fulfillment reaches
        READY_FOR_DISPATCH and the dispatch on_commit chain fires.

        Wrap this call inside captureOnCommitCallbacks so that
        DispatchCoordinator._dispatch_after_commit actually runs
        before the test continues.
        """

        OrderFulfillmentService.start_processing(
            fulfillment=fulfillment,
        )
        OrderFulfillmentService.start_packing(
            fulfillment=fulfillment,
        )

        package = OrderFulfillmentService.create_package(
            fulfillment=fulfillment,
            weight=Decimal("1.000"),
        )

        OrderFulfillmentService.mark_package_packed(
            package=package,
        )
        OrderFulfillmentService.mark_package_ready(
            package=package,
        )

        return package

    # ==========================================================
    # Test
    # ==========================================================

    @patch(
        "deliveries.distance_service.DistanceService.get_distance",
        side_effect=_fake_distance,
    )
    @patch(
        "notifications.services.NotificationService.notify",
        return_value=None,
    )
    def test_offer_expiry_redispatches(
        self,
        _mock_notify,
        _mock_distance,
    ):

        # --------------------------------------------------
        # 1. Checkout
        # --------------------------------------------------

        cart = create_active_cart(customer=self.customer)

        add_item_to_cart(
            cart=cart,
            product=self.product,
            quantity=1,
        )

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

        fulfillment = OrderFulfillment.objects.get(order=order)

        # --------------------------------------------------
        # 2. Vendor packing
        #
        # Wrap in captureOnCommitCallbacks(execute=True) so the
        # DispatchCoordinator._dispatch_after_commit callback —
        # registered inside mark_package_ready — actually runs.
        # Without this, the offer is never created before the
        # assertion below.
        # --------------------------------------------------

        with self.captureOnCommitCallbacks(execute=True):
            self._advance_to_ready_for_dispatch(
                fulfillment=fulfillment,
            )

        delivery = Delivery.objects.get(fulfillment=fulfillment)

        # --------------------------------------------------
        # 3. Initial offer exists
        # --------------------------------------------------

        offer = (
            DeliveryOffer.objects
            .filter(
                delivery=delivery,
                status=DeliveryOffer.Status.PENDING,
            )
            .first()
        )

        self.assertIsNotNone(offer)

        first_rider_id = offer.rider_id

        # --------------------------------------------------
        # 4. Force expiry
        # --------------------------------------------------

        offer.expires_at = (
            timezone.now() - timedelta(minutes=5)
        )
        offer.save(
            update_fields=[
                "expires_at",
                "updated_at",
            ],
        )

        # --------------------------------------------------
        # 5. Run the expiry task
        #
        # Wrapped in captureOnCommitCallbacks(execute=True)
        # because expire_stale_offers → _redispatch_after_offer
        # also registers on_commit callbacks for the new offer.
        # --------------------------------------------------

        with self.captureOnCommitCallbacks(execute=True):
            task_result = expire_stale_offers()

        self.assertGreaterEqual(
            task_result["expired"],
            1,
        )

        # --------------------------------------------------
        # 6. Original offer is EXPIRED
        # --------------------------------------------------

        offer.refresh_from_db()

        self.assertEqual(
            offer.status,
            DeliveryOffer.Status.EXPIRED,
        )

        # --------------------------------------------------
        # 7. A new PENDING offer exists for a different rider
        # --------------------------------------------------

        new_offers = (
            DeliveryOffer.objects
            .filter(
                delivery=delivery,
                status=DeliveryOffer.Status.PENDING,
            )
        )

        self.assertGreater(
            new_offers.count(),
            0,
        )

        new_offer = new_offers.first()

        self.assertNotEqual(
            new_offer.rider_id,
            first_rider_id,
        )

        # --------------------------------------------------
        # 8. Dispatch history recorded
        # --------------------------------------------------

        history_exists = (
            DispatchHistory.objects
            .filter(
                delivery=delivery,
                event_type=(
                    DispatchHistory.EventType.OFFER_EXPIRED
                ),
            )
            .exists()
        )
        self.assertTrue(history_exists)

        # --------------------------------------------------
        # 9. Delivery timeline recorded
        # --------------------------------------------------

        timeline_exists = (
            DeliveryTimeline.objects
            .filter(
                delivery=delivery,
                event=DeliveryTimeline.EventType.OFFER_EXPIRED,
            )
            .exists()
        )
        self.assertTrue(timeline_exists)