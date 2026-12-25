
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from vendors.models import ProductVariant, ProductVariantImage
from vendors.serializers.product import ProductVariantImageSerializer
from vendors.views.product_manager import StoreManagerAccessMixin


class StoreManagerProductVariantImageListView(
    StoreManagerAccessMixin,
    generics.ListAPIView,
):
    """
    Read-only image listing for a variant belonging to the
    manager's assigned store.

    Image uploads and configuration are reserved for Vendors.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductVariantImageSerializer

    def get_variant(self):
        return get_object_or_404(
            ProductVariant.objects.filter(
                product__in=self.get_manager_queryset()
            ),
            pk=self.kwargs["variant_id"],
            product_id=self.kwargs["product_id"],
        )

    def get_queryset(self):
        variant = self.get_variant()

        return (
            ProductVariantImage.objects
            .filter(variant=variant)
            .order_by("display_order", "created_at")
        )


class StoreManagerProductVariantImageDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveAPIView,
):
    """
    Read-only image detail for a variant belonging to the
    manager's assigned store.

    Store Managers cannot upload, update, or delete variant images.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductVariantImageSerializer

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductVariantImage.objects
            .filter(
                variant__product__store_id=assignment.store_id,
                variant__product__vendor_id=assignment.vendor_id,
                variant__product_id=self.kwargs["product_id"],
                variant_id=self.kwargs["variant_id"],
            )
            .select_related(
                "variant",
                "variant__product",
                "variant__product__store",
                "variant__product__vendor",
            )
        )
