from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient
from django.urls import reverse

from vendors.models import Product, ProductCategory, VendorProfile, VendorStore


User = get_user_model()


class VendorProductManagementTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.vendor_user = self.create_vendor(
            "product.vendor@example.com",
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
            sku="TEST-SKU-001",
            price=Decimal("5000.00"),
            stock_quantity=10,
            track_inventory=True,
            is_active=True,
            is_published=True,
        )

        self.list_url = reverse("vendor-product-manage-list-create")
        self.detail_url = reverse(
            "vendor-product-manage-detail",
            kwargs={"pk": self.product.pk},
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
      
    def test_approved_vendor_can_list_own_products(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_vendor_can_retrieve_own_product(self):
        response = self.client.get(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(str(response.data["id"]), str(self.product.pk))

    def test_vendor_can_update_own_product(self):
        response = self.client.patch(
            self.detail_url,
            {"name": "Updated Product"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.product.refresh_from_db()
        self.assertEqual(self.product.name, "Updated Product")

    def test_vendor_can_archive_own_product(self):
        response = self.client.patch(
            self.detail_url,
            {"is_active": False},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.product.refresh_from_db()
        self.assertFalse(self.product.is_active)

    def test_vendor_can_unpublish_own_product(self):
        response = self.client.patch(
            self.detail_url,
            {"is_published": False},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.product.refresh_from_db()
        self.assertFalse(self.product.is_published)

    def test_vendor_cannot_delete_product(self):
        response = self.client.delete(self.detail_url)

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    def test_vendor_cannot_retrieve_another_vendors_product(self):
        other_user = self.create_vendor(
            "other.vendor@example.com",
            "Other Vendor",
            approved=True,
        )

        other_store = self.create_store(
            other_user.vendor_profile,
            "Other Store",
            "other-store",
        )

        other_product = Product.objects.create(
            vendor=other_user.vendor_profile,
            store=other_store,
            category=self.category,
            name="Other Product",
            slug="other-product",
            sku="OTHER-SKU-001",
            price=Decimal("3000.00"),
            stock_quantity=5,
        )

        url = reverse(
            "vendor-product-manage-detail",
            kwargs={"pk": other_product.pk},
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_unapproved_vendor_cannot_list_products(self):
        user = self.create_vendor(
            "unapproved.vendor@example.com",
            "Unapproved Vendor",
            approved=False,
        )

        self.client.force_authenticate(user)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_approved_vendor_can_create_product_in_own_store(self):
        payload = {
            "store": str(self.store.pk),
            "category": str(self.category.pk),
            "name": "New Vendor Product",
            "sku": "NEW-SKU-001",
            "short_description": "A newly created product",
            "description": "Product created through the Vendor API.",
            "price": "7500.00",
            "stock_quantity": 15,
            "track_inventory": True,
            "is_active": True,
            "is_published": True,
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

        self.assertTrue(
            Product.objects.filter(
                vendor=self.vendor,
                store=self.store,
                sku="NEW-SKU-001",
            ).exists()
        )

    def test_vendor_cannot_create_product_in_another_vendors_store(self):
        other_user = self.create_vendor(
            "foreign.store.vendor@example.com",
            "Foreign Store Vendor",
            approved=True,
        )

        other_store = self.create_store(
            other_user.vendor_profile,
            "Foreign Store",
            "foreign-store",
        )

        payload = {
            "store": str(other_store.pk),
            "category": str(self.category.pk),
            "name": "Unauthorized Product",
            "sku": "UNAUTHORIZED-SKU-001",
            "short_description": "Unauthorized product",
            "description": "This product must not be created.",
            "price": "5000.00",
            "stock_quantity": 10,
            "track_inventory": True,
            "is_active": True,
            "is_published": True,
        }

        response = self.client.post(
            self.list_url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
            response.data,
        )

        self.assertFalse(
            Product.objects.filter(
                vendor=self.vendor,
                sku="UNAUTHORIZED-SKU-001",
            ).exists()
        )

    def test_store_manager_cannot_access_vendor_product_list(self):
        manager = User.objects.create_user(
            email="product.manager@example.com",
            password="test-password",
            first_name="Store",
            last_name="Manager",
            phone_number="08030000099",
            role=User.Roles.STORE_MANAGER,
        )

        self.client.force_authenticate(manager)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_store_manager_cannot_access_vendor_product_detail(self):
        manager = User.objects.create_user(
            email="product.manager.detail@example.com",
            password="test-password",
            first_name="Store",
            last_name="Manager",
            phone_number="08030000098",
            role=User.Roles.STORE_MANAGER,
        )

        self.client.force_authenticate(manager)

        response = self.client.get(self.detail_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_vendor_cannot_create_product_with_duplicate_sku(self):
        payload = {
            "store": str(self.store.pk),
            "category": str(self.category.pk),
            "name": "Duplicate SKU Product",
            "sku": self.product.sku,
            "short_description": "Duplicate SKU test",
            "description": "This product uses an existing SKU.",
            "price": "6000.00",
            "stock_quantity": 10,
            "track_inventory": True,
            "is_active": True,
            "is_published": True,
        }

        response = self.client.post(
            self.list_url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
            response.data,
        )

        self.assertEqual(
            Product.objects.filter(
                vendor=self.vendor,
                sku=self.product.sku,
            ).count(),
            1,
        )

    def test_vendor_cannot_create_product_with_inactive_category(self):
        self.category.is_active = False
        self.category.save()

        payload = {
            "store": str(self.store.pk),
            "category": str(self.category.pk),
            "name": "Inactive Category Product",
            "sku": "INACTIVE-CATEGORY-001",
            "short_description": "Inactive category test",
            "description": "This category is inactive.",
            "price": "6000.00",
            "stock_quantity": 10,
            "track_inventory": True,
            "is_active": True,
            "is_published": True,
        }

        response = self.client.post(
            self.list_url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
            response.data,
        )

        self.assertFalse(
            Product.objects.filter(
                vendor=self.vendor,
                sku="INACTIVE-CATEGORY-001",
            ).exists()
        )

    def test_vendor_cannot_create_product_in_inactive_store(self):
        self.store.is_active = False
        self.store.save()

        payload = {
            "store": str(self.store.pk),
            "category": str(self.category.pk),
            "name": "Inactive Store Product",
            "sku": "INACTIVE-STORE-001",
            "short_description": "Inactive store test",
            "description": "This store is inactive.",
            "price": "6000.00",
            "stock_quantity": 10,
            "track_inventory": True,
            "is_active": True,
            "is_published": True,
        }

        response = self.client.post(
            self.list_url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
            response.data,
        )

        self.assertFalse(
            Product.objects.filter(
                vendor=self.vendor,
                sku="INACTIVE-STORE-001",
            ).exists()
        )

    def test_vendor_cannot_change_product_ownership(self):
        other_user = self.create_vendor(
            "ownership.vendor@example.com",
            "Ownership Test Vendor",
            approved=True,
        )

        response = self.client.patch(
            self.detail_url,
            {"vendor": str(other_user.vendor_profile.pk)},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.product.refresh_from_db()

        self.assertEqual(
            self.product.vendor_id,
            self.vendor.pk,
        )

    def test_vendor_cannot_update_another_vendors_product(self):
        other_user = self.create_vendor(
            "update.foreign.vendor@example.com",
            "Foreign Update Vendor",
            approved=True,
        )

        other_store = self.create_store(
            other_user.vendor_profile,
            "Foreign Update Store",
            "foreign-update-store",
        )

        other_product = Product.objects.create(
            vendor=other_user.vendor_profile,
            store=other_store,
            category=self.category,
            name="Foreign Product",
            slug="foreign-update-product",
            sku="FOREIGN-UPDATE-001",
            price=Decimal("4000.00"),
            stock_quantity=5,
        )

        url = reverse(
            "vendor-product-manage-detail",
            kwargs={"pk": other_product.pk},
        )

        response = self.client.patch(
            url,
            {"name": "Unauthorized Update"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        other_product.refresh_from_db()

        self.assertEqual(
            other_product.name,
            "Foreign Product",
        )