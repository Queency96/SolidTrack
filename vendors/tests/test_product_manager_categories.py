
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from vendors.models import (
    CategoryOption,
    ProductCategory,
    StoreManager,
    VendorProfile,
    VendorStore,
)


class StoreManagerCategoriesTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.vendor_user = User.objects.create_user(
            email="categories.vendor@example.com",
            password="test-password",
            first_name="Categories",
            last_name="Vendor",
            phone_number="08031000001",
            role=User.Roles.VENDOR,
        )

        cls.vendor = VendorProfile.objects.get(
            user=cls.vendor_user,
        )
        cls.vendor.company_name = "Categories Test Vendor"
        cls.vendor.verification_status = "APPROVED"
        cls.vendor.save()

        cls.manager_user = User.objects.create_user(
            email="categories.manager@example.com",
            password="test-password",
            first_name="Categories",
            last_name="Manager",
            phone_number="08031000002",
            role=User.Roles.STORE_MANAGER,
        )

        cls.store = VendorStore.objects.create(
            vendor=cls.vendor,
            name="Categories Test Store",
            slug="categories-test-store",
            address_line_1="1 Categories Street",
            city="Ikeja",
            state="Lagos",
            phone="08031000003",
            latitude="6.6018380",
            longitude="3.3514860",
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
            name="Categories Test Electronics",
            slug="categories-test-electronics",
            description="Electronics category for Store Manager tests.",
            sort_order=1,
            is_active=True,
        )

        cls.child_category = ProductCategory.objects.create(
            name="Categories Test Smartphones",
            slug="categories-test-smartphones",
            parent=cls.category,
            description="Smartphones subcategory.",
            sort_order=2,
            is_active=True,
        )

        cls.other_category = ProductCategory.objects.create(
            name="Categories Test Clothing",
            slug="categories-test-clothing",
            sort_order=3,
            is_active=True,
        )

        cls.inactive_category = ProductCategory.objects.create(
            name="Categories Test Inactive",
            slug="categories-test-inactive",
            sort_order=4,
            is_active=False,
        )

        cls.category_option = CategoryOption.objects.create(
            category=cls.category,
            name="Electronics Test Colour",
            slug="electronics-test-colour",
            sort_order=1,
            is_active=True,
        )

        cls.second_category_option = CategoryOption.objects.create(
            category=cls.category,
            name="Electronics Test Storage",
            slug="electronics-test-storage",
            sort_order=2,
            is_active=True,
        )

        cls.inactive_category_option = CategoryOption.objects.create(
            category=cls.category,
            name="Electronics Test Inactive Option",
            slug="electronics-test-inactive-option",
            sort_order=3,
            is_active=False,
        )

        cls.other_category_option = CategoryOption.objects.create(
            category=cls.other_category,
            name="Clothing Test Size",
            slug="clothing-test-size",
            sort_order=1,
            is_active=True,
        )

        cls.child_category_option = CategoryOption.objects.create(
            category=cls.child_category,
            name="Smartphone Test RAM",
            slug="smartphone-test-ram",
            sort_order=1,
            is_active=True,
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(
            user=self.manager_user,
        )

    # --------------------------------------------------------
    # URL HELPERS
    # --------------------------------------------------------

    def categories_url(self):
        return "/vendors/manager/categories/"

    def category_detail_url(self, category=None):
        category = category or self.category
        return (
            f"/vendors/manager/categories/"
            f"{category.slug}/"
        )

    def category_options_url(self, category=None):
        category = category or self.category
        return (
            f"/vendors/manager/categories/"
            f"{category.slug}/options/"
        )

    def response_items(self, response):
        """
        Support ordinary DRF list responses and paginated
        responses.
        """
        if isinstance(response.data, dict):
            return response.data["results"]

        return response.data

    # --------------------------------------------------------
    # CATEGORY LIST TESTS
    # --------------------------------------------------------

    def test_manager_can_list_active_categories(self):
        response = self.client.get(
            self.categories_url(),
        )

        self.assertEqual(response.status_code, 200)

        items = self.response_items(response)
        category_ids = {
            str(item["id"])
            for item in items
        }

        self.assertIn(
            str(self.category.pk),
            category_ids,
        )
        self.assertIn(
            str(self.child_category.pk),
            category_ids,
        )
        self.assertIn(
            str(self.other_category.pk),
            category_ids,
        )

        self.assertNotIn(
            str(self.inactive_category.pk),
            category_ids,
        )

    def test_category_list_includes_hierarchical_categories(self):
        response = self.client.get(
            self.categories_url(),
        )

        self.assertEqual(response.status_code, 200)

        items = self.response_items(response)

        child_data = next(
            item
            for item in items
            if str(item["id"]) == str(self.child_category.pk)
        )

        self.assertEqual(
            child_data["slug"],
            self.child_category.slug,
        )

    # --------------------------------------------------------
    # CATEGORY DETAIL TESTS
    # --------------------------------------------------------

    def test_manager_can_retrieve_category_detail(self):
        response = self.client.get(
            self.category_detail_url(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["id"],
            str(self.category.pk),
        )
        self.assertEqual(
            response.data["slug"],
            self.category.slug,
        )

    def test_manager_can_retrieve_child_category_detail(self):
        response = self.client.get(
            self.category_detail_url(
                self.child_category,
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["id"],
            str(self.child_category.pk),
        )

    def test_manager_cannot_retrieve_inactive_category(self):
        response = self.client.get(
            self.category_detail_url(
                self.inactive_category,
            ),
        )

        self.assertEqual(response.status_code, 404)

    def test_manager_cannot_retrieve_unknown_category(self):
        response = self.client.get(
            "/vendors/manager/categories/"
            "unknown-categories-test/",
        )

        self.assertEqual(response.status_code, 404)

    # --------------------------------------------------------
    # CATEGORY OPTION TESTS
    # --------------------------------------------------------

    def test_manager_can_list_options_for_category(self):
        response = self.client.get(
            self.category_options_url(),
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.data["category"]["id"],
            str(self.category.pk),
        )

        self.assertEqual(
            response.data["category"]["slug"],
            self.category.slug,
        )

        options = response.data["options"]

        option_ids = {
            str(item["id"])
            for item in options
        }

        self.assertEqual(
            option_ids,
            {
                str(self.category_option.pk),
                str(self.second_category_option.pk),
            },
        )

        self.assertEqual(
            response.data["count"],
            2,
        )

    def test_category_options_exclude_options_from_other_categories(self):
        response = self.client.get(
            self.category_options_url(),
        )

        self.assertEqual(response.status_code, 200)

        option_ids = {
            str(item["id"])
            for item in response.data["options"]
        }

        self.assertNotIn(
            str(self.other_category_option.pk),
            option_ids,
        )

        self.assertNotIn(
            str(self.child_category_option.pk),
            option_ids,
        )

    def test_category_options_exclude_inactive_options(self):
        response = self.client.get(
            self.category_options_url(),
        )

        self.assertEqual(response.status_code, 200)

        option_ids = {
            str(item["id"])
            for item in response.data["options"]
        }

        self.assertNotIn(
            str(self.inactive_category_option.pk),
            option_ids,
        )

    def test_manager_can_list_options_for_child_category(self):
        response = self.client.get(
            self.category_options_url(
                self.child_category,
            ),
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.data["category"]["id"],
            str(self.child_category.pk),
        )

        option_ids = {
            str(item["id"])
            for item in response.data["options"]
        }

        self.assertEqual(
            option_ids,
            {
                str(self.child_category_option.pk),
            },
        )

    def test_manager_cannot_list_options_for_inactive_category(self):
        response = self.client.get(
            self.category_options_url(
                self.inactive_category,
            ),
        )

        self.assertEqual(response.status_code, 404)

    def test_manager_cannot_list_options_for_unknown_category(self):
        response = self.client.get(
            "/vendors/manager/categories/"
            "unknown-categories-test/options/",
        )

        self.assertEqual(response.status_code, 404)

    # --------------------------------------------------------
    # READ-ONLY RESTRICTION TESTS
    # --------------------------------------------------------

    def test_manager_cannot_create_categories(self):
        original_count = ProductCategory.objects.count()

        response = self.client.post(
            self.categories_url(),
            {
                "name": "Manager Created Category",
                "slug": "manager-created-category",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 405)
        self.assertEqual(
            ProductCategory.objects.count(),
            original_count,
        )

    def test_manager_cannot_update_category(self):
        original_name = self.category.name
        original_slug = self.category.slug

        response = self.client.patch(
            self.category_detail_url(),
            {
                "name": "Manager Modified Category",
                "slug": "manager-modified-category",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 405)

        self.category.refresh_from_db()

        self.assertEqual(
            self.category.name,
            original_name,
        )
        self.assertEqual(
            self.category.slug,
            original_slug,
        )

    def test_manager_cannot_delete_category(self):
        response = self.client.delete(
            self.category_detail_url(),
        )

        self.assertEqual(response.status_code, 405)

        self.assertTrue(
            ProductCategory.objects.filter(
                pk=self.category.pk,
            ).exists()
        )

    def test_manager_cannot_create_category_options(self):
        original_count = CategoryOption.objects.count()

        response = self.client.post(
            self.category_options_url(),
            {
                "name": "Manager Created Option",
                "slug": "manager-created-option",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 405)
        self.assertEqual(
            CategoryOption.objects.count(),
            original_count,
        )

    # --------------------------------------------------------
    # ACCESS CONTROL TESTS
    # --------------------------------------------------------

    def test_non_manager_cannot_access_categories(self):
        User = get_user_model()

        customer = User.objects.create_user(
            email="categories.customer@example.com",
            password="test-password",
            first_name="Categories",
            last_name="Customer",
            phone_number="08031000004",
            role=User.Roles.CUSTOMER,
        )

        self.client.force_authenticate(
            user=customer,
        )

        response = self.client.get(
            self.categories_url(),
        )

        self.assertEqual(response.status_code, 403)

    def test_non_manager_cannot_access_category_detail(self):
        User = get_user_model()

        customer = User.objects.create_user(
            email="categories.detail.customer@example.com",
            password="test-password",
            first_name="Categories",
            last_name="Customer",
            phone_number="08031000005",
            role=User.Roles.CUSTOMER,
        )

        self.client.force_authenticate(
            user=customer,
        )

        response = self.client.get(
            self.category_detail_url(),
        )

        self.assertEqual(response.status_code, 403)

    def test_non_manager_cannot_access_category_options(self):
        User = get_user_model()

        customer = User.objects.create_user(
            email="categories.options.customer@example.com",
            password="test-password",
            first_name="Categories",
            last_name="Customer",
            phone_number="08031000006",
            role=User.Roles.CUSTOMER,
        )

        self.client.force_authenticate(
            user=customer,
        )

        response = self.client.get(
            self.category_options_url(),
        )

        self.assertEqual(response.status_code, 403)

    def test_unauthenticated_user_cannot_access_categories(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(
            self.categories_url(),
        )

        self.assertEqual(response.status_code, 401)

    def test_unauthenticated_user_cannot_access_category_detail(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(
            self.category_detail_url(),
        )

        self.assertEqual(response.status_code, 401)

    def test_unauthenticated_user_cannot_access_category_options(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(
            self.category_options_url(),
        )

        self.assertEqual(response.status_code, 401)

    def test_manager_without_active_assignment_cannot_access_categories(self):
        self.assignment.status = StoreManager.Status.INACTIVE
        self.assignment.save(
            update_fields=["status"],
        )

        response = self.client.get(
            self.categories_url(),
        )

        self.assertEqual(response.status_code, 403)

    def test_manager_without_active_assignment_cannot_access_category_detail(self):
        self.assignment.status = StoreManager.Status.INACTIVE
        self.assignment.save(
            update_fields=["status"],
        )

        response = self.client.get(
            self.category_detail_url(),
        )

        self.assertEqual(response.status_code, 403)

    def test_manager_without_active_assignment_cannot_access_category_options(self):
        self.assignment.status = StoreManager.Status.INACTIVE
        self.assignment.save(
            update_fields=["status"],
        )

        response = self.client.get(
            self.category_options_url(),
        )

        self.assertEqual(response.status_code, 403)
