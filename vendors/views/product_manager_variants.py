
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from vendors.models import ProductVariant
from vendors.serializers.product import ProductVariantSerializer
from vendors.views.product_manager import StoreManagerAccessMixin


class StoreManagerProductVariantListCreateView(
    StoreManagerAccessMixin,
    generics.ListAPIView,
):
    """
    Read-only variant listing for a product in the manager's
    assigned store.

    Variant creation and configuration are reserved for Vendors.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductVariantSerializer

    def get_product(self):
        return get_object_or_404(
            self.get_manager_queryset(),
            pk=self.kwargs["product_id"],
        )

    def get_queryset(self):
        product = self.get_product()

        return (
            ProductVariant.objects
            .filter(product=product)
            .select_related(
                "product",
                "product__store",
                "product__vendor",
            )
            .prefetch_related(
                "option_values",
                "images",
            )
            .order_by("sort_order", "created_at")
        )


class StoreManagerProductVariantDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveAPIView,
):
    """
    Read-only variant detail for products in the manager's
    assigned store.

    Store Managers cannot create, update, or delete variants.
    Inventory changes use dedicated inventory endpoints.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductVariantSerializer

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductVariant.objects
            .filter(
                product__store_id=assignment.store_id,
                product__vendor_id=assignment.vendor_id,
                product_id=self.kwargs["product_id"],
            )
            .select_related(
                "product",
                "product__store",
                "product__vendor",
            )
            .prefetch_related(
                "option_values",
                "images",
            )
        )
