
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from vendors.models import ProductImage
from vendors.serializers.product import ProductImageSerializer
from vendors.services.image_service import ProductImageService

from vendors.views.product_manager import StoreManagerAccessMixin


class StoreManagerProductImageListCreateView(
    StoreManagerAccessMixin,
    generics.ListCreateAPIView,
):
    """
    List and add images for products in the manager's assigned store.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductImageSerializer

    def get_product(self):
        return get_object_or_404(
            self.get_manager_queryset(),
            pk=self.kwargs["product_id"],
        )

    def get_queryset(self):
        product = self.get_product()

        return (
            ProductImage.objects
            .filter(product=product)
            .order_by("display_order", "created_at")
        )

    def perform_create(self, serializer):
        image = ProductImageService.create_image(
            product=self.get_product(),
            validated_data=serializer.validated_data,
        )

        serializer.instance = image


class StoreManagerProductImageDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveUpdateDestroyAPIView,
):
    """
    Retrieve, update, or remove an image belonging to a product
    in the manager's assigned store.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductImageSerializer

    def get_queryset(self):
        return (
            ProductImage.objects
            .filter(
                product__store_id=self.get_manager_assignment().store_id, # type: ignore
                product__vendor_id=self.get_manager_assignment().vendor_id, # type: ignore
            )
            .select_related(
                "product",
                "product__store",
                "product__vendor",
            )
        )

    def perform_update(self, serializer):
        image = ProductImageService.update_image(
            image=serializer.instance,
            validated_data=serializer.validated_data,
        )

        serializer.instance = image

    def perform_destroy(self, instance):
        ProductImageService.delete_image(instance) # type: ignore
