
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APIClient

from vendors.models import (
    Product,
    ProductCategory,
    ProductOption,
    ProductOptionValue,
    ProductVariant,
    ProductVariantOptionValue,
    VendorStore,
)


User = get_user_model()


class ProductVariantOptionValueEndpointTests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.vendor_user = self.create_vendor(
            "option.vendor@example.com",
            "Primary Vendor",
            approved=True,
        )
        self.vendor = self.vendor_user.vendor_profile

        self.other_vendor_user = self.create_vendor(
            "other.option.vendor@example.com",
            "Other Vendor",
            approved=True,
        )
        self.other_vendor = self.other_vendor_user.vendor_profile

        self.unapproved_vendor_user = self.create_vendor(
            "unapproved.option.vendor@example.com",
            "Unapproved Vendor",
            approved=False,
        )

        self.category = ProductCategory.objects.create(
            name="Electronics",
            slug="electronics",
            is_active=True,
        )

        self.store = self.create_store(
            self.vendor,
            "Primary Store",
            "primary-store",
        )

        self.other_store = self.create_store(
            self.other_vendor,
            "Other Store",
            "other-store",
        )

        self.product = self.create_product(
            self.vendor,
            self.store,
            "Test Product",
            "test-product",
            "OPTION-PRODUCT-001",
        )

        self.other_product = self.create_product(
            self.other_vendor,
            self.other_store,
            "Other Product",
            "other-product",
            "OPTION-PRODUCT-002",
        )

        self.variant = self.create_variant(
            self.product,
            "Small",
            "VAR-SMALL",
        )

        self.other_variant = self.create_variant(
            self.other_product,
            "Other Variant",
            "VAR-OTHER",
        )

        self.color_option = self.create_option(
            self.product,
            "Color",
            "color",
            sort_order=1,
        )

        self.size_option = self.create_option(
            self.product,
            "Size",
            "size",
            sort_order=2,
        )

        self.other_product_option = self.create_option(
            self.other_product,
            "Color",
            "other-color",
        )

        self.black_value = self.create_option_value(
            self.color_option,
            "Black",
            "black",
            sort_order=1,
        )

        self.white_value = self.create_option_value(
            self.color_option,
            "White",
            "white",
            sort_order=2,
        )

        self.small_value = self.create_option_value(
            self.size_option,
            "Small",
            "small",
        )

        self.other_product_value = self.create_option_value(
            self.other_product_option,
            "Black",
            "other-black",
        )

        self.list_url = reverse(
            "product-variant-option-value-list-create",
            kwargs={"variant_id": self.variant.pk},
        )

        self.client.force_authenticate(self.vendor_user)

    # ==================================================
    # Fixtures
    # ==================================================

    def create_vendor(self, email, company_name, approved=False):
        user = User.objects.create_user(
            email=email,
            password="test-password",
            first_name="Test",
            last_name="Vendor",
            phone_number=f"080{User.objects.count():08d}",
            role=User.Roles.VENDOR,
        )

        vendor = user.vendor_profile
        vendor.company_name = company_name

        if approved:
            vendor.verification_status = "APPROVED"

        vendor.save()
        return user

    def create_store(self, vendor, name, slug):
        return VendorStore.objects.create(
            vendor=vendor,
            name=name,
            slug=slug,
            address_line_1="1 Test Street",
            city="Lagos",
            state="Lagos",
            phone=f"080{VendorStore.objects.count():08d}",
            latitude=Decimal("6.5244000"),
            longitude=Decimal("3.3792000"),
            is_active=True,
            is_verified=True,
            accepting_orders=True,
        )

    def create_product(
        self,
        vendor,
        store,
        name,
        slug,
        sku,
    ):
        return Product.objects.create(
            vendor=vendor,
            store=store,
            category=self.category,
            name=name,
            slug=slug,
            sku=sku,
            price=Decimal("5000.00"),
            stock_quantity=10,
            track_inventory=True,
            is_active=True,
            is_published=True,
        )

    def create_variant(self, product, name, sku):
        return ProductVariant.objects.create(
            product=product,
            name=name,
            sku=sku,
            price=Decimal("5000.00"),
            stock_quantity=5,
            track_inventory=True,
            is_active=True,
            is_default=False,
        )

    def create_option(
        self,
        product,
        name,
        slug,
        sort_order=0,
        is_active=True,
    ):
        return ProductOption.objects.create(
            product=product,
            name=name,
            slug=slug,
            sort_order=sort_order,
            is_active=is_active,
        )

    def create_option_value(
        self,
        option,
        name,
        slug,
        sort_order=0,
        is_active=True,
    ):
        return ProductOptionValue.objects.create(
            option=option,
            name=name,
            slug=slug,
            sort_order=sort_order,
            is_active=is_active,
        )

    def detail_url(self, assignment):
        return reverse(
            "product-variant-option-value-detail",
            kwargs={
                "variant_id": assignment.variant_id,
                "pk": assignment.pk,
            },
        )

    def response_items(self, response):
        """
        Support both paginated and unpaginated DRF list responses.
        """
        if isinstance(response.data, dict):
            return response.data.get("results", [])

        return response.data

    # ==================================================
    # List
    # ==================================================

    def test_vendor_can_list_own_variant_option_values(self):
        first = ProductVariantOptionValue.objects.create(
            variant=self.variant,
            option_value=self.black_value,
        )
        second = ProductVariantOptionValue.objects.create(
            variant=self.variant,
            option_value=self.small_value,
        )

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        items = self.response_items(response)
        returned_ids = {str(item["id"]) for item in items}

        self.assertEqual(
            returned_ids,
            {str(first.pk), str(second.pk)},
        )

    def test_vendor_receives_empty_list_when_variant_has_no_assignments(self):
        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.response_items(response),
            [],
        )

    def test_vendor_cannot_list_another_vendors_variant_assignments(self):
        assignment = ProductVariantOptionValue.objects.create(
            variant=self.other_variant,
            option_value=self.other_product_value,
        )

        other_list_url = reverse(
            "product-variant-option-value-list-create",
            kwargs={"variant_id": self.other_variant.pk},
        )

        response = self.client.get(other_list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            self.response_items(response),
            [],
        )
        self.assertTrue(
            ProductVariantOptionValue.objects.filter(
                pk=assignment.pk,
            ).exists()
        )

    # ==================================================
    # Create
    # ==================================================

    def test_vendor_can_assign_option_value_to_own_variant(self):
        response = self.client.post(
            self.list_url,
            {
                "option_value_id": str(self.black_value.pk),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )

        self.assertTrue(
            ProductVariantOptionValue.objects.filter(
                variant=self.variant,
                option_value=self.black_value,
            ).exists()
        )

        self.assertEqual(
            response.data["display_name"],
            "Color: Black",
        )

        self.assertEqual(
            response.data["option"],
            "Color",
        )

        self.assertEqual(
            response.data["value"],
            "Black",
        )

    def test_create_rejects_missing_option_value(self):
        response = self.client.post(
            self.list_url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertFalse(
            ProductVariantOptionValue.objects.filter(
                variant=self.variant,
            ).exists()
        )

    def test_create_rejects_option_value_from_another_product(self):
        response = self.client.post(
            self.list_url,
            {
                "option_value_id": str(
                    self.other_product_value.pk
                ),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertIn(
            "option_value_id",
            response.data,
        )

        self.assertFalse(
            ProductVariantOptionValue.objects.filter(
                variant=self.variant,
            ).exists()
        )

    def test_create_rejects_inactive_option(self):
        inactive_option = self.create_option(
            self.product,
            "Material",
            "material",
            is_active=False,
        )

        inactive_option_value = self.create_option_value(
            inactive_option,
            "Cotton",
            "cotton",
        )

        response = self.client.post(
            self.list_url,
            {
                "option_value_id": str(
                    inactive_option_value.pk
                ),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertIn(
            "option_value_id",
            response.data,
        )

    def test_create_rejects_inactive_option_value(self):
        inactive_value = self.create_option_value(
            self.color_option,
            "Blue",
            "blue",
            is_active=False,
        )

        response = self.client.post(
            self.list_url,
            {
                "option_value_id": str(inactive_value.pk),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertIn(
            "option_value_id",
            response.data,
        )

    def test_create_rejects_second_value_for_same_option(self):
        ProductVariantOptionValue.objects.create(
            variant=self.variant,
            option_value=self.black_value,
        )

        response = self.client.post(
            self.list_url,
            {
                "option_value_id": str(self.white_value.pk),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertIn(
            "option_value_id",
            response.data,
        )

        self.assertEqual(
            ProductVariantOptionValue.objects.filter(
                variant=self.variant,
            ).count(),
            1,
        )

    def test_create_rejects_duplicate_option_value_assignment(self):
        ProductVariantOptionValue.objects.create(
            variant=self.variant,
            option_value=self.black_value,
        )

        response = self.client.post(
            self.list_url,
            {
                "option_value_id": str(self.black_value.pk),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertEqual(
            ProductVariantOptionValue.objects.filter(
                variant=self.variant,
            ).count(),
            1,
        )

    # ==================================================
    # Retrieve
    # ==================================================

    def test_vendor_can_retrieve_own_assignment(self):
        assignment = ProductVariantOptionValue.objects.create(
            variant=self.variant,
            option_value=self.black_value,
        )

        response = self.client.get(
            self.detail_url(assignment),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["id"],
            str(assignment.pk),
        )

        self.assertEqual(
            response.data["display_name"],
            "Color: Black",
        )

    def test_vendor_cannot_retrieve_another_vendors_assignment(self):
        assignment = ProductVariantOptionValue.objects.create(
            variant=self.other_variant,
            option_value=self.other_product_value,
        )

        response = self.client.get(
            self.detail_url(assignment),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    # ==================================================
    # Delete
    # ==================================================

    def test_vendor_can_delete_own_assignment(self):
        assignment = ProductVariantOptionValue.objects.create(
            variant=self.variant,
            option_value=self.black_value,
        )

        response = self.client.delete(
            self.detail_url(assignment),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT,
        )

        self.assertFalse(
            ProductVariantOptionValue.objects.filter(
                pk=assignment.pk,
            ).exists()
        )

    def test_deleting_assignment_does_not_delete_option_value(self):
        assignment = ProductVariantOptionValue.objects.create(
            variant=self.variant,
            option_value=self.black_value,
        )

        response = self.client.delete(
            self.detail_url(assignment),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT,
        )

        self.assertTrue(
            ProductOptionValue.objects.filter(
                pk=self.black_value.pk,
            ).exists()
        )

        self.assertTrue(
            ProductOption.objects.filter(
                pk=self.color_option.pk,
            ).exists()
        )

    def test_vendor_cannot_delete_another_vendors_assignment(self):
        assignment = ProductVariantOptionValue.objects.create(
            variant=self.other_variant,
            option_value=self.other_product_value,
        )

        response = self.client.delete(
            self.detail_url(assignment),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertTrue(
            ProductVariantOptionValue.objects.filter(
                pk=assignment.pk,
            ).exists()
        )

    # ==================================================
    # Permissions
    # ==================================================

    def test_unauthenticated_user_cannot_list_assignments(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_unapproved_vendor_cannot_list_assignments(self):
        self.client.force_authenticate(
            self.unapproved_vendor_user,
        )

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_unapproved_vendor_cannot_create_assignment(self):
        self.client.force_authenticate(
            self.unapproved_vendor_user,
        )

        response = self.client.post(
            self.list_url,
            {
                "option_value_id": str(self.black_value.pk),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.assertFalse(
            ProductVariantOptionValue.objects.filter(
                variant=self.variant,
            ).exists()
        )

    def test_non_vendor_user_cannot_access_assignments(self):
        customer = User.objects.create_user(
            email="option.customer@example.com",
            password="test-password",
            first_name="Test",
            last_name="Customer",
            phone_number=f"080{User.objects.count():08d}",
            role=User.Roles.CUSTOMER,
        )

        self.client.force_authenticate(customer)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )
