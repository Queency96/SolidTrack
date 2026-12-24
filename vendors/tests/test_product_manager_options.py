from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from vendors.models import (
    Product,
    ProductCategory,
    ProductOption,
    ProductOptionValue,
    StoreManager,
    VendorProfile,
    VendorStore,
)


class StoreManagerProductOptionsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.vendor_user = User.objects.create_user(  # type: ignore
            email="options.vendor@example.com",
            password="test-password",
            first_name="Options",
            last_name="Vendor",
            phone_number="08030000001",
            role=User.Roles.VENDOR,  # type: ignore
        )

        cls.vendor = VendorProfile.objects.get(user=cls.vendor_user)
        cls.vendor.company_name = "Options Test Vendor"
        cls.vendor.verification_status = "APPROVED"
        cls.vendor.save()

        cls.manager_user = User.objects.create_user(  # type: ignore
            email="options.manager@example.com",
            password="test-password",
            first_name="Options",
            last_name="Manager",
            phone_number="08030000002",
            role=User.Roles.STORE_MANAGER,  # type: ignore
        )

        cls.store = VendorStore.objects.create(
            vendor=cls.vendor,
            name="Options Test Store",
            slug="options-test-store",
            address_line_1="1 Options Street",
            city="Ikeja",
            state="Lagos",
            phone="08030000003",
            latitude=Decimal("6.6018380"),
            longitude=Decimal("3.3514860"),
            is_active=True,
            is_verified=True,
            accepting_orders=True,
        )

        cls.other_store = VendorStore.objects.create(
            vendor=cls.vendor,
            name="Other Options Store",
            slug="other-options-store",
            address_line_1="2 Other Options Street",
            city="Ikeja",
            state="Lagos",
            phone="08030000004",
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
            name="Options Test Category",
            slug="options-test-category",
            description="Category for Store Manager option tests.",
        )

        cls.product = Product.objects.create(
            vendor=cls.vendor,
            store=cls.store,
            category=cls.category,
            name="Options Test Product",  # type: ignore
            slug="options-test-product",  # type: ignore
            sku="OPTIONS-SKU-1",  # type: ignore
            price=Decimal("1000.00"),  # type: ignore
            stock_quantity=10,  # type: ignore
            track_inventory=True,  # type: ignore
            is_active=True,  # type: ignore
            is_published=True,  # type: ignore
        )

        cls.other_product = Product.objects.create(
            vendor=cls.vendor,
            store=cls.store,
            category=cls.category,
            name="Another Options Product",  # type: ignore
            slug="another-options-product",  # type: ignore
            sku="OPTIONS-SKU-2",  # type: ignore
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
            name="Other Store Options Product",  # type: ignore
            slug="other-store-options-product",  # type: ignore
            sku="OPTIONS-SKU-3",  # type: ignore
            price=Decimal("2000.00"),  # type: ignore
            stock_quantity=12,  # type: ignore
            track_inventory=True,  # type: ignore
            is_active=True,  # type: ignore
            is_published=True,  # type: ignore
        )

        cls.option = ProductOption.objects.create(
            product=cls.product,
            name="Color",
            slug="color",
            sort_order=1,
            is_active=True,
        )

        cls.other_option = ProductOption.objects.create(
            product=cls.other_product,
            name="Size",
            slug="size",
            sort_order=2,
            is_active=True,
        )

        cls.other_store_option = ProductOption.objects.create(
            product=cls.other_store_product,
            name="Material",
            slug="material",
            sort_order=3,
            is_active=True,
        )

        cls.option_value = ProductOptionValue.objects.create(
            option=cls.option,
            name="Black",
            slug="black",
            sort_order=1,
            is_active=True,
        )

        cls.second_option_value = ProductOptionValue.objects.create(
            option=cls.option,
            name="White",
            slug="white",
            sort_order=2,
            is_active=True,
        )

        cls.other_option_value = ProductOptionValue.objects.create(
            option=cls.other_option,
            name="Large",
            slug="large",
            sort_order=1,
            is_active=True,
        )

        cls.other_store_option_value = ProductOptionValue.objects.create(
            option=cls.other_store_option,
            name="Cotton",
            slug="cotton",
            sort_order=1,
            is_active=True,
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.manager_user)

    # --------------------------------------------------------
    # URL HELPERS
    # --------------------------------------------------------

    def options_url(self):
        return "/vendors/manager/options/"

    def option_detail_url(self, option=None):
        option = option or self.option
        return f"/vendors/manager/options/{option.pk}/"

    def option_values_url(self):
        return "/vendors/manager/option-values/"

    def option_value_detail_url(self, option_value=None):
        option_value = option_value or self.option_value
        return f"/vendors/manager/option-values/{option_value.pk}/"

    def response_items(self, response):
        """
        Supports both ordinary DRF list responses and paginated
        responses.
        """
        if isinstance(response.data, dict):
            return response.data["results"]

        return response.data

    # --------------------------------------------------------
    # PRODUCT OPTION LIST TESTS
    # --------------------------------------------------------

    def test_manager_can_list_options_in_assigned_store(self):
        response = self.client.get(self.options_url())

        self.assertEqual(response.status_code, 200)

        items = self.response_items(response)
        option_ids = {str(item["id"]) for item in items}

        self.assertEqual(
            option_ids,
            {
                str(self.option.pk),
                str(self.other_option.pk),
            },
        )

        self.assertNotIn(
            str(self.other_store_option.pk),
            option_ids,
        )

    def test_option_list_includes_nested_values(self):
        response = self.client.get(self.options_url())

        self.assertEqual(response.status_code, 200)

        items = self.response_items(response)
        option_data = next(
            item
            for item in items
            if str(item["id"]) == str(self.option.pk)
        )

        self.assertEqual(option_data["name"], "Color")
        self.assertEqual(option_data["value_count"], 2)
        self.assertEqual(option_data["active_value_count"], 2)
        self.assertTrue(option_data["has_values"])
        self.assertTrue(option_data["has_active_values"])

        value_ids = {
            str(value["id"])
            for value in option_data["values"]
        }

        self.assertEqual(
            value_ids,
            {
                str(self.option_value.pk),
                str(self.second_option_value.pk),
            },
        )

    def test_manager_can_retrieve_option_detail(self):
        response = self.client.get(
            self.option_detail_url(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Color")  # type: ignore
        self.assertEqual(
            response.data["product"],  # type: ignore
            str(self.product.pk),
        )

    def test_manager_can_access_option_for_another_product_in_assigned_store(self):
        response = self.client.get(
            self.option_detail_url(self.other_option),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Size")  # type: ignore

    def test_manager_cannot_retrieve_option_from_another_store(self):
        response = self.client.get(
            self.option_detail_url(self.other_store_option),
        )

        self.assertEqual(response.status_code, 404)

    # --------------------------------------------------------
    # PRODUCT OPTION VALUE LIST TESTS
    # --------------------------------------------------------

    def test_manager_can_list_option_values_in_assigned_store(self):
        response = self.client.get(self.option_values_url())

        self.assertEqual(response.status_code, 200)

        items = self.response_items(response)
        value_ids = {str(item["id"]) for item in items}

        self.assertEqual(
            value_ids,
            {
                str(self.option_value.pk),
                str(self.second_option_value.pk),
                str(self.other_option_value.pk),
            },
        )

        self.assertNotIn(
            str(self.other_store_option_value.pk),
            value_ids,
        )

    def test_option_value_list_includes_option_and_product_information(self):
        response = self.client.get(self.option_values_url())

        self.assertEqual(response.status_code, 200)

        items = self.response_items(response)
        value_data = next(
            item
            for item in items
            if str(item["id"]) == str(self.option_value.pk)
        )

        self.assertEqual(value_data["name"], "Black")
        self.assertEqual(value_data["option_name"], "Color")
        self.assertEqual(
            value_data["product_id"],
            str(self.product.pk),
        )
        self.assertEqual(
            value_data["option"],
            str(self.option.pk),
        )

    def test_manager_can_retrieve_option_value_detail(self):
        response = self.client.get(
            self.option_value_detail_url(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Black")  # type: ignore
        self.assertEqual(
            response.data["option_name"],  # type: ignore
            "Color",
        )

    def test_manager_can_access_value_for_another_product_in_assigned_store(self):
        response = self.client.get(
            self.option_value_detail_url(self.other_option_value),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Large")  # type: ignore

    def test_manager_cannot_retrieve_option_value_from_another_store(self):
        response = self.client.get(
            self.option_value_detail_url(
                self.other_store_option_value,
            ),
        )

        self.assertEqual(response.status_code, 404)

    # --------------------------------------------------------
    # READ-ONLY OPTION RESTRICTION TESTS
    # --------------------------------------------------------

    def test_manager_cannot_create_product_options(self):
        original_count = ProductOption.objects.count()

        response = self.client.post(
            self.options_url(),
            {
                "product": str(self.product.pk),
                "name": "Manager Created Option",
                "slug": "manager-created-option",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 405)
        self.assertEqual(ProductOption.objects.count(), original_count)

    def test_manager_cannot_update_product_option(self):
        original_name = self.option.name
        original_slug = self.option.slug

        response = self.client.patch(
            self.option_detail_url(),
            {
                "name": "Manager Modified Option",
                "slug": "manager-modified-option",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 405)

        self.option.refresh_from_db()
        self.assertEqual(self.option.name, original_name)
        self.assertEqual(self.option.slug, original_slug)

    def test_manager_cannot_delete_product_options(self):
        response = self.client.delete(
            self.option_detail_url(),
        )

        self.assertEqual(response.status_code, 405)
        self.assertTrue(
            ProductOption.objects.filter(pk=self.option.pk).exists()
        )

    def test_manager_cannot_create_option_values(self):
        original_count = ProductOptionValue.objects.count()

        response = self.client.post(
            self.option_values_url(),
            {
                "option": str(self.option.pk),
                "name": "Manager Created Value",
                "slug": "manager-created-value",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 405)
        self.assertEqual(
            ProductOptionValue.objects.count(),
            original_count,
        )

    def test_manager_cannot_update_option_values(self):
        original_name = self.option_value.name
        original_slug = self.option_value.slug

        response = self.client.patch(
            self.option_value_detail_url(),
            {
                "name": "Manager Modified Value",
                "slug": "manager-modified-value",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 405)

        self.option_value.refresh_from_db()
        self.assertEqual(self.option_value.name, original_name)
        self.assertEqual(self.option_value.slug, original_slug)

    def test_manager_cannot_delete_option_values(self):
        response = self.client.delete(
            self.option_value_detail_url(),
        )

        self.assertEqual(response.status_code, 405)
        self.assertTrue(
            ProductOptionValue.objects.filter(
                pk=self.option_value.pk,
            ).exists()
        )

    # --------------------------------------------------------
    # ACCESS CONTROL TESTS
    # --------------------------------------------------------

    def test_non_manager_cannot_access_product_options(self):
        User = get_user_model()

        customer = User.objects.create_user(  # type: ignore
            email="options.customer@example.com",
            password="test-password",
            first_name="Options",
            last_name="Customer",
            phone_number="08030000005",
            role=User.Roles.CUSTOMER,  # type: ignore
        )

        self.client.force_authenticate(user=customer)  # type: ignore

        response = self.client.get(self.options_url())

        self.assertEqual(response.status_code, 403)

    def test_non_manager_cannot_access_option_values(self):
        User = get_user_model()

        customer = User.objects.create_user(  # type: ignore
            email="options.customer.values@example.com",
            password="test-password",
            first_name="Options",
            last_name="Customer",
            phone_number="08030000006",
            role=User.Roles.CUSTOMER,  # type: ignore
        )

        self.client.force_authenticate(user=customer)  # type: ignore

        response = self.client.get(self.option_values_url())

        self.assertEqual(response.status_code, 403)

    def test_unauthenticated_user_cannot_access_product_options(self):
        self.client.force_authenticate(user=None)  # type: ignore

        response = self.client.get(self.options_url())

        self.assertEqual(response.status_code, 401)

    def test_unauthenticated_user_cannot_access_option_values(self):
        self.client.force_authenticate(user=None)  # type: ignore

        response = self.client.get(self.option_values_url())

        self.assertEqual(response.status_code, 401)

    def test_manager_without_active_assignment_cannot_access_options(self):
        self.assignment.status = StoreManager.Status.INACTIVE
        self.assignment.save(update_fields=["status"])

        response = self.client.get(self.options_url())

        self.assertEqual(response.status_code, 403)

    def test_manager_without_active_assignment_cannot_access_option_values(self):
        self.assignment.status = StoreManager.Status.INACTIVE
        self.assignment.save(update_fields=["status"])

        response = self.client.get(self.option_values_url())

        self.assertEqual(response.status_code, 403)
