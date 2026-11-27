
from decimal import Decimal
from unittest.mock import patch
from order.models import Order
from django.test import TestCase

from accounts.models import User
from checkout.services.checkout_service import CheckoutService
from deliveries.services.pricing_service import PricingService
from notifications.models import Notification
from vendors.models import ProductVariant, StoreManager

from .base import (
    add_item_to_cart,
    create_active_cart,
    create_customer,
    create_product,
    create_vendor_with_store,
    default_shipping_address,
    ensure_dispatch_configuration,
    ensure_platform_commission,
    ensure_pricing_configuration,
)


class CheckoutLowStockNotificationTest(TestCase):
    def setUp(self):
        ensure_dispatch_configuration()
        ensure_pricing_configuration()
        ensure_platform_commission()

        self.customer = create_customer()

        (
            self.vendor_user,
            self.vendor,
            self.store,
        ) = create_vendor_with_store()

        self.manager_user = User.objects.create_user(
            email="lowstock.manager@example.com",
            password="Test1234!",
            first_name="Store",
            last_name="Manager",
            phone_number="08030000001",
            role=User.Roles.STORE_MANAGER,
            is_email_verified=True,
            is_phone_verified=True,
        )

        StoreManager.objects.create(
            vendor=self.vendor,
            store=self.store,
            user=self.manager_user,
            created_by=self.vendor_user,
            status=StoreManager.Status.ACTIVE,
        )

    def _checkout(self, *, product, quantity, variant=None):
        cart = create_active_cart(customer=self.customer)

        add_item_to_cart(
            cart=cart,
            product=product,
            quantity=quantity,
            variant=variant,
        )

        # Keep the real pricing calculation, but avoid the
        # external OpenRouteService API during this test.
        with patch.object(
            PricingService,
            "get_route",
            return_value={
                "distance": Decimal("5.00"),
                "duration": Decimal("15.00"),
            },
        ):
            return CheckoutService.create_order(
                customer=self.customer,
                cart=cart,
                shipping_address=default_shipping_address(),
                payment_method=Order.PaymentMethod.CARD,
            )

    def _low_stock_notifications(self):
        return Notification.objects.filter(
            user__in=[self.vendor_user, self.manager_user],
            notification_type=Notification.NotificationType.LOW_STOCK,
        )

    def test_product_checkout_notifies_vendor_and_manager(self):
        product = create_product(
            vendor=self.vendor,
            store=self.store,
            name="Checkout Low Stock Product",
            stock_quantity=10,
        )

        product.low_stock_threshold = 5
        product.save(update_fields=["low_stock_threshold"])

        self._checkout(product=product, quantity=6)

        product.refresh_from_db()
        self.assertEqual(product.stock_quantity, 4)

        notifications = self._low_stock_notifications()

        self.assertEqual(notifications.count(), 2)
        self.assertSetEqual(
            set(notifications.values_list("user_id", flat=True)),
            {self.vendor_user.pk, self.manager_user.pk},
        )

        for notification in notifications:
            self.assertIn(product.name, notification.message)
            self.assertEqual(
                notification.data["product_id"],
                str(product.pk),
            )
            self.assertEqual(notification.data["quantity"], 4)
            self.assertEqual(notification.data["threshold"], 5)

    def test_variant_checkout_notifies_vendor_and_manager(self):
        product = create_product(
            vendor=self.vendor,
            store=self.store,
            name="Checkout Variant Product",
            stock_quantity=100,
        )

        variant = ProductVariant.objects.create(
            product=product,
            name="Large Variant",
            price=product.price,
            stock_quantity=10,
            track_inventory=True,
            low_stock_threshold=5,
            is_active=True,
            is_available=True,
        )

        self._checkout(
            product=product,
            variant=variant,
            quantity=6,
        )

        variant.refresh_from_db()
        product.refresh_from_db()

        self.assertEqual(variant.stock_quantity, 4)
        self.assertEqual(product.stock_quantity, 100)

        notifications = self._low_stock_notifications()

        self.assertEqual(notifications.count(), 2)
        self.assertSetEqual(
            set(notifications.values_list("user_id", flat=True)),
            {self.vendor_user.pk, self.manager_user.pk},
        )

        for notification in notifications:
            self.assertIn(product.name, notification.message)
            self.assertIn(variant.name, notification.message)
            self.assertEqual(
                notification.data["product_id"],
                str(product.pk),
            )
            self.assertEqual(
                notification.data["inventory_id"],
                str(variant.pk),
            )
            self.assertEqual(notification.data["quantity"], 4)
            self.assertEqual(notification.data["threshold"], 5)
    
    def test_checkout_above_threshold_does_not_notify(self):
        product = create_product(
            vendor=self.vendor,
            store=self.store,
            name="Checkout Normal Stock Product",
            stock_quantity=20,
        )

        product.low_stock_threshold = 5
        product.save(update_fields=["low_stock_threshold"])

        self._checkout(product=product, quantity=2)

        product.refresh_from_db()

        self.assertEqual(product.stock_quantity, 18)
        self.assertEqual(self._low_stock_notifications().count(), 0)
