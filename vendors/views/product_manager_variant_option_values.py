
from rest_framework import generics
from accounts.permissions import IsApprovedVendor
from rest_framework.permissions import IsAuthenticated

from vendors.models import ProductVariantOptionValue
from vendors.serializers.product_variant_option_value import (
    ProductVariantOptionValueSerializer,
)
from vendors.views.product_manager import StoreManagerAccessMixin


class StoreManagerProductVariantOptionValueListCreateView(
    StoreManagerAccessMixin,
    generics.ListAPIView,
):
    """
    Read-only listing of option-value assignments for a variant
    in the manager's assigned store.

    Creating or removing variant option-value assignments is
    reserved for Vendors.
    """

    permission_classes = [IsApprovedVendor]
    serializer_class = ProductVariantOptionValueSerializer
    queryset = ProductVariantOptionValue.objects.none()

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        product_id = self.kwargs.get("product_id")
        variant_id = self.kwargs.get("variant_id")

        if not product_id or not variant_id:
            return ProductVariantOptionValue.objects.none()

        return (
            ProductVariantOptionValue.objects
            .select_related(
                "variant",
                "variant__product",
                "variant__product__store",
                "variant__product__vendor",
                "option_value",
                "option_value__option",
            )
            .filter(
                variant__product__store_id=assignment.store_id,
                variant__product__vendor_id=assignment.vendor_id,
                variant__product_id=product_id,
                variant_id=variant_id,
            )
            .order_by(
                "option_value__option__sort_order",
                "option_value__option__name",
                "option_value__sort_order",
                "option_value__name",
            )
        )


class StoreManagerProductVariantOptionValueDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveAPIView,
):
    """
    Read-only detail of an option-value assignment for a variant
    in the manager's assigned store.

    Store Managers cannot remove or modify assignments.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductVariantOptionValueSerializer

    queryset = (
        ProductVariantOptionValue.objects
        .select_related(
            "variant",
            "variant__product",
            "variant__product__store",
            "variant__product__vendor",
            "option_value",
            "option_value__option",
            "option_value__option__product",
        )
    )

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            super().get_queryset()
            .filter(
                variant__product__store_id=assignment.store_id,
                variant__product__vendor_id=assignment.vendor_id,
                variant__product_id=self.kwargs.get("product_id"),
                variant_id=self.kwargs.get("variant_id"),
            )
        )
