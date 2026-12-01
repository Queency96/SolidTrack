from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User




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