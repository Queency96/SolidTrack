
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated

from vendors.models import Product, ProductVariant
from vendors.views.product_manager import StoreManagerAccessMixin
from vendors.views.product_variant import (
    ProductVariantDetailView,
    ProductVariantListCreateView,
)


class StoreManagerProductVariantListCreateView(
    StoreManagerAccessMixin,
    ProductVariantListCreateView,
):
    """
    List and create variants for a product in the manager's store.

    Existing vendor variant creation and default-variant behavior
    are preserved.
    """

    permission_classes = [IsAuthenticated]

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
    ProductVariantDetailView,
):
    """
    Retrieve, update, or delete a variant belonging to a product
    in the manager's assigned store.
    """

    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductVariant.objects
            .filter(
                product__store_id=assignment.store_id, # type: ignore
                product__vendor_id=assignment.vendor_id, # type: ignore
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
