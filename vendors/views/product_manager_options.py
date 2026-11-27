
from django.shortcuts import get_object_or_404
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
    generics.ListCreateAPIView,
):
    """
    List and create options for products in the manager's store.

    POST requires a product ID belonging to the manager's
    assigned store.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductOptionSerializer

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductOption.objects
            .filter(
                product__store_id=assignment.store_id, # type: ignore
                product__vendor_id=assignment.vendor_id, # type: ignore
            )
            .select_related(
                "product",
                "product__store",
                "product__vendor",
            )
            .prefetch_related("values")
            .order_by("sort_order", "created_at")
        )

    def get_serializer(self, *args, **kwargs):
        if self.request.method == "POST" and "data" in kwargs:
            data = kwargs["data"]

            if hasattr(data, "copy"):
                data = data.copy()
            else:
                data = dict(data)

            product_id = data.get("product")

            if product_id:
                product = get_object_or_404(
                    self.get_manager_queryset(),
                    pk=product_id,
                )
                data["product"] = str(product.pk)

            kwargs["data"] = data

        return super().get_serializer(*args, **kwargs)


class StoreManagerProductOptionDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveUpdateDestroyAPIView,
):
    """
    Retrieve, update, or delete an option belonging to a product
    in the manager's assigned store.

    The parent product cannot be changed.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductOptionSerializer

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductOption.objects
            .filter(
                product__store_id=assignment.store_id, # type: ignore
                product__vendor_id=assignment.vendor_id, # type: ignore
            )
            .select_related(
                "product",
                "product__store",
                "product__vendor",
            )
            .prefetch_related("values")
        )

    def get_serializer(self, *args, **kwargs):
        if self.request.method in ("PUT", "PATCH") and "data" in kwargs:
            data = kwargs["data"]

            if hasattr(data, "copy"):
                data = data.copy()
            else:
                data = dict(data)

            data.pop("product", None)

            kwargs["data"] = data

        return super().get_serializer(*args, **kwargs)


class StoreManagerProductOptionValueListCreateView(
    StoreManagerAccessMixin,
    generics.ListCreateAPIView,
):
    """
    List and create values for options belonging to products
    in the manager's assigned store.

    POST requires an option ID belonging to that store.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductOptionValueSerializer

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductOptionValue.objects
            .filter(
                option__product__store_id=assignment.store_id, # type: ignore
                option__product__vendor_id=assignment.vendor_id, # type: ignore
            )
            .select_related(
                "option",
                "option__product",
                "option__product__store",
                "option__product__vendor",
            )
            .order_by("sort_order", "created_at")
        )

    def get_serializer(self, *args, **kwargs):
        if self.request.method == "POST" and "data" in kwargs:
            data = kwargs["data"]

            if hasattr(data, "copy"):
                data = data.copy()
            else:
                data = dict(data)

            option_id = data.get("option")

            if option_id:
                assignment = self.get_manager_assignment()

                option = get_object_or_404(
                    ProductOption.objects.filter(
                        product__store_id=assignment.store_id, # type: ignore
                        product__vendor_id=assignment.vendor_id, # type: ignore
                    ),
                    pk=option_id,
                )

                data["option"] = str(option.pk)

            kwargs["data"] = data

        return super().get_serializer(*args, **kwargs)


class StoreManagerProductOptionValueDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveUpdateDestroyAPIView,
):
    """
    Retrieve, update, or delete an option value belonging to
    an option in the manager's assigned store.

    The parent option cannot be changed.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = ProductOptionValueSerializer

    def get_queryset(self):
        assignment = self.get_manager_assignment()

        return (
            ProductOptionValue.objects
            .filter(
                option__product__store_id=assignment.store_id, # type: ignore
                option__product__vendor_id=assignment.vendor_id, # type: ignore
            )
            .select_related(
                "option",
                "option__product",
                "option__product__store",
                "option__product__vendor",
            )
        )

    def get_serializer(self, *args, **kwargs):
        if self.request.method in ("PUT", "PATCH") and "data" in kwargs:
            data = kwargs["data"]

            if hasattr(data, "copy"):
                data = data.copy()
            else:
                data = dict(data)

            data.pop("option", None)

            kwargs["data"] = data

        return super().get_serializer(*args, **kwargs)
