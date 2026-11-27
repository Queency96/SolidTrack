
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from vendors.models import ProductVariant, ProductVariantImage
from vendors.serializers.product import ProductVariantImageSerializer
from vendors.services.product_variant_image import (
    ProductVariantImageService,
)
from vendors.views.product_manager import StoreManagerAccessMixin


class StoreManagerProductVariantImageListCreateView(
    StoreManagerAccessMixin,
    generics.ListCreateAPIView,
):
    """
    List and add images for a variant belonging to the manager's
    assigned store.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductVariantImageSerializer

    def get_variant(self):
        return get_object_or_404(
            ProductVariant.objects.filter(
                product__in=self.get_manager_queryset() # type: ignore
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

    def perform_create(self, serializer):
        image = ProductVariantImageService.create_image(
            variant=self.get_variant(),
            validated_data=serializer.validated_data,
        )

        serializer.instance = image


class StoreManagerProductVariantImageDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveUpdateDestroyAPIView,
):
    """
    Retrieve, update, or remove an image belonging to a variant
    in the manager's assigned store.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductVariantImageSerializer

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductVariantImage.objects
            .filter(
                variant__product__store_id=assignment.store_id, # type: ignore
                variant__product__vendor_id=assignment.vendor_id, # type: ignore
                variant__product_id=self.kwargs["product_id"], # type: ignore
                variant_id=self.kwargs["variant_id"],
            )
            .select_related(
                "variant",
                "variant__product",
                "variant__product__store",
                "variant__product__vendor",
            )
        )

    def perform_update(self, serializer):
        image = ProductVariantImageService.update_image(
            image=serializer.instance,
            validated_data=serializer.validated_data,
        )

        serializer.instance = image

    def perform_destroy(self, instance):
        ProductVariantImageService.delete_image(instance) # type: ignore
