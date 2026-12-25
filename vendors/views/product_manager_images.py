
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from vendors.models import ProductImage
from vendors.serializers.product import ProductImageSerializer

from vendors.views.product_manager import StoreManagerAccessMixin


class StoreManagerProductImageListCreateView(
    StoreManagerAccessMixin,
    generics.ListAPIView,
):
    """
    Read-only image listing for products in the manager's
    assigned store.

    Image creation and management are reserved for Vendors.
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


class StoreManagerProductImageDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveAPIView,
):
    """
    Read-only image detail for products in the manager's
    assigned store.

    Store Managers cannot create, update, or delete images.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductImageSerializer

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductImage.objects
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
        )
