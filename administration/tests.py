import uuid
from django.utils import timezone
from decimal import Decimal
from accounts.models import User
from rest_framework import status
from rest_framework.test import APITestCase
from administration.models import ActivityLog
from django.test import TestCase
from rest_framework.test import APIClient
from vendors.models import VendorProfile
from riders.models import RiderProfile
from order.models import Order, OrderFulfillment, OrderPayment
from vendors.models import VendorStore
from deliveries.models import Delivery
from datetime import timedelta
from promotions.models import Coupon, CouponRedemption
from django.contrib.auth.models import Permission




class AdministrationDashboardTests(APITestCase):

    def setUp(self):
        self.admin = User.objects.create_user(
            email="admin@solidtrack.test",
            phone_number="08030000001",
            password="TestPassword123!",
            role="ADMIN",
        )

        self.customer = User.objects.create_user(
            email="customer@solidtrack.test",
            phone_number="08030000002",
            password="TestPassword123!",
            role="CUSTOMER",
        )

        self.url = "/administration/dashboard/"

    def test_unauthenticated_user_cannot_access_dashboard(self):
        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_customer_cannot_access_dashboard(self):
        self.client.force_authenticate(user=self.customer)

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_can_access_dashboard(self):
        self.client.force_authenticate(user=self.admin)

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(response.data["success"])
        self.assertIn("overview", response.data["data"])
        self.assertIn("users", response.data["data"])
        self.assertIn("vendors", response.data["data"])
        self.assertIn("riders", response.data["data"])
        self.assertIn("orders", response.data["data"])
        self.assertIn("deliveries", response.data["data"])
        self.assertIn("payments", response.data["data"])







class AdministrationUserManagementTests(APITestCase):

    def setUp(self):
        self.admin = User.objects.create_user(
            email="admin-users@solidtrack.test",
            phone_number="08030000011",
            password="TestPassword123!",
            role="ADMIN",
        )

        self.customer = User.objects.create_user(
            email="customer-users@solidtrack.test",
            phone_number="08030000012",
            password="TestPassword123!",
            role="CUSTOMER",
            first_name="John",
            last_name="Doe",
        )

        self.rider = User.objects.create_user(
            email="rider-users@solidtrack.test",
            phone_number="08030000013",
            password="TestPassword123!",
            role="RIDER",
            is_active=False,
        )

        self.list_url = "/administration/users/"

    def authenticate_admin(self):
        self.client.force_authenticate(user=self.admin)

    def test_customer_cannot_list_users(self):
        self.client.force_authenticate(user=self.customer)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_can_list_users(self):
        self.authenticate_admin()

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["data"]["count"], 3)

    def test_admin_can_search_users(self):
        self.authenticate_admin()

        response = self.client.get(
            self.list_url,
            {"search": "John"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["count"], 1)
        self.assertEqual(
            response.data["data"]["results"][0]["email"],
            "customer-users@solidtrack.test",
        )

    def test_admin_can_filter_users_by_role(self):
        self.authenticate_admin()

        response = self.client.get(
            self.list_url,
            {"role": "RIDER"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["count"], 1)
        self.assertEqual(
            response.data["data"]["results"][0]["role"],
            "RIDER",
        )

    def test_admin_can_filter_inactive_users(self):
        self.authenticate_admin()

        response = self.client.get(
            self.list_url,
            {"is_active": "false"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["count"], 1)
        self.assertFalse(
            response.data["data"]["results"][0]["is_active"],
        )

    def test_admin_can_retrieve_user_details(self):
        self.authenticate_admin()

        response = self.client.get(
            f"{self.list_url}{self.customer.pk}/",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["data"]["email"],
            "customer-users@solidtrack.test",
        )

    def test_nonexistent_user_returns_404(self):
        import uuid

        self.authenticate_admin()

        response = self.client.get(
            f"{self.list_url}{uuid.uuid4()}/",
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


    def test_admin_can_deactivate_user(self):
        self.authenticate_admin()

        response = self.client.patch(
            f"/administration/users/{self.customer.pk}/status/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.customer.refresh_from_db()
        self.assertFalse(self.customer.is_active)

        self.assertTrue(
            ActivityLog.objects.filter(
                actor=self.admin,
                category="USER_MANAGEMENT",
                target_entity_id=str(self.customer.pk),
                action="User account deactivated",
            ).exists()
        )

    def test_admin_can_activate_user(self):
        self.authenticate_admin()

        response = self.client.patch(
            f"/administration/users/{self.rider.pk}/status/",
            {"is_active": True},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.rider.refresh_from_db()
        self.assertTrue(self.rider.is_active)

    def test_admin_cannot_deactivate_own_account(self):
        self.authenticate_admin()

        response = self.client.patch(
            f"/administration/users/{self.admin.pk}/status/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_admin_can_change_user_role(self):
        self.authenticate_admin()

        response = self.client.patch(
            f"/administration/users/{self.customer.pk}/role/",
            {"role": "RIDER"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.customer.refresh_from_db()
        self.assertEqual(self.customer.role, "RIDER")

        self.assertTrue(
            ActivityLog.objects.filter(
                actor=self.admin,
                category="USER_MANAGEMENT",
                target_entity_id=str(self.customer.pk),
                action="User role changed",
            ).exists()
        )

    def test_admin_cannot_change_own_role(self):
        self.authenticate_admin()

        response = self.client.patch(
            f"/administration/users/{self.admin.pk}/role/",
            {"role": "CUSTOMER"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, "ADMIN")

    def test_admin_cannot_assign_admin_role_through_user_endpoint(self):
        self.authenticate_admin()

        response = self.client.patch(
            f"/administration/users/{self.customer.pk}/role/",
            {"role": "ADMIN"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.customer.refresh_from_db()
        self.assertEqual(self.customer.role, "CUSTOMER")




class AdministrationVendorManagementTests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.admin = User.objects.create_user(
            email="vendor-admin@solidtrack.test",
            phone_number="08011110001",
            password="TestPassword123!",
            role="ADMIN",
        )

        self.vendor_user = User.objects.create_user(
            email="vendor-one@solidtrack.test",
            phone_number="08011110002",
            password="TestPassword123!",
            role="VENDOR",
        )

        self.vendor = VendorProfile.objects.get(
            user=self.vendor_user,
        )

        self.vendor.company_name = "SolidTrack Vendor One"
        self.vendor.verification_status = (
            VendorProfile.VerificationStatus.PENDING
        )
        self.vendor.save(
            update_fields=[
                "company_name",
                "verification_status",
                "updated_at",
            ]
        )

        self.authenticate_admin()

    def authenticate_admin(self):
        self.client.force_authenticate(user=self.admin)

    def test_admin_can_list_vendors(self):
        response = self.client.get("/administration/vendors/")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["data"]["count"], 1)

    def test_admin_can_search_vendors(self):
        response = self.client.get(
            "/administration/vendors/?search=SolidTrack Vendor One"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["count"], 1)

    def test_admin_can_filter_pending_vendors(self):
        response = self.client.get(
            "/administration/vendors/?verification_status=PENDING"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["count"], 1)

    def test_admin_can_retrieve_vendor_details(self):
        response = self.client.get(
            f"/administration/vendors/{self.vendor.pk}/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["data"]["company_name"],
            "SolidTrack Vendor One",
        )

    def test_admin_can_approve_vendor(self):
        response = self.client.patch(
            f"/administration/vendors/{self.vendor.pk}/verification/",
            {"verification_status": "APPROVED"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.vendor.refresh_from_db()

        self.assertEqual(
            self.vendor.verification_status,
            VendorProfile.VerificationStatus.APPROVED,
        )
        self.assertEqual(self.vendor.approved_by, self.admin)
        self.assertIsNotNone(self.vendor.approved_at)
        self.assertEqual(self.vendor.rejection_reason, "")

        self.assertTrue(
            ActivityLog.objects.filter(
                actor=self.admin,
                category="VENDOR_MANAGEMENT",
                target_entity_id=str(self.vendor.pk),
                action="Vendor approved",
            ).exists()
        )

    def test_admin_can_reject_vendor(self):
        response = self.client.patch(
            f"/administration/vendors/{self.vendor.pk}/verification/",
            {
                "verification_status": "REJECTED",
                "rejection_reason": "Business documents are incomplete.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.vendor.refresh_from_db()

        self.assertEqual(
            self.vendor.verification_status,
            VendorProfile.VerificationStatus.REJECTED,
        )
        self.assertEqual(
            self.vendor.rejection_reason,
            "Business documents are incomplete.",
        )
        self.assertIsNone(self.vendor.approved_by)
        self.assertIsNone(self.vendor.approved_at)

        self.assertTrue(
            ActivityLog.objects.filter(
                actor=self.admin,
                category="VENDOR_MANAGEMENT",
                target_entity_id=str(self.vendor.pk),
                action="Vendor rejected",
            ).exists()
        )

    def test_vendor_rejection_requires_reason(self):
        response = self.client.patch(
            f"/administration/vendors/{self.vendor.pk}/verification/",
            {"verification_status": "REJECTED"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.vendor.refresh_from_db()

        self.assertEqual(
            self.vendor.verification_status,
            VendorProfile.VerificationStatus.PENDING,
        )

    def test_non_admin_cannot_list_vendors(self):
        self.client.force_authenticate(user=self.vendor_user)

        response = self.client.get("/administration/vendors/")

        self.assertEqual(response.status_code, 403)

    def test_non_admin_cannot_approve_vendor(self):
        self.client.force_authenticate(user=self.vendor_user)

        response = self.client.patch(
            f"/administration/vendors/{self.vendor.pk}/verification/",
            {"verification_status": "APPROVED"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        self.vendor.refresh_from_db()

        self.assertEqual(
            self.vendor.verification_status,
            VendorProfile.VerificationStatus.PENDING,
        )



class AdministrationRiderManagementTests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.admin = User.objects.create_user(
            email="rider-admin@solidtrack.test",
            phone_number="08022220001",
            password="TestPassword123!",
            role="ADMIN",
        )

        self.customer = User.objects.create_user(
            email="rider-customer@solidtrack.test",
            phone_number="08022220002",
            password="TestPassword123!",
            role="CUSTOMER",
        )

        self.rider_user = User.objects.create_user(
            email="rider-one@solidtrack.test",
            phone_number="08022220003",
            password="TestPassword123!",
            role="RIDER",
            first_name="John",
            last_name="Rider",
        )

        self.second_rider_user = User.objects.create_user(
            email="rider-two@solidtrack.test",
            phone_number="08022220004",
            password="TestPassword123!",
            role="RIDER",
            first_name="Jane",
            last_name="Rider",
        )

        
        self.rider, _ = RiderProfile.objects.get_or_create(
            user=self.rider_user,
            defaults={
                "vehicle_type": RiderProfile.VehicleType.BIKE,
                "vehicle_plate_number": "LAG-123-AB",
                "driver_license": "riders/licenses/rider-one.jpg",
                "nin": "12345678901",
            },
        )

        self.rider.vehicle_type = RiderProfile.VehicleType.BIKE
        self.rider.vehicle_plate_number = "LAG-123-AB"
        self.rider.driver_license = "riders/licenses/rider-one.jpg"
        self.rider.nin = "12345678901"
        self.rider.verification_status = RiderProfile.VerificationStatus.PENDING
        self.rider.save()

        self.second_rider, _ = RiderProfile.objects.get_or_create(
            user=self.second_rider_user,
            defaults={
                "vehicle_type": RiderProfile.VehicleType.CAR,
                "vehicle_plate_number": "LAG-456-CD",
                "driver_license": "riders/licenses/rider-two.jpg",
                "nin": "12345678902",
            },
        )

        self.second_rider.vehicle_type = RiderProfile.VehicleType.CAR
        self.second_rider.vehicle_plate_number = "LAG-456-CD"
        self.second_rider.driver_license = "riders/licenses/rider-two.jpg"
        self.second_rider.nin = "12345678902"
        self.second_rider.verification_status = RiderProfile.VerificationStatus.APPROVED
        self.second_rider.save()

        self.authenticate_admin()

    def authenticate_admin(self):
        self.client.force_authenticate(user=self.admin)

    def test_admin_can_list_riders(self):
        response = self.client.get("/administration/riders/")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["data"]["count"], 2)

    def test_admin_can_search_riders(self):
        response = self.client.get(
            "/administration/riders/?search=rider-one"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["count"], 1)

        self.assertEqual(
            response.data["data"]["results"][0]["user_email"],
            "rider-one@solidtrack.test",
        )

    def test_admin_can_filter_pending_riders(self):
        response = self.client.get(
            "/administration/riders/?verification_status=PENDING"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["count"], 1)

        self.assertEqual(
            response.data["data"]["results"][0]["verification_status"],
            "PENDING",
        )

    def test_admin_can_filter_riders_by_vehicle_type(self):
        response = self.client.get(
            "/administration/riders/?vehicle_type=CAR"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["count"], 1)

        self.assertEqual(
            response.data["data"]["results"][0]["vehicle_type"],
            "CAR",
        )

    def test_admin_can_retrieve_rider_details(self):
        response = self.client.get(
            f"/administration/riders/{self.rider.pk}/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["data"]["user_email"],
            "rider-one@solidtrack.test",
        )
        self.assertEqual(
            response.data["data"]["vehicle_plate_number"],
            "LAG-123-AB",
        )

    def test_nonexistent_rider_returns_404(self):
        import uuid

        response = self.client.get(
            f"/administration/riders/{uuid.uuid4()}/"
        )

        self.assertEqual(response.status_code, 404)

    def test_admin_can_approve_rider_registration(self):
        response = self.client.patch(
            f"/administration/riders/{self.rider.pk}/verification/",
            {"verification_status": "APPROVED"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.rider.refresh_from_db()

        self.assertEqual(
            self.rider.verification_status,
            RiderProfile.VerificationStatus.APPROVED,
        )
        self.assertEqual(self.rider.approved_by, self.admin)
        self.assertIsNotNone(self.rider.approved_at)
        self.assertEqual(self.rider.rejection_reason, "")

        self.assertTrue(
            ActivityLog.objects.filter(
                actor=self.admin,
                category="RIDER_MANAGEMENT",
                target_entity_id=str(self.rider.pk),
                action="Approved rider registration",
            ).exists()
        )

    def test_admin_can_reject_rider_registration(self):
        response = self.client.patch(
            f"/administration/riders/{self.rider.pk}/verification/",
            {
                "verification_status": "REJECTED",
                "rejection_reason": "Invalid driver license.",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.rider.refresh_from_db()

        self.assertEqual(
            self.rider.verification_status,
            RiderProfile.VerificationStatus.REJECTED,
        )
        self.assertEqual(
            self.rider.rejection_reason,
            "Invalid driver license.",
        )
        self.assertIsNone(self.rider.approved_by)
        self.assertIsNone(self.rider.approved_at)

        self.assertTrue(
            ActivityLog.objects.filter(
                actor=self.admin,
                category="RIDER_MANAGEMENT",
                target_entity_id=str(self.rider.pk),
                action="Rejected rider registration",
            ).exists()
        )

    def test_rider_rejection_requires_reason(self):
        response = self.client.patch(
            f"/administration/riders/{self.rider.pk}/verification/",
            {"verification_status": "REJECTED"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.rider.refresh_from_db()

        self.assertEqual(
            self.rider.verification_status,
            RiderProfile.VerificationStatus.PENDING,
        )

    def test_non_admin_cannot_list_riders(self):
        self.client.force_authenticate(user=self.customer)

        response = self.client.get("/administration/riders/")

        self.assertEqual(response.status_code, 403)

    def test_non_admin_cannot_approve_rider(self):
        self.client.force_authenticate(user=self.customer)

        response = self.client.patch(
            f"/administration/riders/{self.rider.pk}/verification/",
            {"verification_status": "APPROVED"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        self.rider.refresh_from_db()

        self.assertEqual(
            self.rider.verification_status,
            RiderProfile.VerificationStatus.PENDING,
        )


class AdministrationDeliveryManagementTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.admin = User.objects.create_user(
            email="delivery-admin@example.com",
            phone_number="08011111111",
            password="TestPassword123!",
            role="ADMIN",
        )

        self.customer = User.objects.create_user(
            email="delivery-customer@example.com",
            phone_number="08022222222",
            password="TestPassword123!",
            role="CUSTOMER",
        )

        self.vendor_user = User.objects.create_user(
            email="delivery-vendor@example.com",
            phone_number="08033333333",
            password="TestPassword123!",
            role="VENDOR",
        )

        self.vendor = VendorProfile.objects.get(
            user=self.vendor_user,
        )

        self.store = VendorStore.objects.create(
            vendor=self.vendor,
            name="Delivery Test Store",
            slug="delivery-test-store",
            address_line_1="10 Marina Road",
            city="Lagos",
            state="Lagos",
            latitude=Decimal("6.4541000"),
            longitude=Decimal("3.3947000"),
        )

        self.order = Order.objects.create(
            customer=self.customer,
            order_number="ST-DELIVERY-TEST-001",
        )

        self.fulfillment = OrderFulfillment.objects.create(
            order=self.order,
            store=self.store,
            store_name=self.store.name,
            store_address_line_1=self.store.address_line_1,
            store_city=self.store.city,
            store_state=self.store.state,
            store_latitude=self.store.latitude,
            store_longitude=self.store.longitude,
        )

        self.delivery = Delivery.objects.create(
            fulfillment=self.fulfillment,
            customer=self.customer,
            vendor=self.vendor,
            pickup_store=self.store,
            pickup_store_name=self.store.name,
            delivery_type="INSTANT",
            package_size="SMALL",
            payment_status="PENDING",
        )

    def authenticate_as(self, user):
        self.client.force_authenticate(user=user)

    def test_admin_can_list_deliveries(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/deliveries/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(response.data["success"])
        self.assertEqual(
            response.data["data"]["count"],
            1,
        )

        self.assertEqual(
            str(response.data["data"]["results"][0]["id"]),
            str(self.delivery.id),
        )

    def test_unauthenticated_user_cannot_list_deliveries(self):
        response = self.client.get(
            "/administration/deliveries/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_non_admin_cannot_list_deliveries(self):
        self.authenticate_as(self.customer)

        response = self.client.get(
            "/administration/deliveries/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_can_retrieve_delivery_detail(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            f"/administration/deliveries/{self.delivery.id}/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(response.data["success"])
        self.assertEqual(
            str(response.data["data"]["id"]),
            str(self.delivery.id),
        )

    def test_missing_delivery_returns_404(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            f"/administration/deliveries/{uuid.uuid4()}/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_delivery_list_can_filter_by_status(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/deliveries/",
            {"status": "PENDING"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["data"]["count"],
            1,
        )

    def test_delivery_list_can_filter_by_payment_status(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/deliveries/",
            {"payment_status": "PENDING"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["data"]["count"],
            1,
        )

    def test_delivery_list_can_search_by_tracking_number(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/deliveries/",
            {"search": self.delivery.tracking_number},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["data"]["count"],
            1,
        )

    def test_delivery_list_can_search_by_customer_email(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/deliveries/",
            {"search": self.customer.email},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["data"]["count"],
            1,
        )

    def test_delivery_list_can_filter_by_customer(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/deliveries/",
            {"customer_id": str(self.customer.id)},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["data"]["count"],
            1,
        )

    def test_delivery_list_can_filter_by_vendor(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/deliveries/",
            {"vendor_id": str(self.vendor.id)},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["data"]["count"],
            1,
        )




class AdministrationPaymentManagementTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.admin = User.objects.create_user(
            email="payment-admin@example.com",
            phone_number="08044444441",
            password="TestPassword123!",
            role="ADMIN",
        )

        self.customer = User.objects.create_user(
            email="payment-customer@example.com",
            phone_number="08044444442",
            password="TestPassword123!",
            role="CUSTOMER",
        )

        self.order = Order.objects.create(
            customer=self.customer,
            order_number="ST-PAYMENT-TEST-001",
        )

        self.pending_payment = OrderPayment.objects.create(
            order=self.order,
            user=self.customer,
            payment_method=OrderPayment.PaymentMethod.CARD,
            provider=OrderPayment.PaymentProvider.PAYSTACK,
            status=OrderPayment.PaymentStatus.PENDING,
            amount=Decimal("1000.00"),
            currency="NGN",
            provider_reference="PAYSTACK-PENDING-001",
        )

        self.successful_payment = OrderPayment.objects.create(
            order=self.order,
            user=self.customer,
            payment_method=OrderPayment.PaymentMethod.WALLET,
            provider=OrderPayment.PaymentProvider.WALLET,
            status=OrderPayment.PaymentStatus.SUCCESSFUL,
            amount=Decimal("2000.00"),
            currency="NGN",
            provider_reference="WALLET-SUCCESS-001",
            paid_at=timezone.now(),
        )

    def authenticate_as(self, user):
        self.client.force_authenticate(user=user)

    def test_admin_can_list_payments(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/payments/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertTrue(response.data["success"])
        self.assertEqual(
            response.data["data"]["count"],
            2,
        )

    def test_unauthenticated_user_cannot_list_payments(self):
        response = self.client.get(
            "/administration/payments/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_non_admin_cannot_list_payments(self):
        self.authenticate_as(self.customer)

        response = self.client.get(
            "/administration/payments/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_can_retrieve_payment_detail(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            f"/administration/payments/{self.pending_payment.id}/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertTrue(response.data["success"])
        self.assertEqual(
            str(response.data["data"]["id"]),
            str(self.pending_payment.id),
        )

    def test_missing_payment_returns_404(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            f"/administration/payments/{uuid.uuid4()}/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_payment_list_can_filter_by_status(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/payments/",
            {"status": "SUCCESSFUL"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            response.data["data"]["count"],
            1,
        )

    def test_payment_list_can_filter_by_provider(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/payments/",
            {"provider": "PAYSTACK"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            response.data["data"]["count"],
            1,
        )

    def test_payment_list_can_filter_by_payment_method(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/payments/",
            {"payment_method": "WALLET"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            response.data["data"]["count"],
            1,
        )

    def test_payment_list_can_filter_by_currency(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/payments/",
            {"currency": "NGN"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            response.data["data"]["count"],
            2,
        )

    def test_payment_list_can_filter_by_order(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/payments/",
            {"order_id": str(self.order.id)},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            response.data["data"]["count"],
            2,
        )

    def test_payment_list_can_filter_by_user(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/payments/",
            {"user_id": str(self.customer.id)},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            response.data["data"]["count"],
            2,
        )

    def test_payment_list_can_search_by_order_number(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/payments/",
            {"search": self.order.order_number},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            response.data["data"]["count"],
            2,
        )

    def test_payment_list_can_search_by_customer_email(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/payments/",
            {"search": self.customer.email},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            response.data["data"]["count"],
            2,
        )

    def test_payment_list_can_search_by_provider_reference(self):
        self.authenticate_as(self.admin)

        response = self.client.get(
            "/administration/payments/",
            {"search": "PAYSTACK-PENDING-001"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            response.data["data"]["count"],
            1,
        )




class AdministrationCouponManagementTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.admin = User.objects.create_user(
            email="coupon-admin@example.com",
            phone_number="08044444551",
            password="TestPassword123!",
            role="ADMIN",
        )

        self.customer = User.objects.create_user(
            email="coupon-customer@example.com",
            phone_number="08044444552",
            password="TestPassword123!",
            role="CUSTOMER",
        )

        self.order = Order.objects.create(
            customer=self.customer,
            order_number="ST-COUPON-TEST-001",
        )

        self.now = timezone.now()

        self.coupon = Coupon.objects.create(
            code="WELCOME10",
            name="Welcome Discount",
            description="10 percent welcome discount",
            discount_type=Coupon.DiscountType.PERCENTAGE,
            discount_value=10,
            currency="NGN",
            minimum_order_amount=1000,
            starts_at=self.now - timedelta(days=1),
            expires_at=self.now + timedelta(days=30),
            usage_limit=100,
            usage_limit_per_customer=1,
        )

        self.coupons_url = "/administration/coupons/"
        self.redemptions_url = "/administration/coupon-redemptions/"

        self.client.force_authenticate(user=self.admin)

    def create_redemption(self):
        return CouponRedemption.objects.create(
            coupon=self.coupon,
            order=self.order,
            customer=self.customer,
            discount_amount=100,
            currency="NGN",
        )

    def test_admin_can_list_coupons(self):
        response = self.client.get(self.coupons_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"]["data"][0]["code"],
            "WELCOME10",
        )

    def test_unauthenticated_user_cannot_list_coupons(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.coupons_url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_customer_cannot_list_coupons(self):
        self.client.force_authenticate(user=self.customer)

        response = self.client.get(self.coupons_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_create_coupon(self):
        payload = {
            "code": "  NEWUSER20 ",
            "name": "New User Discount",
            "description": "Welcome offer",
            "discount_type": "PERCENTAGE",
            "discount_value": "20.00",
            "currency": "NGN",
            "minimum_order_amount": "2000.00",
            "starts_at": (self.now - timedelta(hours=1)).isoformat(),
            "expires_at": (self.now + timedelta(days=10)).isoformat(),
            "usage_limit": 50,
            "usage_limit_per_customer": 1,
            "is_active": True,
        }

        response = self.client.post(
            self.coupons_url,
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        coupon = Coupon.objects.get(code="NEWUSER20")

        self.assertEqual(coupon.created_by, self.admin)
        self.assertEqual(coupon.updated_by, self.admin)
        self.assertTrue(
            ActivityLog.objects.filter(
                actor=self.admin,
                category="PROMOTION_MANAGEMENT",
                target_entity_id=str(coupon.pk),
            ).exists()
        )

    def test_admin_cannot_create_duplicate_coupon_code(self):
        payload = {
            "code": "WELCOME10",
            "name": "Duplicate Coupon",
            "discount_type": "PERCENTAGE",
            "discount_value": "15.00",
            "currency": "NGN",
            "starts_at": (self.now - timedelta(hours=1)).isoformat(),
            "expires_at": (self.now + timedelta(days=10)).isoformat(),
        }

        response = self.client.post(
            self.coupons_url,
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_can_filter_coupons_by_discount_type(self):
        response = self.client.get(
            self.coupons_url,
            {"discount_type": "PERCENTAGE"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)

    def test_admin_can_filter_coupons_by_active_status(self):
        self.coupon.is_active = False
        self.coupon.save(update_fields=["is_active"])

        response = self.client.get(
            self.coupons_url,
            {"is_active": "false"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)

    def test_admin_can_search_coupons(self):
        response = self.client.get(
            self.coupons_url,
            {"search": "WELCOME10"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)

    def test_admin_can_filter_currently_valid_coupons(self):
        response = self.client.get(
            self.coupons_url,
            {"validity": "currently_valid"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)

    def test_admin_can_retrieve_coupon(self):
        response = self.client.get(
            f"{self.coupons_url}{self.coupon.pk}/"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["code"], "WELCOME10")

    def test_missing_coupon_returns_404(self):
        response = self.client.get(
            f"{self.coupons_url}999999/"
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_admin_can_update_and_deactivate_coupon(self):
        response = self.client.patch(
            f"{self.coupons_url}{self.coupon.pk}/",
            {
                "is_active": False,
                "name": "Updated Welcome Discount",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.coupon.refresh_from_db()

        self.assertFalse(self.coupon.is_active)
        self.assertEqual(self.coupon.name, "Updated Welcome Discount")
        self.assertEqual(self.coupon.updated_by, self.admin)

        self.assertTrue(
            ActivityLog.objects.filter(
                actor=self.admin,
                category="PROMOTION_MANAGEMENT",
                target_entity_id=str(self.coupon.pk),
                action="Updated coupon",
            ).exists()
        )

    def test_admin_cannot_set_percentage_discount_above_100(self):
        response = self.client.patch(
            f"{self.coupons_url}{self.coupon.pk}/",
            {"discount_value": "150.00"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_cannot_set_expiry_before_start_date(self):
        response = self.client.patch(
            f"{self.coupons_url}{self.coupon.pk}/",
            {
                "expires_at": (
                    self.now - timedelta(days=2)
                ).isoformat(),
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_can_list_coupon_redemptions(self):
        self.create_redemption()

        response = self.client.get(self.redemptions_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"]["data"][0]["coupon_code"],
            "WELCOME10",
        )

    def test_admin_can_filter_redemptions_by_coupon(self):
        self.create_redemption()

        response = self.client.get(
            self.redemptions_url,
            {"coupon_id": self.coupon.pk},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)

    def test_admin_can_retrieve_coupon_redemption(self):
        redemption = self.create_redemption()

        response = self.client.get(
            f"{self.redemptions_url}{redemption.pk}/"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data["data"]["coupon_code"],
            "WELCOME10",
        )

    def test_coupon_redemptions_are_read_only(self):
        redemption = self.create_redemption()

        response = self.client.patch(
            f"{self.redemptions_url}{redemption.pk}/",
            {"status": "REVERSED"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )

        redemption.refresh_from_db()
        self.assertEqual(
            redemption.status,
            CouponRedemption.Status.APPLIED,
        )



class AdministrationGranularPermissionTests(APITestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            email="delegated-staff@solidtrack.test",
            phone_number="08055550001",
            password="TestPassword123!",
            role="CUSTOMER",
            is_staff=True,
        )

        self.customer = User.objects.create_user(
            email="permission-customer@solidtrack.test",
            phone_number="08055550002",
            password="TestPassword123!",
            role="CUSTOMER",
        )

        self.view_users_permission = Permission.objects.get(
            content_type__app_label="administration",
            codename="view_users",
        )

        self.manage_users_permission = Permission.objects.get(
            content_type__app_label="administration",
            codename="manage_users",
        )

        self.staff.user_permissions.add(
            self.view_users_permission,
        )

        self.users_url = "/administration/users/"
        self.dashboard_url = "/administration/dashboard/"

    def test_delegated_staff_can_access_users_with_view_permission(self):
        self.client.force_authenticate(user=self.staff)

        response = self.client.get(self.users_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_delegated_staff_cannot_access_dashboard_without_permission(self):
        self.client.force_authenticate(user=self.staff)

        response = self.client.get(self.dashboard_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_view_only_staff_cannot_manage_users(self):
        self.client.force_authenticate(user=self.staff)

        response = self.client.patch(
            f"{self.users_url}{self.customer.pk}/status/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_active)

    def test_staff_without_required_permission_is_rejected(self):
        self.staff.user_permissions.clear()
        self.client.force_authenticate(user=self.staff)

        response = self.client.get(self.users_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_non_staff_user_cannot_access_even_with_permission(self):
        self.customer.user_permissions.add(
            self.view_users_permission,
        )

        self.client.force_authenticate(user=self.customer)

        response = self.client.get(self.users_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_manage_users_permission_allows_user_management(self):
        self.staff.user_permissions.add(
            self.manage_users_permission,
        )

        self.client.force_authenticate(user=self.staff)

        response = self.client.patch(
            f"{self.users_url}{self.customer.pk}/status/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.customer.refresh_from_db()
        self.assertFalse(self.customer.is_active)

    def test_delegated_staff_cannot_assign_admin_role(self):
        self.staff.user_permissions.add(
            self.manage_users_permission,
        )

        self.client.force_authenticate(user=self.staff)

        response = self.client.patch(
            f"{self.users_url}{self.customer.pk}/role/",
            {"role": "ADMIN"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.customer.refresh_from_db()
        self.assertEqual(self.customer.role, "CUSTOMER")



class AdministrationGranularCouponPermissionTests(APITestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            email="coupon-viewer@solidtrack.test",
            phone_number="08055550101",
            password="TestPassword123!",
            role="CUSTOMER",
            is_staff=True,
        )

        self.customer = User.objects.create_user(
            email="coupon-permission-customer@solidtrack.test",
            phone_number="08055550102",
            password="TestPassword123!",
            role="CUSTOMER",
        )

        self.view_coupons_permission = Permission.objects.get(
            content_type__app_label="administration",
            codename="view_coupons",
        )

        self.manage_coupons_permission = Permission.objects.get(
            content_type__app_label="administration",
            codename="manage_coupons",
        )

        self.coupon = Coupon.objects.create(
            code="PERMISSION10",
            name="Permission Test Coupon",
            description="Coupon permission test",
            discount_type=Coupon.DiscountType.PERCENTAGE,
            discount_value=10,
            currency="NGN",
            minimum_order_amount=1000,
            starts_at=timezone.now() - timedelta(days=1),
            expires_at=timezone.now() + timedelta(days=30),
            usage_limit=100,
            usage_limit_per_customer=1,
        )

        self.order = Order.objects.create(
            customer=self.customer,
            order_number="ST-COUPON-PERM-001",
        )

        self.coupon_redemption = CouponRedemption.objects.create(
            coupon=self.coupon,
            order=self.order,
            customer=self.customer,
            discount_amount=100,
            currency="NGN",
        )

        self.coupons_url = "/administration/coupons/"
        self.redemptions_url = "/administration/coupon-redemptions/"

    def authenticate_as(self, user):
        self.client.force_authenticate(user=user)

    def grant_view_permission(self):
        self.staff.user_permissions.add(
            self.view_coupons_permission,
        )

    def grant_manage_permission(self):
        self.staff.user_permissions.add(
            self.manage_coupons_permission,
        )

    def test_view_only_staff_can_list_coupons(self):
        self.grant_view_permission()
        self.authenticate_as(self.staff)

        response = self.client.get(self.coupons_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_view_only_staff_can_retrieve_coupon(self):
        self.grant_view_permission()
        self.authenticate_as(self.staff)

        response = self.client.get(
            f"{self.coupons_url}{self.coupon.pk}/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_view_only_staff_can_list_coupon_redemptions(self):
        self.grant_view_permission()
        self.authenticate_as(self.staff)

        response = self.client.get(self.redemptions_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_view_only_staff_can_retrieve_coupon_redemption(self):
        self.grant_view_permission()
        self.authenticate_as(self.staff)

        response = self.client.get(
            f"{self.redemptions_url}{self.coupon_redemption.pk}/",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_view_only_staff_cannot_create_coupon(self):
        self.grant_view_permission()
        self.authenticate_as(self.staff)

        now = timezone.now()

        payload = {
            "code": "VIEWONLY20",
            "name": "View Only Coupon",
            "discount_type": "PERCENTAGE",
            "discount_value": "20.00",
            "currency": "NGN",
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "expires_at": (now + timedelta(days=10)).isoformat(),
        }

        response = self.client.post(
            self.coupons_url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.assertFalse(
            Coupon.objects.filter(code="VIEWONLY20").exists(),
        )

    def test_view_only_staff_cannot_update_coupon(self):
        self.grant_view_permission()
        self.authenticate_as(self.staff)

        response = self.client.patch(
            f"{self.coupons_url}{self.coupon.pk}/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.coupon.refresh_from_db()
        self.assertTrue(self.coupon.is_active)

    def test_manage_permission_allows_coupon_creation(self):
        self.grant_manage_permission()
        self.authenticate_as(self.staff)

        now = timezone.now()

        payload = {
            "code": "MANAGE20",
            "name": "Manage Permission Coupon",
            "discount_type": "PERCENTAGE",
            "discount_value": "20.00",
            "currency": "NGN",
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "expires_at": (now + timedelta(days=10)).isoformat(),
        }

        response = self.client.post(
            self.coupons_url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertTrue(
            Coupon.objects.filter(code="MANAGE20").exists(),
        )

    def test_manage_permission_allows_coupon_update(self):
        self.grant_manage_permission()
        self.authenticate_as(self.staff)

        response = self.client.patch(
            f"{self.coupons_url}{self.coupon.pk}/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.coupon.refresh_from_db()
        self.assertFalse(self.coupon.is_active)

    def test_non_staff_user_cannot_access_coupons_even_with_permission(self):
        self.customer.user_permissions.add(
            self.view_coupons_permission,
        )

        self.authenticate_as(self.customer)

        response = self.client.get(self.coupons_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_non_staff_user_cannot_manage_coupons_even_with_permission(self):
        self.customer.user_permissions.add(
            self.manage_coupons_permission,
        )

        self.authenticate_as(self.customer)

        response = self.client.patch(
            f"{self.coupons_url}{self.coupon.pk}/",
            {"is_active": False},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.coupon.refresh_from_db()
        self.assertTrue(self.coupon.is_active)
