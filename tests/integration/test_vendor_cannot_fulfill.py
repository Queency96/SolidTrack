"""
Integration test: partial fulfillment + refund.
"""

from decimal import Decimal
from unittest.mock import patch

from django.test import TransactionTestCase

from order.models import (
    Order,
    OrderFulfillment,
    OrderItem,
)
from order.services import CheckoutService
from order.services.order_fulfillment_service import (
    OrderFulfillmentService,
)
from wallet.models import WalletTransaction

from .base import (
    add_item_to_cart,
    create_active_cart,
    create_customer,
    create_product,
    create_vendor_with_store,
    default_shipping_address,
    ensure_dispatch_configuration,
    ensure_pricing_configuration,
    fund_wallet,
    get_wallet_balance,
)


def _fake_distance(*args, **kwargs):
    return {"distance_km": 5.0, "duration_minutes": 15.0}


class VendorCannotFulfillTest(TransactionTestCase):
    def setUp(self):

        ensure_dispatch_configuration()
        ensure_pricing_configuration()

        self.customer = create_customer()
        fund_wallet(
            user=self.customer,
            amount=Decimal("50000.00"),
            reference="TEST-TOPUP-PARTIAL",
        )

        self.vendor_user, self.vendor, self.store = (
            create_vendor_with_store()
        )

        self.product_a = create_product(
            vendor=self.vendor,
            store=self.store,
            name="Perishable Item",
            price=Decimal("2000.00"),
            stock_quantity=10,
            is_perishable=True,
        )

        self.product_b = create_product(
            vendor=self.vendor,
            store=self.store,
            name="Refundable Item",
            price=Decimal("3000.00"),
            stock_quantity=10,
            is_perishable=False,
        )
    @patch(
        "deliveries.distance_service.DistanceService.get_distance",
        side_effect=_fake_distance,
    )
    @patch(
        "notifications.services.NotificationService.notify",
        return_value=None,
    )
    def test_partial_refund(self, _mock_notify, _mock_distance):

        cart = create_active_cart(customer=self.customer)

        add_item_to_cart(cart=cart, product=self.product_a, quantity=1)
        add_item_to_cart(cart=cart, product=self.product_b, quantity=1)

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

        items = list(
            OrderItem.objects
            .filter(fulfillment=fulfillment)
            .order_by("product_name")
        )

        self.assertEqual(len(items), 2)

        perishable_item = next(
            i for i in items if i.product_id == self.product_a.id
        )
        refundable_item = next(
            i for i in items if i.product_id == self.product_b.id
        )

        self.assertTrue(perishable_item.is_perishable)
        self.assertFalse(refundable_item.is_perishable)

        OrderFulfillmentService.start_processing(fulfillment=fulfillment)
        OrderFulfillmentService.start_packing(fulfillment=fulfillment)

        balance_before = get_wallet_balance(user=self.customer)

        OrderFulfillmentService.vendor_cannot_fulfill(
            fulfillment=fulfillment,
            failed_items=[refundable_item],
            reason="Out of stock.",
            failed_by=None,
        )

        refundable_item.refresh_from_db()
        perishable_item.refresh_from_db()

        self.assertEqual(
            refundable_item.fulfillment_status,
            OrderItem.FulfillmentStatus.UNAVAILABLE,
        )
        self.assertEqual(
            perishable_item.fulfillment_status,
            OrderItem.FulfillmentStatus.PENDING,
        )

        refund_reference = f"REF-FULFILLMENT-{fulfillment.pk}"

        refund_tx = WalletTransaction.objects.filter(
            reference=refund_reference,
        ).first()

        self.assertIsNotNone(refund_tx)
        self.assertEqual(
            refund_tx.transaction_type,
            WalletTransaction.TransactionType.REFUND,
        )

        balance_after = get_wallet_balance(user=self.customer)

        self.assertGreater(balance_after, balance_before)
        self.assertGreaterEqual(refund_tx.amount, Decimal("3000.00"))

        fulfillment.refresh_from_db()

        self.assertNotEqual(
            fulfillment.status,
            OrderFulfillment.Status.FAILED,
        )