
from rest_framework import generics

from accounts.permissions import IsApprovedVendor
from vendors.models.product_variant_option_value import (
    ProductVariantOptionValue,
)
from vendors.serializers.product_variant_option_value import (
    ProductVariantOptionValueSerializer,
)


class ProductVariantOptionValueDetailView(
    generics.RetrieveDestroyAPIView
):
    """
    Retrieve or remove an option value assigned to a product variant.

    GET:
        Retrieve a single ProductVariantOptionValue.

    DELETE:
        Remove the option value assignment from the variant.

    Deleting this object only removes the relationship between
    the ProductVariant and ProductOptionValue. It does not delete
    the option value, option, variant, or product.
    """

    serializer_class = ProductVariantOptionValueSerializer
    permission_classes = [IsApprovedVendor]

    queryset = (
        ProductVariantOptionValue.objects
        .select_related(
            "variant",
            "variant__product",
            "variant__product__vendor",
            "option_value",
            "option_value__option",
            "option_value__option__product",
        )
    )

    def get_queryset(self):
        """
        Restrict assignments to products owned by the
        authenticated vendor.
        """
        return super().get_queryset().filter(
            variant__product__vendor__user=self.request.user,
        )
