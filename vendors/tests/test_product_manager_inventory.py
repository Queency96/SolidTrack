
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from notifications.models import Notification
from vendors.models import (
    Product,
    ProductCategory,
    ProductVariant,
    StoreManager,
    VendorProfile,
    VendorStore,
)


class StoreManagerInventoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.vendor_user = User.objects.create_user(  # type: ignore
            email="inventory.vendor@example.com",
            password="test-password",
            first_name="Inventory",
            last_name="Vendor",
            phone_number="08020000001",
            role=User.Roles.VENDOR,  # type: ignore
        )

        cls.vendor = VendorProfile.objects.get(user=cls.vendor_user)
        cls.vendor.company_name = "Inventory Test Vendor"
        cls.vendor.verification_status = "APPROVED"
        cls.vendor.save()

        cls.manager_user = User.objects.create_user(  # type: ignore
            email="inventory.manager@example.com",
            password="test-password",
            first_name="Inventory",
            last_name="Manager",
            phone_number="08020000002",
            role=User.Roles.STORE_MANAGER,  # type: ignore
        )

        cls.store = VendorStore.objects.create(
            vendor=cls.vendor,
            name="Inventory Test Store",
            slug="inventory-test-store",
            address_line_1="1 Test Street",
            city="Ikeja",
            state="Lagos",
            phone="08020000003",
            latitude=Decimal("6.6018380"),
            longitude=Decimal("3.3514860"),
            is_active=True,
            is_verified=True,
            accepting_orders=True,
        )

        cls.other_store = VendorStore.objects.create(
            vendor=cls.vendor,
            name="Other Inventory Store",
            slug="other-inventory-store",
            address_line_1="2 Other Street",
            city="Ikeja",
            state="Lagos",
            phone="08020000005",
            latitude=Decimal("6.6020000"),
            longitude=Decimal("3.3520000"),
            is_active=True,
            is_verified=True,
            accepting_orders=True,
        )

        cls.assignment = StoreManager.objects.create(
            vendor=cls.vendor,
            store=cls.store,
            user=cls.manager_user,
            created_by=cls.vendor_user,
            status=StoreManager.Status.ACTIVE,
        )

        cls.category = ProductCategory.objects.create(
            name="Inventory Test Category",
            slug="inventory-test-category",
            description="Category for inventory endpoint tests.",
        )

        cls.product = Product.objects.create(
            vendor=cls.vendor,
            store=cls.store,
            category=cls.category,
            name="Inventory Test Product",  # type: ignore
            slug="inventory-test-product",  # type: ignore
            sku="INVENTORY-SKU-1",  # type: ignore
            price=Decimal("1000.00"),  # type: ignore
            stock_quantity=10,  # type: ignore
            track_inventory=True,  # type: ignore
            is_active=True,  # type: ignore
            is_published=True,  # type: ignore
        )

        cls.variant = ProductVariant.objects.create(
            product=cls.product,
            name="Inventory Test Variant",  # type: ignore
            sku="INVENTORY-VARIANT-1",  # type: ignore
            price=Decimal("1200.00"),  # type: ignore
            stock_quantity=10,  # type: ignore
            track_inventory=True,  # type: ignore
            is_active=True,  # type: ignore
            is_available=True,  # type: ignore
        )

        cls.other_product = Product.objects.create(
            vendor=cls.vendor,
            store=cls.store,
            category=cls.category,
            name="Another Inventory Product",  # type: ignore
            slug="another-inventory-product",  # type: ignore
            sku="INVENTORY-SKU-2",  # type: ignore
            price=Decimal("1500.00"),  # type: ignore
            stock_quantity=8,  # type: ignore
            track_inventory=True,  # type: ignore
            is_active=True,  # type: ignore
            is_published=True,  # type: ignore
        )

        cls.other_store_product = Product.objects.create(
            vendor=cls.vendor,
            store=cls.other_store,
            category=cls.category,
            name="Other Store Inventory Product",  # type: ignore
            slug="other-store-inventory-product",  # type: ignore
            sku="INVENTORY-SKU-3",  # type: ignore
            price=Decimal("2000.00"),  # type: ignore
            stock_quantity=12,  # type: ignore
            track_inventory=True,  # type: ignore
            is_active=True,  # type: ignore
            is_published=True,  # type: ignore
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.manager_user)

        # ProductVariant starts at the default threshold in
        # setUpTestData, so remove setup notifications before
        # each individual test.
        Notification.objects.filter(
            notification_type=Notification.NotificationType.LOW_STOCK,
        ).delete()

    def product_inventory_url(self, product=None):
        product = product or self.product
        return f"/vendors/manager/products/{product.pk}/inventory/"

    def variant_inventory_url(self, variant=None, product=None):
        variant = variant or self.variant
        product = product or self.product

        return (
            f"/vendors/manager/products/{product.pk}/"
            f"variants/{variant.pk}/inventory/"
        )

    def low_stock_notifications(self):
        return Notification.objects.filter(
            notification_type=Notification.NotificationType.LOW_STOCK,
        )

    def set_product_stock(self, quantity):
        self.product.refresh_from_db()
        self.product.stock_quantity = quantity
        self.product.save(update_fields=["stock_quantity", "updated_at"])

    def set_variant_stock(self, quantity):
        self.variant.refresh_from_db()
        self.variant.stock_quantity = quantity
        self.variant.save(update_fields=["stock_quantity", "updated_at"])

    # --------------------------------------------------------
    # EXISTING INVENTORY ENDPOINT TESTS
    # --------------------------------------------------------

    def test_manager_can_retrieve_product_inventory(self):
        response = self.client.get(self.product_inventory_url())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["stock_quantity"], 10)  # type: ignore
        self.assertTrue(response.data["track_inventory"])  # type: ignore

    def test_manager_can_update_product_inventory(self):
        response = self.client.patch(
            self.product_inventory_url(),
            {
                "stock_quantity": 25,
                "track_inventory": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 25)
        self.assertTrue(self.product.track_inventory)

    def test_product_inventory_update_does_not_change_other_fields(self):
        original_price = self.product.price
        original_name = self.product.name
        original_category_id = self.product.category_id
        original_published = self.product.is_published

        response = self.client.patch(
            self.product_inventory_url(),
            {"stock_quantity": 30},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 30)
        self.assertEqual(self.product.price, original_price)
        self.assertEqual(self.product.name, original_name)
        self.assertEqual(self.product.category_id, original_category_id)
        self.assertEqual(self.product.is_published, original_published)

    def test_manager_cannot_set_negative_product_stock(self):
        response = self.client.patch(
            self.product_inventory_url(),
            {"stock_quantity": -1},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 10)

    def test_manager_can_retrieve_variant_inventory(self):
        response = self.client.get(self.variant_inventory_url())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["stock_quantity"], 10)  # type: ignore
        self.assertTrue(response.data["track_inventory"])  # type: ignore

    def test_manager_can_update_variant_inventory(self):
        response = self.client.patch(
            self.variant_inventory_url(),
            {
                "stock_quantity": 18,
                "track_inventory": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 18)
        self.assertFalse(self.variant.track_inventory)

    def test_variant_inventory_update_does_not_change_other_fields(self):
        original_price = self.variant.price
        original_name = self.variant.name
        original_product_id = self.variant.product_id

        response = self.client.patch(
            self.variant_inventory_url(),
            {"stock_quantity": 20},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 20)
        self.assertEqual(self.variant.price, original_price)
        self.assertEqual(self.variant.name, original_name)
        self.assertEqual(self.variant.product_id, original_product_id)

    def test_manager_cannot_set_negative_variant_stock(self):
        response = self.client.patch(
            self.variant_inventory_url(),
            {"stock_quantity": -1},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock_quantity, 10)

    def test_manager_can_access_another_product_in_assigned_store(self):
        response = self.client.get(
            self.product_inventory_url(self.other_product),
        )

        self.assertEqual(response.status_code, 200)

    def test_manager_cannot_access_product_in_another_store(self):
        response = self.client.get(
            self.product_inventory_url(self.other_store_product),
        )

        self.assertEqual(response.status_code, 404)

    def test_manager_cannot_access_variant_through_wrong_product(self):
        response = self.client.get(
            self.variant_inventory_url(
                variant=self.variant,
                product=self.other_product,
            ),
        )

        self.assertEqual(response.status_code, 404)

    def test_non_manager_cannot_access_inventory(self):
        User = get_user_model()

        customer = User.objects.create_user(  # type: ignore
            email="inventory.customer@example.com",
            password="test-password",
            first_name="Inventory",
            last_name="Customer",
            phone_number="08020000004",
            role=User.Roles.CUSTOMER,  # type: ignore
        )

        self.client.force_authenticate(user=customer)  # type: ignore

        response = self.client.get(self.product_inventory_url())

        self.assertEqual(response.status_code, 403)

    def test_unauthenticated_user_cannot_access_inventory(self):
        self.client.force_authenticate(user=None)  # type: ignore

        response = self.client.get(self.product_inventory_url())

        self.assertEqual(response.status_code, 401)

    # --------------------------------------------------------
    # LOW-STOCK NOTIFICATION TESTS
    # --------------------------------------------------------

    def test_product_low_stock_notifies_vendor_and_assigned_manager(self):
        self.set_product_stock(5)

        notifications = self.low_stock_notifications()

        self.assertEqual(notifications.count(), 2)

        recipient_ids = set(
            notifications.values_list("user_id", flat=True)
        )

        self.assertEqual(
            recipient_ids,
            {
                self.vendor_user.pk,
                self.manager_user.pk,
            },
        )

    def test_product_notification_identifies_store_and_remaining_stock(self):
        self.set_product_stock(4)

        notification = self.low_stock_notifications().get(
            user=self.vendor_user,
        )

        self.assertIn(self.store.name, notification.message)
        self.assertIn(self.product.name, notification.message)
        self.assertIn("4", notification.message)

        self.assertEqual(
            notification.data["store_name"],
            self.store.name,
        )
        self.assertEqual(
            notification.data["product_name"],
            self.product.name,
        )
        self.assertEqual(
            notification.data["stock_quantity"],
            4,
        )
        self.assertEqual(
            notification.data["inventory_type"],
            "product",
        )

    def test_product_does_not_send_duplicate_alert_while_low(self):
        self.set_product_stock(5)
        self.set_product_stock(4)
        self.set_product_stock(3)

        self.assertEqual(self.low_stock_notifications().count(), 2)

    def test_product_sends_new_alert_after_stock_recovers(self):
        self.set_product_stock(5)

        self.assertEqual(self.low_stock_notifications().count(), 2)

        self.set_product_stock(10)
        self.set_product_stock(5)

        self.assertEqual(self.low_stock_notifications().count(), 4)

    def test_product_custom_threshold_triggers_alert(self):
        self.product.low_stock_threshold = 8
        self.product.save(
            update_fields=["low_stock_threshold", "updated_at"],
        )

        self.set_product_stock(8)

        self.assertEqual(self.low_stock_notifications().count(), 2)

    def test_product_zero_threshold_only_alerts_at_zero(self):
        self.product.low_stock_threshold = 0
        self.product.save(
            update_fields=["low_stock_threshold", "updated_at"],
        )

        self.set_product_stock(1)

        self.assertEqual(self.low_stock_notifications().count(), 0)

        self.set_product_stock(0)

        self.assertEqual(self.low_stock_notifications().count(), 2)

    def test_product_does_not_alert_when_inventory_tracking_is_disabled(self):
        self.product.track_inventory = False
        self.product.save(
            update_fields=["track_inventory", "updated_at"],
        )

        self.set_product_stock(0)

        self.assertEqual(self.low_stock_notifications().count(), 0)

    def test_variant_low_stock_notifies_vendor_and_assigned_manager(self):
        self.set_variant_stock(4)

        notifications = self.low_stock_notifications()

        self.assertEqual(notifications.count(), 2)

        recipient_ids = set(
            notifications.values_list("user_id", flat=True)
        )

        self.assertEqual(
            recipient_ids,
            {
                self.vendor_user.pk,
                self.manager_user.pk,
            },
        )

    def test_variant_notification_identifies_parent_product_and_store(self):
        self.set_variant_stock(4)

        notification = self.low_stock_notifications().get(
            user=self.vendor_user,
        )

        self.assertIn(self.store.name, notification.message)
        self.assertIn(self.product.name, notification.message)
        self.assertIn(self.variant.name, notification.message)

        self.assertEqual(
            notification.data["store_name"],
            self.store.name,
        )
        self.assertEqual(
            notification.data["product_name"],
            self.product.name,
        )
        self.assertEqual(
            notification.data["inventory_name"],
            self.variant.name,
        )
        self.assertEqual(
            notification.data["inventory_type"],
            "variant",
        )
        self.assertEqual(
            notification.data["stock_quantity"],
            4,
        )

    def test_variant_does_not_send_duplicate_alert_while_low(self):
        self.set_variant_stock(4)
        self.set_variant_stock(3)
        self.set_variant_stock(2)

        self.assertEqual(self.low_stock_notifications().count(), 2)

    def test_variant_sends_new_alert_after_stock_recovers(self):
        self.set_variant_stock(4)

        self.assertEqual(self.low_stock_notifications().count(), 2)

        self.set_variant_stock(10)
        self.set_variant_stock(5)

        self.assertEqual(self.low_stock_notifications().count(), 4)

    def test_variant_custom_threshold_triggers_alert(self):
        self.variant.low_stock_threshold = 7
        self.variant.save(
            update_fields=["low_stock_threshold", "updated_at"],
        )

        self.set_variant_stock(7)

        self.assertEqual(self.low_stock_notifications().count(), 2)

    def test_variant_does_not_alert_when_inventory_tracking_is_disabled(self):
        self.variant.track_inventory = False
        self.variant.save(
            update_fields=["track_inventory", "updated_at"],
        )

        self.set_variant_stock(0)

        self.assertEqual(self.low_stock_notifications().count(), 0)

    # --------------------------------------------------------
    # STORE MANAGER PRODUCT ACCESS RESTRICTION TESTS
    # --------------------------------------------------------

    def manager_products_url(self):
        return "/vendors/manager/products/"

    def manager_product_detail_url(self, product=None):
        product = product or self.product
        return f"/vendors/manager/products/{product.pk}/"

    def test_manager_can_list_products_in_assigned_store(self):
        response = self.client.get(self.manager_products_url())

        self.assertEqual(response.status_code, 200)

    def test_manager_can_retrieve_product_details(self):
        response = self.client.get(self.manager_product_detail_url())

        self.assertEqual(response.status_code, 200)

    def test_manager_cannot_create_products(self):
        response = self.client.post(
            self.manager_products_url(),
            {
                "name": "Manager Created Product",
                "sku": "MANAGER-CREATED-001",
                "price": "500.00",
                "store": str(self.store.pk),
                "category": str(self.category.pk),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 405)
        self.assertFalse(
            Product.objects.filter(
                sku="MANAGER-CREATED-001",
            ).exists()
        )

    def test_manager_cannot_update_product_details(self):
        original_name = self.product.name
        original_price = self.product.price

        response = self.client.patch(
            self.manager_product_detail_url(),
            {
                "name": "Manager Modified Product",
                "price": "2500.00",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 405)

        self.product.refresh_from_db()
        self.assertEqual(self.product.name, original_name)
        self.assertEqual(self.product.price, original_price)

    def test_manager_cannot_delete_products(self):
        response = self.client.delete(
            self.manager_product_detail_url(),
        )

        self.assertEqual(response.status_code, 405)

        self.product.refresh_from_db()
        self.assertTrue(self.product.is_active)
        self.assertTrue(self.product.is_published)