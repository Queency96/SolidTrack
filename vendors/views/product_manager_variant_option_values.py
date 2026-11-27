
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated

from vendors.models import (
    ProductVariant,
    ProductVariantOptionValue,
)
from vendors.serializers.product_variant_option_value import (
    ProductVariantOptionValueSerializer,
)
from vendors.views.product_manager import StoreManagerAccessMixin


class StoreManagerProductVariantOptionValueListCreateView(
    StoreManagerAccessMixin,
    generics.ListCreateAPIView,
):
    """
    List and assign option values to a variant in the manager's
    assigned store.

    The variant is resolved from the URL and cannot be supplied
    or changed by the client.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductVariantOptionValueSerializer
    queryset = ProductVariantOptionValue.objects.none()

    def get_variant(self):
        if not hasattr(self, "_manager_variant"):
            product_id = self.kwargs.get("product_id")
            variant_id = self.kwargs.get("variant_id")

            if not product_id or not variant_id:
                self._manager_variant = None
            else:
                self._manager_variant = (
                    ProductVariant.objects
                    .select_related(
                        "product",
                        "product__store",
                        "product__vendor",
                    )
                    .filter(
                        pk=variant_id,
                        product_id=product_id,
                        product__in=self.get_manager_queryset(), # type: ignore
                    )
                    .first()
                )

        return self._manager_variant

    def get_queryset(self):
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
            .filter(
                variant_id=variant.pk,
            )
            .order_by(
                "option_value__option__sort_order",
                "option_value__option__name",
                "option_value__sort_order",
                "option_value__name",
            )
        )

    def get_serializer_context(self):
        context = super().get_serializer_context()

        variant = self.get_variant()

        if variant is not None:
            context["variant"] = variant

        return context

    def perform_create(self, serializer):
        variant = self.get_variant()

        if variant is None:
            raise NotFound("Product variant not found.")

        serializer.save(variant=variant)


class StoreManagerProductVariantOptionValueDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveDestroyAPIView,
):
    """
    Retrieve or remove an option-value assignment from a variant
    in the manager's assigned store.

    Deletion removes only the assignment relationship. It does
    not delete the option, option value, variant, or product.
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
