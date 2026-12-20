from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from rest_framework.test import APIClient

from vendors.models import (
    Product,
    ProductCategory,
    VendorProfile,
    VendorStore,
)
from vendors.models.product_variant import ProductVariant


class VendorDashboardInventoryTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.vendor_user = User.objects.create_user(
            email="inventory.vendor@example.com",
            password="test-password",
            first_name="Inventory",
            last_name="Vendor",
            phone_number="08031000001",
            role=User.Roles.VENDOR,
        )

        cls.vendor = VendorProfile.objects.get(
            user=cls.vendor_user,
        )
        cls.vendor.company_name = "Inventory Test Vendor"
        cls.vendor.verification_status = (
            VendorProfile.VerificationStatus.APPROVED
        )
        cls.vendor.approved_by = cls.vendor_user
        cls.vendor.approved_at = timezone.now()
        cls.vendor.save()
        cls.vendor_user.refresh_from_db()

        cls.store = cls.create_store(
            vendor=cls.vendor,
            name="Inventory Test Store",
            slug="inventory-test-store",
            phone="08031000002",
        )

        cls.second_store = cls.create_store(
            vendor=cls.vendor,
            name="Second Inventory Store",
            slug="second-inventory-store",
            phone="08031000003",
        )

        cls.category = ProductCategory.objects.create(
            name="Inventory Test Category",
            slug="inventory-test-category",
            description="Inventory dashboard test category.",
        )

        cls.standalone_product = cls.create_product(
            vendor=cls.vendor,
            store=cls.store,
            name="Standalone Product",
            slug="standalone-product",
            sku="INV-STANDALONE-001",
            stock_quantity=3,
        )

        cls.other_vendor_user = User.objects.create_user(
            email="other.inventory.vendor@example.com",
            password="test-password",
            first_name="Other",
            last_name="Vendor",
            phone_number="08031000004",
            role=User.Roles.VENDOR,
        )

        cls.other_vendor = VendorProfile.objects.get(
            user=cls.other_vendor_user,
        )
        cls.other_vendor.company_name = "Other Inventory Vendor"
        cls.other_vendor.verification_status = (
            VendorProfile.VerificationStatus.APPROVED
        )
        cls.other_vendor.approved_by = cls.other_vendor_user
        cls.other_vendor.approved_at = timezone.now()
        cls.other_vendor.save()
        cls.other_vendor_user.refresh_from_db()

        cls.other_store = cls.create_store(
            vendor=cls.other_vendor,
            name="Other Vendor Store",
            slug="other-inventory-store",
            phone="08031000005",
        )

        cls.other_product = cls.create_product(
            vendor=cls.other_vendor,
            store=cls.other_store,
            name="Other Vendor Product",
            slug="other-vendor-product",
            sku="INV-OTHER-001",
            stock_quantity=0,
        )

    @classmethod
    def create_store(
        cls,
        vendor,
        name,
        slug,
        phone,
    ):
        return VendorStore.objects.create(
            vendor=vendor,
            name=name,
            slug=slug,
            address_line_1="1 Inventory Street",
            city="Ikeja",
            state="Lagos",
            phone=phone,
            latitude=Decimal("6.6018380"),
            longitude=Decimal("3.3514860"),
            is_active=True,
            is_verified=True,
            accepting_orders=True,
        )

    @classmethod
    def create_product(
        cls,
        vendor,
        store,
        name,
        slug,
        sku,
        stock_quantity,
        track_inventory=True,
        low_stock_threshold=None,
    ):
        return Product.objects.create(
            vendor=vendor,
            store=store,
            category=cls.category,
            name=name,
            slug=slug,
            sku=sku,
            price=Decimal("1500.00"),
            stock_quantity=stock_quantity,
            track_inventory=track_inventory,
            low_stock_threshold=low_stock_threshold,
            is_active=False,
            is_published=False,
        )

    def setUp(self):
        self.client = APIClient()

        self.client.force_authenticate(
            user=self.vendor_user,
        )

    def inventory_url(self):
        return "/vendors/dashboard/inventory/"

    def get_results(self, response):
        return response.data["data"]["results"]

    def find_item(self, results, name):
        return next(
            item for item in results
            if item["name"] == name
        )

    # ==================================================
    # Access and response structure
    # ==================================================

    def test_approved_vendor_can_access_inventory(self):
        response = self.client.get(self.inventory_url())

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])

    def test_inventory_returns_paginated_response(self):
        response = self.client.get(self.inventory_url())

        self.assertEqual(response.status_code, 200)

        data = response.data["data"]

        self.assertIn("count", data)
        self.assertIn("next", data)
        self.assertIn("previous", data)
        self.assertIn("results", data)

    def test_inventory_contains_expected_fields(self):
        response = self.client.get(self.inventory_url())

        self.assertEqual(response.status_code, 200)

        item = self.find_item(
            self.get_results(response),
            "Standalone Product",
        )

        expected_fields = {
            "id",
            "item_type",
            "name",
            "sku",
            "store_id",
            "store_name",
            "product_id",
            "product_name",
            "stock_quantity",
            "low_stock_threshold",
            "stock_status",
        }

        self.assertEqual(
            set(item.keys()),
            expected_fields,
        )

    # ==================================================
    # Product inventory
    # ==================================================

    def test_tracked_standalone_product_is_included(self):
        response = self.client.get(self.inventory_url())

        self.assertEqual(response.status_code, 200)

        results = self.get_results(response)

        item = self.find_item(
            results,
            "Standalone Product",
        )

        self.assertEqual(item["item_type"], "PRODUCT")
        self.assertEqual(item["stock_quantity"], 3)

    def test_inactive_unpublished_product_is_included(self):
        response = self.client.get(self.inventory_url())

        results = self.get_results(response)

        item = self.find_item(
            results,
            "Standalone Product",
        )

        self.assertEqual(item["name"], "Standalone Product")

    def test_untracked_product_is_excluded(self):
        self.create_product(
            vendor=self.vendor,
            store=self.store,
            name="Untracked Product",
            slug="untracked-product",
            sku="INV-UNTRACKED-001",
            stock_quantity=20,
            track_inventory=False,
        )

        response = self.client.get(self.inventory_url())

        names = [
            item["name"]
            for item in self.get_results(response)
        ]

        self.assertNotIn("Untracked Product", names)

    # ==================================================
    # Variant inventory
    # ==================================================

    def test_variants_are_included_individually(self):
        parent = self.create_product(
            vendor=self.vendor,
            store=self.store,
            name="Variant Parent",
            slug="variant-parent",
            sku="INV-PARENT-001",
            stock_quantity=100,
        )

        variant = ProductVariant.objects.create(
            product=parent,
            name="Variant Small",
            sku="INV-VARIANT-SMALL",
            stock_quantity=4,
            track_inventory=True,
        )

        response = self.client.get(self.inventory_url())

        self.assertEqual(response.status_code, 200)

        results = self.get_results(response)

        item = self.find_item(
            results,
            "Variant Small",
        )

        self.assertEqual(item["item_type"], "VARIANT")
        self.assertEqual(str(item["id"]), str(variant.pk))
        self.assertEqual(str(item["product_id"]), str(parent.pk))
        self.assertEqual(item["product_name"], "Variant Parent")

    def test_parent_product_is_excluded_when_variants_exist(self):
        parent = self.create_product(
            vendor=self.vendor,
            store=self.store,
            name="Parent With Variants",
            slug="parent-with-variants",
            sku="INV-PARENT-002",
            stock_quantity=100,
        )

        ProductVariant.objects.create(
            product=parent,
            name="Parent Variant One",
            sku="INV-PARENT-VARIANT-001",
            stock_quantity=5,
            track_inventory=True,
        )

        response = self.client.get(self.inventory_url())

        names = [
            item["name"]
            for item in self.get_results(response)
        ]

        self.assertNotIn("Parent With Variants", names)
        self.assertIn("Parent Variant One", names)

    # ==================================================
    # Stock classification
    # ==================================================

    def test_out_of_stock_classification(self):
        self.create_product(
            vendor=self.vendor,
            store=self.store,
            name="Out Of Stock Product",
            slug="out-of-stock-product",
            sku="INV-OUT-001",
            stock_quantity=0,
        )

        response = self.client.get(
            self.inventory_url(),
            {"stock_status": "OUT_OF_STOCK"},
        )

        self.assertEqual(response.status_code, 200)

        results = self.get_results(response)

        self.assertTrue(results)

        for item in results:
            self.assertEqual(
                item["stock_status"],
                "OUT_OF_STOCK",
            )

    def test_low_stock_classification(self):
        response = self.client.get(
            self.inventory_url(),
            {"stock_status": "LOW_STOCK"},
        )

        self.assertEqual(response.status_code, 200)

        results = self.get_results(response)

        item = self.find_item(
            results,
            "Standalone Product",
        )

        self.assertEqual(item["stock_status"], "LOW_STOCK")
        self.assertEqual(item["low_stock_threshold"], 5)

    def test_healthy_stock_classification(self):
        self.create_product(
            vendor=self.vendor,
            store=self.store,
            name="Healthy Stock Product",
            slug="healthy-stock-product",
            sku="INV-HEALTHY-001",
            stock_quantity=10,
        )

        response = self.client.get(
            self.inventory_url(),
            {"stock_status": "HEALTHY"},
        )

        self.assertEqual(response.status_code, 200)

        results = self.get_results(response)

        item = self.find_item(
            results,
            "Healthy Stock Product",
        )

        self.assertEqual(item["stock_status"], "HEALTHY")

    def test_custom_low_stock_threshold_is_respected(self):
        self.create_product(
            vendor=self.vendor,
            store=self.store,
            name="Custom Threshold Product",
            slug="custom-threshold-product",
            sku="INV-CUSTOM-001",
            stock_quantity=8,
            low_stock_threshold=10,
        )

        response = self.client.get(
            self.inventory_url(),
            {"stock_status": "LOW_STOCK"},
        )

        self.assertEqual(response.status_code, 200)

        item = self.find_item(
            self.get_results(response),
            "Custom Threshold Product",
        )

        self.assertEqual(item["low_stock_threshold"], 10)
        self.assertEqual(item["stock_status"], "LOW_STOCK")

    # ==================================================
    # Filters
    # ==================================================

    def test_store_filter_returns_only_selected_store(self):
        self.create_product(
            vendor=self.vendor,
            store=self.second_store,
            name="Second Store Product",
            slug="second-store-product",
            sku="INV-SECOND-001",
            stock_quantity=10,
        )

        response = self.client.get(
            self.inventory_url(),
            {"store_id": str(self.second_store.pk)},
        )

        self.assertEqual(response.status_code, 200)

        results = self.get_results(response)

        self.assertTrue(results)

        for item in results:
            self.assertEqual(
                str(item["store_id"]),
                str(self.second_store.pk),
            )

    def test_invalid_store_id_returns_400(self):
        response = self.client.get(
            self.inventory_url(),
            {"store_id": "invalid-uuid"},
        )

        self.assertEqual(response.status_code, 400)

    def test_invalid_stock_status_returns_400(self):
        response = self.client.get(
            self.inventory_url(),
            {"stock_status": "UNKNOWN"},
        )

        self.assertEqual(response.status_code, 400)

    # ==================================================
    # Vendor isolation
    # ==================================================

    def test_other_vendor_inventory_is_excluded(self):
        response = self.client.get(self.inventory_url())

        self.assertEqual(response.status_code, 200)

        names = [
            item["name"]
            for item in self.get_results(response)
        ]

        self.assertNotIn("Other Vendor Product", names)

    # ==================================================
    # Permissions
    # ==================================================

    def test_unapproved_vendor_cannot_access_inventory(self):
      self.vendor.verification_status = (
          VendorProfile.VerificationStatus.PENDING
      )
      self.vendor.save(
          update_fields=["verification_status"],
      )

      self.vendor_user.refresh_from_db()

      try:
          response = self.client.get(self.inventory_url())

          self.assertEqual(response.status_code, 403)
      finally:
          self.vendor.verification_status = (
              VendorProfile.VerificationStatus.APPROVED
          )
          self.vendor.save(
              update_fields=["verification_status"],
          )

    def test_unauthenticated_user_cannot_access_inventory(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.inventory_url())

        self.assertEqual(response.status_code, 401)
