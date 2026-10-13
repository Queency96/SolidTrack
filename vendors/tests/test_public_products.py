from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status

from accounts.models import User
from vendors.models import (
    Product,
    ProductCategory,
    VendorProfile,
    VendorStore,
)


PUBLIC_PRODUCT_LIST = "public-product-list"
PUBLIC_PRODUCT_DETAIL = "public-product-detail"


# ============================================================
# Helpers
# ============================================================

def _results(response):
    """
    Extract the payload list from a paginated DRF response.

    The public product list endpoint is paginated, so
    response.data is a dict with a "results" key, not a
    bare list. Tests should never iterate response.data
    directly.
    """
    data = response.data

    if isinstance(data, dict) and "results" in data:
        return data["results"]

    # Fallback if pagination is ever disabled
    return data


# ============================================================
# List view tests
# ============================================================

class PublicProductListViewTest(TestCase):
    """Test the public product listing API."""

    def setUp(self):
        self.client = APIClient()

        self.user = User.objects.create_user(
            email="vendor@example.com",
            password="testpass123",
            first_name="Vendor",
            last_name="User",
        )

        self.vendor = VendorProfile.objects.create(
            user=self.user,
            company_name="Test Vendor",
        )

        self.category = ProductCategory.objects.create(
            name="Electronics",
            slug="electronics",
            is_active=True,
        )

        self.store = VendorStore.objects.create(
            vendor=self.vendor,
            name="Test Store",
            slug="test-store",
            address_line_1="123 Test St",
            city="Lagos",
            state="Lagos",
            country="Nigeria",
            latitude=Decimal("6.5244000"),
            longitude=Decimal("3.3792000"),
            is_active=True,
            is_verified=True,
            accepting_orders=True,
        )

        self.product = Product.objects.create(
            vendor=self.vendor,
            store=self.store,
            category=self.category,
            name="Test Product",
            slug="test-product",
            sku="TEST-001",
            short_description="A test product",
            description="Full description",
            price=100.00,
            stock_quantity=10,
            is_active=True,
            is_published=True,
        )

        self.unpublished = Product.objects.create(
            vendor=self.vendor,
            store=self.store,
            category=self.category,
            name="Unpublished Product",
            slug="unpublished",
            sku="TEST-002",
            price=200.00,
            stock_quantity=5,
            is_active=True,
            is_published=False,
        )

    # --------------------------------------------------------

    def test_filter_by_in_stock(self):
        """
        The list endpoint should only return in-stock products
        when ?in_stock=true. Add an out-of-stock product and
        verify it is excluded.
        """

        url = reverse(PUBLIC_PRODUCT_LIST)

        # Baseline — capture how many published products
        # the endpoint currently returns.
        baseline = _results(
            self.client.get(url, {"in_stock": "true"})
        )
        baseline_count = len(baseline)

        out_of_stock = Product.objects.create(
            vendor=self.vendor,
            store=self.store,
            category=self.category,
            name="Out of Stock Product",
            slug="out-of-stock",
            sku="TEST-003",
            price=50.00,
            stock_quantity=0,
            is_active=True,
            is_published=True,
        )
        self.assertTrue(out_of_stock.pk)

        response = self.client.get(url, {"in_stock": "true"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = _results(response)

        # The out-of-stock product must NOT appear.
        slugs = [item["slug"] for item in results]
        self.assertNotIn("out-of-stock", slugs)

        # Count must equal the baseline (the new product
        # was filtered out).
        self.assertEqual(len(results), baseline_count)

    def test_search_by_name(self):
        """
        The list endpoint supports ?search= via DRF's
        SearchFilter (search_fields configured on
        _ProductFilterMixin).

        Asserts the seeded product appears in the results,
        rather than asserting a specific count, so the test
        is resilient to other products in the database.
        """

        url = reverse(PUBLIC_PRODUCT_LIST)

        response = self.client.get(url, {"search": "Test Product"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = _results(response)

        slugs = [item["slug"] for item in results]

        self.assertIn("test-product", slugs)

        # The search should return exactly the seeded product
        # when nothing else in the DB matches "Test Product".
        
        matching = [item for item in results if item["slug"] == "test-product"]
        self.assertEqual(len(matching), 1)


    def test_detail_view_returns_product(self):
        url = reverse(PUBLIC_PRODUCT_DETAIL, args=[self.product.id])

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.data
        self.assertEqual(data["name"], "Test Product")
        self.assertEqual(data["slug"], "test-product")
        self.assertIn("images", data)
        self.assertIn("variants", data)

    def test_detail_view_404_for_unpublished(self):
        url = reverse(
            PUBLIC_PRODUCT_DETAIL,
            args=[self.unpublished.id],
        )

        response = self.client.get(url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )


# ============================================================
# Serializer / list shape tests
# ============================================================

class PublicProductSerializerTest(TestCase):
    """Test the public product serializers."""

    def setUp(self):
        self.client = APIClient()

        self.user = User.objects.create_user(
            email="vendor2@example.com",
            password="testpass123",
            first_name="Vendor",
            last_name="User",
        )

        self.vendor = VendorProfile.objects.create(
            user=self.user,
            company_name="Test Vendor Co",
        )

        self.category = ProductCategory.objects.create(
            name="Electronics",
            slug="electronics",
            is_active=True,
        )

        self.store = VendorStore.objects.create(
            vendor=self.vendor,
            name="Downtown Store",
            slug="downtown",
            address_line_1="123 Main St",
            city="Lagos",
            state="Lagos",
            country="Nigeria",
            latitude=Decimal("6.5244000"),
            longitude=Decimal("3.3792000"),
            is_active=True,
            is_verified=True,
            accepting_orders=True,
        )

        self.product = Product.objects.create(
            vendor=self.vendor,
            store=self.store,
            category=self.category,
            name="Smartphone",
            slug="smartphone",
            sku="PHONE-001",
            short_description="Latest model",
            price=50000.00,
            compare_at_price=60000.00,
            stock_quantity=25,
            is_active=True,
            is_published=True,
            is_featured=True,
        )

        self.unpublished = Product.objects.create(
            vendor=self.vendor,
            store=self.store,
            category=self.category,
            name="Unpublished Product",
            slug="unpublished",
            sku="TEST-002",
            price=200.00,
            stock_quantity=5,
            is_active=True,
            is_published=False,
        )

    # --------------------------------------------------------

    def test_serializer_exposes_expected_fields(self):
        """
        Verify the list serializer exposes the fields the
        frontend contract requires.

        NOTE: The list serializer returns UUIDs for vendor,
        store, and category (not human-readable names). If
        the frontend needs names, add them to the serializer
        or use the detail serializer.
        """

        from vendors.serializers.product import (
            PublicProductSerializer,
        )

        serializer = PublicProductSerializer(self.product)
        data = serializer.data

        for field in (
            "id",
            "name",
            "slug",
            "sku",
            "price",
            "compare_at_price",
            "is_featured",
            "vendor",
            "store",
            "category",
            "images",
            "primary_image",
            "created_at",
        ):
            self.assertIn(
                field,
                data,
                f"List serializer missing field: {field}",
            )

    def test_list_returns_only_published_products(self):
        url = reverse(PUBLIC_PRODUCT_LIST)

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = _results(response)

        slugs = [item["slug"] for item in results]

        self.assertIn("smartphone", slugs)
        self.assertNotIn("unpublished", slugs)

    def test_unpublished_products_hidden(self):
        url = reverse(PUBLIC_PRODUCT_LIST)

        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = _results(response)

        slugs = [item["slug"] for item in results]

        self.assertNotIn("unpublished", slugs)

    def test_filter_by_category(self):
        url = reverse(PUBLIC_PRODUCT_LIST)

        response = self.client.get(
            url,
            {"category": "electronics"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = _results(response)

        # Every result must belong to the electronics
        # category (by UUID).
        for item in results:
            self.assertEqual(
                str(item["category"]),
                str(self.category.id),
            )

    def test_filter_by_store(self):
        url = reverse(PUBLIC_PRODUCT_LIST)

        response = self.client.get(
            url,
            {"store": "downtown"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = _results(response)

        # Every result must belong to the downtown store.
        for item in results:
            self.assertEqual(
                str(item["store"]),
                str(self.store.id),
            )

    def test_filter_by_featured(self):
        url = reverse(PUBLIC_PRODUCT_LIST)

        response = self.client.get(url, {"featured": "true"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = _results(response)

        # Every result must be featured.
        for item in results:
            self.assertTrue(item["is_featured"])

        # The seeded product is featured, so it must appear.
        slugs = [item["slug"] for item in results]
        self.assertIn("smartphone", slugs)