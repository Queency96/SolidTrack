
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from vendors.models import (
    ProductOption,
    ProductOptionValue,
)
from vendors.serializers.product_option import (
    ProductOptionSerializer,
    ProductOptionValueSerializer,
)
from vendors.views.product_manager import StoreManagerAccessMixin


class StoreManagerProductOptionListCreateView(
    StoreManagerAccessMixin,
    generics.ListAPIView,
):
    """
    Read-only listing of options belonging to products
    in the manager's assigned store.

    Option creation and configuration are reserved for Vendors.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductOptionSerializer

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductOption.objects
            .filter(
                product__store_id=assignment.store_id,
                product__vendor_id=assignment.vendor_id,
            )
            .select_related(
                "product",
                "product__store",
                "product__vendor",
            )
            .prefetch_related("values")
            .order_by("sort_order", "created_at")
        )


class StoreManagerProductOptionDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveAPIView,
):
    """
    Read-only option detail for products in the manager's
    assigned store.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductOptionSerializer

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductOption.objects
            .filter(
                product__store_id=assignment.store_id,
                product__vendor_id=assignment.vendor_id,
            )
            .select_related(
                "product",
                "product__store",
                "product__vendor",
            )
            .prefetch_related("values")
        )


class StoreManagerProductOptionValueListCreateView(
    StoreManagerAccessMixin,
    generics.ListAPIView,
):
    """
    Read-only listing of option values belonging to options
    in the manager's assigned store.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductOptionValueSerializer

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductOptionValue.objects
            .filter(
                option__product__store_id=assignment.store_id,
                option__product__vendor_id=assignment.vendor_id,
            )
            .select_related(
                "option",
                "option__product",
                "option__product__store",
                "option__product__vendor",
            )
            .order_by("sort_order", "created_at")
        )


class StoreManagerProductOptionValueDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveAPIView,
):
    """
    Read-only option value detail for options belonging
    to products in the manager's assigned store.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductOptionValueSerializer

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductOptionValue.objects
            .filter(
                option__product__store_id=assignment.store_id,
                option__product__vendor_id=assignment.vendor_id,
            )
            .select_related(
                "option",
                "option__product",
                "option__product__store",
                "option__product__vendor",
            )
        )
