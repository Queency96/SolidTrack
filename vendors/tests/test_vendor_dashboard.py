
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from rest_framework.test import APIClient

from order.models import (
    Order,
    OrderFulfillment,
    OrderItem,
    OrderPayment,
)
from vendors.models import (
    Product,
    ProductCategory,
    StoreManager,
    VendorProfile,
    VendorStore,
)
from wallet.models import Wallet, WalletTransaction


class VendorDashboardOverviewTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.vendor_user = User.objects.create_user(  # type: ignore
            email="dashboard.vendor@example.com",
            password="test-password",
            first_name="Dashboard",
            last_name="Vendor",
            phone_number="08030000001",
            role=User.Roles.VENDOR,  # type: ignore
        )

        cls.vendor = VendorProfile.objects.get(
            user=cls.vendor_user,
        )
        cls.vendor.company_name = "Dashboard Test Vendor"
        cls.vendor.verification_status = (
            VendorProfile.VerificationStatus.APPROVED
        )
        cls.vendor.approved_by = cls.vendor_user
        cls.vendor.approved_at = timezone.now()
        cls.vendor.save()

        cls.vendor_user.refresh_from_db()

        cls.store = VendorStore.objects.create(
            vendor=cls.vendor,
            name="Dashboard Test Store",
            slug="dashboard-test-store",
            address_line_1="1 Dashboard Street",
            city="Ikeja",
            state="Lagos",
            phone="08030000002",
            latitude=Decimal("6.6018380"),
            longitude=Decimal("3.3514860"),
            is_active=True,
            is_verified=True,
            accepting_orders=True,
        )

        cls.second_store = VendorStore.objects.create(
            vendor=cls.vendor,
            name="Second Dashboard Store",
            slug="second-dashboard-store",
            address_line_1="2 Dashboard Street",
            city="Ikeja",
            state="Lagos",
            phone="08030000003",
            latitude=Decimal("6.6020000"),
            longitude=Decimal("3.3520000"),
            is_active=True,
            is_verified=True,
            accepting_orders=True,
        )

        cls.manager_user = User.objects.create_user(  # type: ignore
            email="dashboard.manager@example.com",
            password="test-password",
            first_name="Dashboard",
            last_name="Manager",
            phone_number="08030000004",
            role=User.Roles.STORE_MANAGER,  # type: ignore
        )

        cls.manager = StoreManager.objects.create(
            vendor=cls.vendor,
            store=cls.store,
            user=cls.manager_user,
            created_by=cls.vendor_user,
            status=StoreManager.Status.ACTIVE,
        )

        cls.category = ProductCategory.objects.create(
            name="Dashboard Test Category",
            slug="dashboard-test-category",
            description="Category for vendor dashboard tests.",
        )

        cls.product = Product.objects.create(
            vendor=cls.vendor,
            store=cls.store,
            name="Dashboard Test Product",  # type: ignore
            slug="dashboard-test-product",  # type: ignore
            sku="DASHBOARD-SKU-1",  # type: ignore
            price=Decimal("1500.00"),  # type: ignore
            stock_quantity=3,  # type: ignore
            track_inventory=True,  # type: ignore
            is_active=True,  # type: ignore
            is_published=True,  # type: ignore
            category=cls.category,
        )

        cls.other_vendor_user = User.objects.create_user(  # type: ignore
            email="other.dashboard.vendor@example.com",
            password="test-password",
            first_name="Other",
            last_name="Vendor",
            phone_number="08030000005",
            role=User.Roles.VENDOR,  # type: ignore
        )

        cls.other_vendor = VendorProfile.objects.get(
            user=cls.other_vendor_user,
        )
        cls.other_vendor.company_name = "Other Dashboard Vendor"
        cls.other_vendor.verification_status = (
            VendorProfile.VerificationStatus.APPROVED
        )
        cls.other_vendor.approved_by = cls.other_vendor_user
        cls.other_vendor.approved_at = timezone.now()
        cls.other_vendor.save()

        cls.other_vendor_user.refresh_from_db()

        cls.other_store = VendorStore.objects.create(
            vendor=cls.other_vendor,
            name="Other Vendor Store",
            slug="other-vendor-dashboard-store",
            address_line_1="3 Dashboard Street",
            city="Ikeja",
            state="Lagos",
            phone="08030000006",
            latitude=Decimal("6.6030000"),
            longitude=Decimal("3.3530000"),
            is_active=True,
            is_verified=True,
            accepting_orders=True,
        )

        cls.other_product = Product.objects.create(
            vendor=cls.other_vendor,
            store=cls.other_store,
            name="Other Vendor Product",  # type: ignore
            slug="other-vendor-dashboard-product",  # type: ignore
            sku="OTHER-DASHBOARD-SKU",  # type: ignore
            price=Decimal("2000.00"),  # type: ignore
            stock_quantity=0,  # type: ignore
            track_inventory=True,  # type: ignore
            is_active=True,  # type: ignore
            is_published=True,  # type: ignore
            category=cls.category,
        )

        cls.customer = User.objects.create_user(  # type: ignore
            email="dashboard.customer@example.com",
            password="test-password",
            first_name="Dashboard",
            last_name="Customer",
            phone_number="08030000007",
            role=User.Roles.CUSTOMER,  # type: ignore
        )

    def setUp(self):
        self.client = APIClient()

        self.vendor_user = get_user_model().objects.get(
            pk=self.vendor_user.pk,
        )

        self.client.force_authenticate(
            user=self.vendor_user,
        )

    def dashboard_url(self):
        return "/vendors/dashboard/overview/"

    # ==================================================
    # Test helpers
    # ==================================================

    def create_order(
        self,
        suffix,
        payment_status=Order.PaymentStatus.PAID,
        subtotal=Decimal("1000.00"),
        delivery_fee=Decimal("100.00"),
        paid_at=None,
    ):
        """
        Create an order with a valid pricing breakdown
        and the required payment timestamp.
        """

        requires_paid_timestamp = payment_status in (
            Order.PaymentStatus.PAID,
            Order.PaymentStatus.REFUNDED,
            Order.PaymentStatus.PARTIALLY_REFUNDED,
        )

        if requires_paid_timestamp and paid_at is None:
            paid_at = timezone.now()

        total_amount = max(
            Decimal("0.00"),
            subtotal + delivery_fee,
        )

        return Order.objects.create(
            customer=self.customer,
            order_number=f"ST-DASHBOARD-{suffix}",
            subtotal=subtotal,
            delivery_fee=delivery_fee,
            service_fee=Decimal("0.00"),
            insurance_fee=Decimal("0.00"),
            discount_amount=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            total_amount=total_amount,
            currency="NGN",
            status=Order.Status.CONFIRMED,
            payment_status=payment_status,
            paid_at=paid_at,
        )

    def create_fulfillment(
        self,
        suffix,
        status=OrderFulfillment.Status.DELIVERED,
        payment_status=Order.PaymentStatus.PAID,
        subtotal=Decimal("1000.00"),
        delivery_fee=Decimal("100.00"),
        paid_at=None,
        create_payment=True,
    ):
        order = self.create_order(
            suffix=suffix,
            payment_status=payment_status,
            subtotal=subtotal,
            delivery_fee=delivery_fee,
            paid_at=paid_at,
        )

        if create_payment:
            OrderPayment.objects.create(
                order=order,
                user=self.customer,
                payment_method=OrderPayment.PaymentMethod.CARD,
                provider=OrderPayment.PaymentProvider.PAYSTACK,
                status=OrderPayment.PaymentStatus.SUCCESSFUL,
                amount=subtotal + delivery_fee,
                currency="NGN",
                provider_reference=f"TX-DASHBOARD-{suffix}",
                paid_at=paid_at or timezone.now(),
            )

        now = timezone.now()

        fulfillment = OrderFulfillment.objects.create(
            order=order,
            store=self.store,
            store_name=self.store.name,
            store_address_line_1=self.store.address_line_1,
            store_city=self.store.city,
            store_state=self.store.state,
            store_latitude=self.store.latitude,
            store_longitude=self.store.longitude,
            status=status,
            subtotal=subtotal,
            delivery_fee=delivery_fee,
            total_amount=subtotal + delivery_fee,
            delivered_at=(
                now
                if status == OrderFulfillment.Status.DELIVERED
                else None
            ),
            cancelled_at=(
                now
                if status == OrderFulfillment.Status.CANCELLED
                else None
            ),
        )

        return order, fulfillment

    def create_order_item(
        self,
        fulfillment,
        suffix,
        quantity=1,
        fulfillment_status=OrderItem.FulfillmentStatus.FULFILLED,
        unavailable_reason="",
    ):
        return OrderItem.objects.create(
            order=fulfillment.order,
            fulfillment=fulfillment,
            product=self.product,
            store=self.store,
            product_name=self.product.name,
            product_sku=self.product.sku,
            store_name=self.store.name,
            store_address_line_1=self.store.address_line_1,
            store_city=self.store.city,
            store_state=self.store.state,
            store_latitude=self.store.latitude,
            store_longitude=self.store.longitude,
            unit_price=Decimal("100.00"),
            quantity=quantity,
            subtotal=Decimal("100.00") * quantity,
            fulfillment_status=fulfillment_status,
            unavailable_reason=unavailable_reason,
        )

    def create_refund(
        self,
        fulfillment,
        suffix,
        amount=Decimal("100.00"),
        status=WalletTransaction.Status.SUCCESS,
    ):
        wallet = Wallet.objects.get(
            user=self.customer,
        )

        return WalletTransaction.objects.create(
            wallet=wallet,
            transaction_type=WalletTransaction.TransactionType.REFUND,
            amount=amount,
            balance_before=Decimal("500.00"),
            balance_after=Decimal("500.00") + amount,
            reference=f"REF-FULFILLMENT-{fulfillment.pk}",
            description=f"Dashboard refund {suffix}",
            status=status,
        )

    # ==================================================
    # Access and response structure
    # ==================================================

    def test_approved_vendor_can_access_dashboard(self):
        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])  # type: ignore

    def test_dashboard_returns_expected_sections(self):
        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        data = response.data["data"]  # type: ignore

        self.assertIn("stores", data)
        self.assertIn("managers", data)
        self.assertIn("fulfillments", data)
        self.assertIn("sales", data)
        self.assertIn("inventory", data)
        self.assertIn("refunds", data)
        self.assertIn("generated_at", data)

    # ==================================================
    # Store and manager metrics
    # ==================================================

    def test_dashboard_counts_only_vendor_stores(self):
        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        stores = response.data["data"]["stores"]  # type: ignore

        self.assertEqual(stores["total"], 2)
        self.assertEqual(stores["active"], 2)
        self.assertEqual(stores["verified"], 2)

    def test_dashboard_counts_vendor_store_managers(self):
        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        managers = response.data["data"]["managers"]  # type: ignore

        self.assertEqual(managers["total"], 1)
        self.assertEqual(managers["active"], 1)

    # ==================================================
    # Inventory metrics
    # ==================================================

    def test_dashboard_counts_vendor_inventory(self):
        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        inventory = response.data["data"]["inventory"]  # type: ignore

        self.assertEqual(inventory["tracked_items"], 1)
        self.assertEqual(inventory["low_stock"], 1)
        self.assertEqual(inventory["out_of_stock"], 0)
        self.assertEqual(inventory["units_in_stock"], 3)

    def test_dashboard_does_not_include_other_vendor_inventory(self):
        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        inventory = response.data["data"]["inventory"]  # type: ignore

        self.assertNotEqual(inventory["out_of_stock"], 1)

    # ==================================================
    # Sales metrics
    # ==================================================

    def test_dashboard_counts_only_paid_delivered_fulfillments_as_sales(self):
        self.create_fulfillment(
            suffix="DELIVERED",
            status=OrderFulfillment.Status.DELIVERED,
        )

        self.create_fulfillment(
            suffix="CANCELLED",
            status=OrderFulfillment.Status.CANCELLED,
        )

        self.create_fulfillment(
            suffix="FAILED",
            status=OrderFulfillment.Status.FAILED,
        )

        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        sales = response.data["data"]["sales"]  # type: ignore

        self.assertEqual(sales["paid_orders"], 1)
        self.assertEqual(sales["paid_fulfillments"], 1)
        self.assertEqual(
            Decimal(str(sales["product_sales"])),
            Decimal("1000.00"),
        )
        self.assertEqual(
            Decimal(str(sales["fulfillment_value"])),
            Decimal("1100.00"),
        )

    def test_unpaid_delivered_fulfillment_is_not_counted_as_sales(self):
        self.create_fulfillment(
            suffix="UNPAID",
            status=OrderFulfillment.Status.DELIVERED,
            payment_status=Order.PaymentStatus.PENDING,
            create_payment=False,
        )

        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        sales = response.data["data"]["sales"]  # type: ignore

        self.assertEqual(sales["paid_orders"], 0)
        self.assertEqual(sales["paid_fulfillments"], 0)
        self.assertEqual(sales["product_sales"], 0)
        self.assertEqual(sales["fulfillment_value"], 0)

    def test_today_sales_use_successful_payment_date(self):
        yesterday = timezone.now() - timedelta(days=1)

        self.create_fulfillment(
            suffix="PAID-YESTERDAY",
            status=OrderFulfillment.Status.DELIVERED,
            paid_at=yesterday,
        )

        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        sales = response.data["data"]["sales"]  # type: ignore

        self.assertEqual(sales["paid_orders"], 1)
        self.assertEqual(sales["product_sales"], Decimal("1000.00"))
        self.assertEqual(sales["today_product_sales"], 0)
        self.assertEqual(sales["today_fulfillment_value"], 0)

    def test_multiple_successful_payment_attempts_do_not_duplicate_sales(self):
        order, fulfillment = self.create_fulfillment(
            suffix="MULTIPLE-PAYMENTS",
        )

        OrderPayment.objects.create(
            order=order,
            user=self.customer,
            payment_method=OrderPayment.PaymentMethod.CARD,
            provider=OrderPayment.PaymentProvider.PAYSTACK,
            status=OrderPayment.PaymentStatus.SUCCESSFUL,
            amount=Decimal("1100.00"),
            currency="NGN",
            provider_reference="TX-DASHBOARD-MULTIPLE-SECOND",
            paid_at=timezone.now(),
        )

        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        sales = response.data["data"]["sales"]  # type: ignore

        self.assertEqual(sales["paid_orders"], 1)
        self.assertEqual(sales["paid_fulfillments"], 1)
        self.assertEqual(
            Decimal(str(sales["product_sales"])),
            Decimal("1000.00"),
        )

    def test_units_sold_include_only_fulfilled_order_items(self):
        _, fulfillment = self.create_fulfillment(
            suffix="ITEM-STATUS",
        )

        self.create_order_item(
            fulfillment=fulfillment,
            suffix="FULFILLED",
            quantity=2,
            fulfillment_status=OrderItem.FulfillmentStatus.FULFILLED,
        )

        self.create_order_item(
            fulfillment=fulfillment,
            suffix="PENDING",
            quantity=5,
            fulfillment_status=OrderItem.FulfillmentStatus.PENDING,
        )

        self.create_order_item(
            fulfillment=fulfillment,
            suffix="UNAVAILABLE",
            quantity=7,
            fulfillment_status=OrderItem.FulfillmentStatus.UNAVAILABLE,
            unavailable_reason="Out of stock",
        )

        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        sales = response.data["data"]["sales"]  # type: ignore

        self.assertEqual(sales["units_sold"], 2)
        self.assertEqual(
            Decimal(str(sales["item_sales"])),
            Decimal("200.00"),
        )

    # ==================================================
    # Refund metrics
    # ==================================================

    def test_dashboard_counts_successful_refunds_separately(self):
        _, fulfillment = self.create_fulfillment(
            suffix="REFUND-SUCCESS",
            status=OrderFulfillment.Status.CANCELLED,
        )

        self.create_refund(
            fulfillment=fulfillment,
            suffix="SUCCESS",
            amount=Decimal("250.00"),
        )

        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        refunds = response.data["data"]["refunds"]  # type: ignore

        self.assertEqual(refunds["count"], 1)
        self.assertEqual(
            Decimal(str(refunds["total_amount"])),
            Decimal("250.00"),
        )
        self.assertEqual(refunds["currency"], "NGN")

        # A cancelled fulfillment's refund must not become sales.
        sales = response.data["data"]["sales"]  # type: ignore
        self.assertEqual(sales["paid_orders"], 0)
        self.assertEqual(sales["paid_fulfillments"], 0)

    def test_dashboard_excludes_pending_and_failed_refunds(self):
        _, pending_fulfillment = self.create_fulfillment(
            suffix="REFUND-PENDING",
            status=OrderFulfillment.Status.CANCELLED,
        )

        _, failed_fulfillment = self.create_fulfillment(
            suffix="REFUND-FAILED",
            status=OrderFulfillment.Status.FAILED,
        )

        self.create_refund(
            fulfillment=pending_fulfillment,
            suffix="PENDING",
            amount=Decimal("100.00"),
            status=WalletTransaction.Status.PENDING,
        )

        self.create_refund(
            fulfillment=failed_fulfillment,
            suffix="FAILED",
            amount=Decimal("200.00"),
            status=WalletTransaction.Status.FAILED,
        )

        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        refunds = response.data["data"]["refunds"]  # type: ignore

        self.assertEqual(refunds["count"], 0)
        self.assertEqual(refunds["total_amount"], 0)

    def test_dashboard_does_not_include_other_vendors_refunds(self):
        User = get_user_model()

        other_customer = User.objects.create_user(  # type: ignore
            email="other.dashboard.customer@example.com",
            password="test-password",
            first_name="Other",
            last_name="Customer",
            phone_number="08030000008",
            role=User.Roles.CUSTOMER,  # type: ignore
        )

        other_paid_at = timezone.now()

        other_order = Order.objects.create(
            customer=other_customer,
            order_number="ST-DASHBOARD-OTHER-REFUND",
            subtotal=Decimal("1000.00"),
            delivery_fee=Decimal("100.00"),
            service_fee=Decimal("0.00"),
            insurance_fee=Decimal("0.00"),
            discount_amount=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            total_amount=Decimal("1100.00"),
            currency="NGN",
            status=Order.Status.CONFIRMED,
            payment_status=Order.PaymentStatus.PAID,
            paid_at=other_paid_at,
        )

        other_fulfillment = OrderFulfillment.objects.create(
            order=other_order,
            store=self.other_store,
            store_name=self.other_store.name,
            store_address_line_1=self.other_store.address_line_1,
            store_city=self.other_store.city,
            store_state=self.other_store.state,
            store_latitude=self.other_store.latitude,
            store_longitude=self.other_store.longitude,
            status=OrderFulfillment.Status.CANCELLED,
            subtotal=Decimal("1000.00"),
            delivery_fee=Decimal("100.00"),
            total_amount=Decimal("1100.00"),
            cancelled_at=timezone.now(),
        )

        other_wallet = Wallet.objects.get(user=other_customer)

        WalletTransaction.objects.create(
            wallet=other_wallet,
            transaction_type=WalletTransaction.TransactionType.REFUND,
            amount=Decimal("300.00"),
            balance_before=Decimal("0.00"),
            balance_after=Decimal("300.00"),
            reference=f"REF-FULFILLMENT-{other_fulfillment.pk}",
            status=WalletTransaction.Status.SUCCESS,
        )

        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        refunds = response.data["data"]["refunds"]  # type: ignore

        self.assertEqual(refunds["count"], 0)
        self.assertEqual(refunds["total_amount"], 0)

    # ==================================================
    # Permissions
    # ==================================================

    def test_dashboard_requires_approved_vendor(self):
        self.vendor.verification_status = (
            VendorProfile.VerificationStatus.PENDING
        )
        self.vendor.save(
            update_fields=["verification_status"],
        )

        try:
            response = self.client.get(self.dashboard_url())
            self.assertEqual(response.status_code, 403)
        finally:
            self.vendor.verification_status = (
                VendorProfile.VerificationStatus.APPROVED
            )
            self.vendor.save(
                update_fields=["verification_status"],
            )

    def test_store_manager_cannot_access_vendor_dashboard(self):
        self.client.force_authenticate(
            user=self.manager_user,
        )

        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 403)

    def test_another_vendor_cannot_access_first_vendor_dashboard_data(self):
        other_vendor_user = get_user_model().objects.get(
            pk=self.other_vendor_user.pk,
        )

        self.client.force_authenticate(
            user=other_vendor_user,
        )

        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 200)

        stores = response.data["data"]["stores"]  # type: ignore
        inventory = response.data["data"]["inventory"]  # type: ignore

        self.assertEqual(stores["total"], 1)
        self.assertEqual(inventory["tracked_items"], 1)
        self.assertEqual(inventory["out_of_stock"], 1)

    def test_unauthenticated_user_cannot_access_dashboard(self):
        self.client.force_authenticate(user=None)  # type: ignore

        response = self.client.get(self.dashboard_url())

        self.assertEqual(response.status_code, 401)
