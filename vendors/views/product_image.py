
from rest_framework import generics
from rest_framework.exceptions import NotFound

from accounts.permissions import IsApprovedVendor
from vendors.models import Product, ProductImage
from vendors.serializers.product import ProductImageSerializer
from vendors.services import ProductImageService


class ProductImageListCreateView(generics.ListCreateAPIView):
    """
    List and create images for a vendor-owned product.

    Only approved vendors can manage images belonging to
    their own products.
    """

    permission_classes = [IsApprovedVendor]
    serializer_class = ProductImageSerializer

    def get_product(self):
        """
        Return the requested product only if it belongs to
        the authenticated vendor.
        """

        if not hasattr(self, "_product"):
            self._product = (
                Product.objects
                .select_related("vendor", "store", "category")
                .filter(
                    pk=self.kwargs["product_id"],
                    vendor__user=self.request.user,
                )
                .first()
            )

        return self._product

    def get_queryset(self):
        """
        Return images belonging to the vendor-owned product.
        """

        product = self.get_product()

        if product is None:
            return ProductImage.objects.none()

        return (
            ProductImage.objects
            .filter(product_id=product.pk)
            .select_related("product")
            .order_by("display_order", "created_at")
        )

    def list(self, request, *args, **kwargs):
        """
        Return 404 when the product is missing or not owned
        by the authenticated vendor.
        """

        if self.get_product() is None:
            raise NotFound("Product not found.")

        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        """
        Delegate image creation and primary-image management
        to ProductImageService.
        """

        product = self.get_product()

        if product is None:
            raise NotFound("Product not found.")

        image = ProductImageService.create_image(
            product=product,
            validated_data=dict(serializer.validated_data),
        )

        serializer.instance = image


class ProductImageDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    Retrieve, update, or delete an image belonging to a
    vendor-owned product.
    """

    permission_classes = [IsApprovedVendor]
    serializer_class = ProductImageSerializer

    def get_queryset(self):
        return (
            ProductImage.objects
            .filter(
                product_id=self.kwargs["product_id"],
                product__vendor__user=self.request.user,
            )
            .select_related(
                "product",
                "product__vendor",
                "product__store",
            )
            .order_by("display_order", "created_at")
        )

    def perform_update(self, serializer):
        image = ProductImageService.update_image(
            image=self.get_object(),
            validated_data=dict(serializer.validated_data),
        )

        serializer.instance = image

    def perform_destroy(self, instance):
        ProductImageService.delete_image(image=instance)
