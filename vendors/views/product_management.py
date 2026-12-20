from django.db.models import Prefetch

from rest_framework import generics

from accounts.permissions import IsApprovedVendor
from vendors.models import (
    Product,
    ProductImage,
    ProductVariantImage,
)
from vendors.serializers.product import (
    ProductCreateSerializer,
    ProductListSerializer,
    ProductSerializer,
    ProductUpdateSerializer,
)


class VendorProductListCreateView(generics.ListCreateAPIView):
    """
    List and create products belonging to the authenticated
    approved vendor.

    GET:
        Returns all products owned by the vendor, including
        inactive and unpublished products.

    POST:
        Creates a product using the transactional nested
        ProductCreateSerializer.
    """

    permission_classes = [IsApprovedVendor]

    def get_queryset(self):
        return (
            Product.objects
            .filter(vendor__user=self.request.user)
            .select_related(
                "vendor",
                "store",
                "category",
            )
            .order_by("-created_at")
        )

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ProductCreateSerializer

        return ProductListSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["_vendor"] = self.request.user.vendor_profile
        return context


class VendorProductDetailView(generics.RetrieveUpdateAPIView):
    """
    Retrieve and update a product belonging to the
    authenticated approved vendor.

    PATCH can be used to archive or unpublish a product.

    Hard deletion is deliberately not exposed because
    products may be referenced by existing orders and
    transaction history.
    """

    permission_classes = [IsApprovedVendor]

    def get_queryset(self):
        variant_images = (
            ProductVariantImage.objects
            .filter(is_active=True)
            .order_by(
                "-is_primary",
                "display_order",
                "created_at",
            )
        )

        return (
            Product.objects
            .filter(vendor__user=self.request.user)
            .select_related(
                "vendor",
                "store",
                "category",
            )
            .prefetch_related(
                "images",
                "options__values",
                "variants__variant_option_values__option_value__option",
                Prefetch(
                    "variants__images",
                    queryset=variant_images,
                    to_attr="_prefetched_variant_images",
                ),
            )
        )

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return ProductUpdateSerializer

        return ProductSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["_vendor"] = self.request.user.vendor_profile
        return context
