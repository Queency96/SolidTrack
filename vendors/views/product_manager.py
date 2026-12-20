
from django.db.models import Prefetch
from rest_framework import generics
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from vendors.models import Product, StoreManager
from vendors.serializers.product import (
    ProductListSerializer,
    ProductSerializer,
)


class StoreManagerAccessMixin:
    """
    Resolve and validate the authenticated user's active store
    manager assignment.

    Every product queryset is restricted to that assignment's
    store and vendor.
    """

    def get_manager_assignment(self):
        user = self.request.user  # type: ignore

        if not user.is_authenticated:
            raise PermissionDenied(
                "Authentication is required."
            )

        if user.role != user.Roles.STORE_MANAGER:
            raise PermissionDenied(
                "Only Store Managers can access this endpoint."
            )

        assignment = (
            StoreManager.objects
            .select_related(
                "vendor",
                "store",
                "user",
            )
            .filter(
                user=user,
                status=StoreManager.Status.ACTIVE,
                store__is_active=True,
                vendor__verification_status="APPROVED",
            )
            .first()
        )

        if assignment is None or not assignment.is_active:
            raise PermissionDenied(
                "You do not have an active Store Manager assignment."
            )

        if assignment.store.vendor_id != assignment.vendor_id:  # type: ignore
            raise PermissionDenied(
                "Your store assignment is invalid."
            )

        return assignment

    def get_manager_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            Product.objects
            .filter(
                store_id=assignment.store_id,  # type: ignore
                vendor_id=assignment.vendor_id,  # type: ignore
            )
            .select_related(
                "vendor",
                "store",
                "category",
            )
            .prefetch_related(
                "images",
                "options__values",
                "variants__option_values",
                "variants__images",
            )
        )

    def get_serializer_context(self):
        context = super().get_serializer_context()  # type: ignore

        assignment = self.get_manager_assignment()

        context["_vendor"] = assignment.vendor
        context["_store_manager_assignment"] = assignment

        return context


class StoreManagerProductListCreateView(
    StoreManagerAccessMixin,
    generics.ListAPIView,
):
    """
    Read-only product listing for the authenticated Store Manager's
    assigned store.

    Product creation and configuration are reserved for Vendors.
    Inventory changes use dedicated inventory endpoints.
    """

    permission_classes = [
        IsAuthenticated,
    ]

    serializer_class = ProductListSerializer

    def get_queryset(self):
        return self.get_manager_queryset()


class StoreManagerProductDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveAPIView,
):
    """
    Read-only product detail for the authenticated Store Manager's
    assigned store.

    Store Managers cannot update product configuration or archive
    products through this endpoint.
    Inventory changes use dedicated inventory endpoints.
    """

    permission_classes = [
        IsAuthenticated,
    ]

    serializer_class = ProductSerializer

    def get_queryset(self):
        return self.get_manager_queryset()

