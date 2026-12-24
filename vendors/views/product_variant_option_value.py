
from rest_framework import generics
from rest_framework.exceptions import NotFound

from accounts.permissions import IsApprovedVendor
from vendors.models import (
    ProductVariant,
    ProductVariantOptionValue,
)
from vendors.serializers.product_variant_option_value import (
    ProductVariantOptionValueSerializer,
)


class ProductVariantOptionValueListCreateView(
    generics.ListCreateAPIView
):
    """
    List and assign option values to a product variant.

    Only approved vendors can access this endpoint.
    Vendors can only access variants belonging to their own
    vendor account.
    """

    permission_classes = [IsApprovedVendor]
    serializer_class = ProductVariantOptionValueSerializer
    queryset = ProductVariantOptionValue.objects.none()

    def get_variant(self):
        """
        Resolve and cache the requested variant, enforcing ownership.
        """
        if not hasattr(self, "_variant"):
            variant_id = self.kwargs.get("variant_id")

            if not variant_id:
                self._variant = None
            else:
                self._variant = (
                    ProductVariant.objects
                    .select_related(
                        "product",
                        "product__vendor",
                    )
                    .filter(
                        pk=variant_id,
                        product__vendor__user=self.request.user,
                    )
                    .first()
                )

        return self._variant

    def get_queryset(self):
        """
        Return assignments belonging to the vendor's own variant.
        """
        variant = self.get_variant()

        if variant is None:
            return ProductVariantOptionValue.objects.none()

        return (
            ProductVariantOptionValue.objects
            .select_related(
                "variant",
                "variant__product",
                "option_value",
                "option_value__option",
            )
            .filter(variant_id=variant.pk)
            .order_by(
                "option_value__option__sort_order",
                "option_value__option__name",
                "option_value__sort_order",
                "option_value__name",
            )
        )

    def perform_create(self, serializer):
        """
        Assign the option value to the vendor-owned variant.
        """
        variant = self.get_variant()

        if variant is None:
            raise NotFound("Product variant not found.")

        serializer.save(variant=variant)

    def get_serializer_context(self):
        """
        Provide the resolved variant for serializer validation.
        """
        context = super().get_serializer_context()
        variant = self.get_variant()

        if variant is not None:
            context["variant"] = variant

        return context
