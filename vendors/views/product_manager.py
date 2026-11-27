
from django.db.models import Prefetch
from rest_framework import generics
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from vendors.models import (
    Product,
    ProductImage,
    ProductVariant,
    StoreManager,
)
from vendors.serializers.product import (
    ProductCreateSerializer,
    ProductListSerializer,
    ProductSerializer,
    ProductUpdateSerializer,
)


class StoreManagerAccessMixin:
    """
    Resolve and validate the authenticated user's active store
    manager assignment.

    Every product queryset is restricted to that assignment's
    store and vendor.
    """

    def get_manager_assignment(self):
        user = self.request.user # type: ignore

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

        if assignment.store.vendor_id != assignment.vendor_id: # type: ignore
            raise PermissionDenied(
                "Your store assignment is invalid."
            )

        return assignment

    def get_manager_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            Product.objects
            .filter(
                store_id=assignment.store_id, # type: ignore
                vendor_id=assignment.vendor_id, # type: ignore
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
        context = super().get_serializer_context() # type: ignore

        assignment = self.get_manager_assignment()

        context["_vendor"] = assignment.vendor
        context["_store_manager_assignment"] = assignment

        return context


class StoreManagerProductListCreateView(
    StoreManagerAccessMixin,
    generics.ListCreateAPIView,
):
    """
    List and create products for the authenticated Store Manager's
    assigned store.
    """

    permission_classes = [
        IsAuthenticated,
    ]

    def get_queryset(self):
        return self.get_manager_queryset()

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ProductCreateSerializer

        return ProductListSerializer

    def get_serializer(self, *args, **kwargs):
        """
        Force product creation into the manager's assigned store.

        A Store Manager cannot select or substitute another store.
        """

        if self.request.method == "POST" and "data" in kwargs:
            assignment = self.get_manager_assignment()

            data = kwargs["data"]

            if hasattr(data, "copy"):
                data = data.copy()
            else:
                data = dict(data)

            data["store"] = str(assignment.store_id) # type: ignore

            kwargs["data"] = data

        return super().get_serializer(*args, **kwargs)


class StoreManagerProductDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveUpdateDestroyAPIView,
):
    """
    Retrieve, update, or archive a product belonging to the
    authenticated Store Manager's assigned store.

    Store ownership cannot be changed through this endpoint.
    """

    permission_classes = [
        IsAuthenticated,
    ]

    def get_queryset(self):
        return self.get_manager_queryset()

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return ProductUpdateSerializer

        return ProductSerializer

    def get_serializer(self, *args, **kwargs):
        """
        Prevent store reassignment during product updates.
        """

        if self.request.method in ("PUT", "PATCH") and "data" in kwargs:
            data = kwargs["data"]

            if hasattr(data, "copy"):
                data = data.copy()
            else:
                data = dict(data)

            data.pop("store", None)
            data.pop("vendor", None)

            kwargs["data"] = data

        return super().get_serializer(*args, **kwargs)

    def perform_destroy(self, instance):
        """
        Archive instead of permanently deleting product records.

        Existing images, variants, options, and historical references
        are preserved.
        """

        instance.is_active = False
        instance.is_published = False

        instance.save(
            update_fields=[
                "is_active",
                "is_published",
                "updated_at",
            ]
        )
