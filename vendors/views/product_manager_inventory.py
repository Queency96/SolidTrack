
from django.db import transaction
from rest_framework import generics
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated

from vendors.models import ProductVariant
from vendors.serializers.product_manager_inventory import (
    StoreManagerProductInventorySerializer,
    StoreManagerVariantInventorySerializer,
)
from vendors.views.product_manager import StoreManagerAccessMixin


class StoreManagerProductInventoryView(
    StoreManagerAccessMixin,
    generics.RetrieveUpdateAPIView,
):
    """
    Retrieve or update inventory for a product belonging to the
    authenticated Store Manager's assigned store.

    Only stock_quantity, track_inventory, and
    low_stock_threshold can be changed.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = StoreManagerProductInventorySerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return self.get_manager_queryset()

    def get_object(self):
        product = self.get_queryset().filter(
            pk=self.kwargs["product_id"],
        ).first()

        if product is None:
            raise NotFound("Product not found.")

        self.check_object_permissions(self.request, product)

        return product

    @transaction.atomic
    def perform_update(self, serializer):
        serializer.save(
            update_fields=[
                "stock_quantity",
                "track_inventory",
                "low_stock_threshold",
                "updated_at",
            ]
        )


class StoreManagerVariantInventoryView(
    StoreManagerAccessMixin,
    generics.RetrieveUpdateAPIView,
):
    """
    Retrieve or update inventory for a variant belonging to a
    product in the authenticated Store Manager's assigned store.

    Only stock_quantity, track_inventory, and
    low_stock_threshold can be changed.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = StoreManagerVariantInventorySerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return (
            ProductVariant.objects
            .filter(
                product__in=self.get_manager_queryset(), # type: ignore
                product_id=self.kwargs["product_id"],
                pk=self.kwargs["variant_id"],
            )
            .select_related("product")
            .prefetch_related(
                "option_values",
                "option_values__option",
                "images",
            )
        )

    def get_object(self):
        variant = self.get_queryset().first()

        if variant is None:
            raise NotFound("Product variant not found.")

        self.check_object_permissions(self.request, variant)

        return variant

    @transaction.atomic
    def perform_update(self, serializer):
        serializer.save(
            update_fields=[
                "stock_quantity",
                "track_inventory",
                "low_stock_threshold",
                "updated_at",
            ]
        )
