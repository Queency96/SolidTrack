from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APIClient

from vendors.models import (
    Product,
    ProductCategory,
    ProductVariant,
    VendorStore,
)


User = get_user_model()


class VendorProductVariantManagementTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.vendor_user = self.create_vendor(
            "variant.vendor@example.com",
            "Primary Vendor",
            approved=True,
        )
        self.vendor = self.vendor_user.vendor_profile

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

        self.product = Product.objects.create(
            vendor=self.vendor,
            store=self.store,
            category=self.category,
            name="Test Product",
            slug="test-product",
            sku="VARIANT-PRODUCT-001",
            price=Decimal("5000.00"),
            stock_quantity=10,
            track_inventory=True,
            is_active=True,
            is_published=True,
        )

        self.list_url = reverse(
            "product-variant-list-create",
            kwargs={"product_id": self.product.pk},
        )

        self.client.force_authenticate(self.vendor_user)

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
            phone="08030000001",
            latitude=Decimal("6.5244000"),
            longitude=Decimal("3.3792000"),
            is_active=True,
            is_verified=True,
            accepting_orders=True,
        )

    def create_variant(
        self,
        name,
        sku,
        is_default=False,
        price="5000.00",
    ):
        return ProductVariant.objects.create(
            product=self.product,
            name=name,
            sku=sku,
            price=Decimal(price),
            stock_quantity=5,
            track_inventory=True,
            is_active=True,
            is_default=is_default,
        )

    def variant_detail_url(self, variant):
        return reverse(
            "product-variant-detail",
            kwargs={
                "product_id": self.product.pk,
                "pk": variant.pk,
            },
        )

    def test_vendor_can_list_own_product_variants(self):
        self.create_variant("Small", "VAR-SMALL")
        self.create_variant("Large", "VAR-LARGE")

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_vendor_can_create_variant_for_own_product(self):
        payload = {
            "name": "Medium",
            "sku": "VAR-MEDIUM",
            "price": "6500.00",
            "stock_quantity": 8,
            "track_inventory": True,
            "is_active": True,
            "is_default": False,
        }

        response = self.client.post(
            self.list_url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )

        variant = ProductVariant.objects.get(
            product=self.product,
            sku="VAR-MEDIUM",
        )

        self.assertTrue(variant.is_default)

    def test_vendor_can_retrieve_own_variant(self):
        variant = self.create_variant(
            "Small",
            "VAR-SMALL",
            is_default=True,
        )

        response = self.client.get(
            self.variant_detail_url(variant)
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(str(response.data["id"]), str(variant.pk))

    def test_vendor_can_update_own_variant(self):
        variant = self.create_variant(
            "Small",
            "VAR-SMALL",
            is_default=True,
        )

        response = self.client.patch(
            self.variant_detail_url(variant),
            {"name": "Updated Small"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        variant.refresh_from_db()
        self.assertEqual(variant.name, "Updated Small")

    def test_vendor_cannot_retrieve_another_vendors_variant(self):
        other_user = self.create_vendor(
            "other.variant.vendor@example.com",
            "Other Vendor",
            approved=True,
        )

        other_store = self.create_store(
            other_user.vendor_profile,
            "Other Store",
            "other-variant-store",
        )

        other_product = Product.objects.create(
            vendor=other_user.vendor_profile,
            store=other_store,
            category=self.category,
            name="Other Product",
            slug="other-variant-product",
            sku="OTHER-VARIANT-PRODUCT",
            price=Decimal("3000.00"),
            stock_quantity=5,
        )

        other_variant = ProductVariant.objects.create(
            product=other_product,
            name="Other Variant",
            sku="OTHER-VARIANT-001",
            price=Decimal("3500.00"),
            stock_quantity=3,
        )

        response = self.client.get(
            reverse(
                "product-variant-detail",
                kwargs={
                    "product_id": other_product.pk,
                    "pk": other_variant.pk,
                },
            )
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_vendor_cannot_access_another_vendors_product_variants(self):
        other_user = self.create_vendor(
            "second.variant.vendor@example.com",
            "Second Vendor",
            approved=True,
        )

        other_store = self.create_store(
            other_user.vendor_profile,
            "Second Store",
            "second-variant-store",
        )

        other_product = Product.objects.create(
            vendor=other_user.vendor_profile,
            store=other_store,
            category=self.category,
            name="Second Product",
            slug="second-variant-product",
            sku="SECOND-VARIANT-PRODUCT",
            price=Decimal("3000.00"),
            stock_quantity=5,
        )

        response = self.client.get(
            reverse(
                "product-variant-list-create",
                kwargs={"product_id": other_product.pk},
            )
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_first_variant_becomes_default_automatically(self):
        response = self.client.post(
            self.list_url,
            {
                "name": "First Variant",
                "sku": "FIRST-VARIANT",
                "price": "5000.00",
                "stock_quantity": 5,
                "is_default": False,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )

        variant = ProductVariant.objects.get(
            product=self.product,
            sku="FIRST-VARIANT",
        )

        self.assertTrue(variant.is_default)

    def test_creating_new_default_variant_replaces_previous_default(self):
        existing_default = self.create_variant(
            "Small",
            "DEFAULT-SMALL",
            is_default=True,
        )

        response = self.client.post(
            self.list_url,
            {
                "name": "Large",
                "sku": "DEFAULT-LARGE",
                "price": "7000.00",
                "stock_quantity": 5,
                "is_default": True,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )

        existing_default.refresh_from_db()

        new_default = ProductVariant.objects.get(
            product=self.product,
            sku="DEFAULT-LARGE",
        )

        self.assertFalse(existing_default.is_default)
        self.assertTrue(new_default.is_default)

    def test_updating_variant_to_default_replaces_previous_default(self):
        existing_default = self.create_variant(
            "Small",
            "UPDATE-DEFAULT-SMALL",
            is_default=True,
        )

        other_variant = self.create_variant(
            "Large",
            "UPDATE-DEFAULT-LARGE",
        )

        response = self.client.patch(
            self.variant_detail_url(other_variant),
            {"is_default": True},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        existing_default.refresh_from_db()
        other_variant.refresh_from_db()

        self.assertFalse(existing_default.is_default)
        self.assertTrue(other_variant.is_default)

    def test_deleting_default_variant_assigns_replacement(self):
        default_variant = self.create_variant(
            "Small",
            "DELETE-DEFAULT-SMALL",
            is_default=True,
        )

        replacement = self.create_variant(
            "Large",
            "DELETE-DEFAULT-LARGE",
        )

        response = self.client.delete(
            self.variant_detail_url(default_variant)
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        replacement.refresh_from_db()

        self.assertFalse(
            ProductVariant.objects.filter(pk=default_variant.pk).exists()
        )
        self.assertTrue(replacement.is_default)

    def test_deleting_non_default_variant_preserves_existing_default(self):
        default_variant = self.create_variant(
            "Small",
            "KEEP-DEFAULT-SMALL",
            is_default=True,
        )

        other_variant = self.create_variant(
            "Large",
            "KEEP-DEFAULT-LARGE",
        )

        response = self.client.delete(
            self.variant_detail_url(other_variant)
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        default_variant.refresh_from_db()
        self.assertTrue(default_variant.is_default)

    def test_unapproved_vendor_cannot_list_variants(self):
        user = self.create_vendor(
            "unapproved.variant.vendor@example.com",
            "Unapproved Vendor",
            approved=False,
        )

        self.client.force_authenticate(user)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_unauthenticated_user_cannot_list_variants(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
