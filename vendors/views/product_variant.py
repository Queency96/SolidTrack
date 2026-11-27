
from django.db import transaction

from rest_framework import generics
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated

from vendors.models import Product, ProductVariant

from vendors.serializers.product_variant import (
    ProductVariantSerializer,
    ProductVariantCreateSerializer,
    ProductVariantUpdateSerializer,
)


class ProductVariantListCreateView(generics.ListCreateAPIView):
    """
    List and create variants belonging to the authenticated
    vendor's product.
    """

    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ProductVariantCreateSerializer

        return ProductVariantSerializer

    def get_product(self):
        return Product.objects.filter(
            pk=self.kwargs["product_id"],
            vendor__user=self.request.user,
        ).first()

    def get_queryset(self):
        product = self.get_product()

        if product is None:
            return ProductVariant.objects.none()

        return (
            ProductVariant.objects
            .filter(product=product)
            .prefetch_related(
                "option_values",
                "option_values__option",
                "images",
            )
        )

    @transaction.atomic
    def perform_create(self, serializer):
        product = self.get_product()

        if product is None:
            raise NotFound("Product not found.")

        variant = serializer.save(product=product)

        if variant.is_default:
            ProductVariant.objects.filter(
                product=product,
                is_default=True, # type: ignore
            ).exclude(
                pk=variant.pk,
            ).update(
                is_default=False,
            )

        if not ProductVariant.objects.filter(
            product=product,
            is_default=True, # type: ignore
        ).exists():
            variant.is_default = True
            variant.save(
                update_fields=[
                    "is_default",
                    "updated_at",
                ]
            )


class ProductVariantDetailView(
    generics.RetrieveUpdateDestroyAPIView
):
    """
    Retrieve, update and delete variants belonging to the
    authenticated vendor's product.

    Vendor create/update serializers expose the internal
    low-stock threshold setting.
    """

    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return ProductVariantUpdateSerializer

        return ProductVariantSerializer

    def get_queryset(self):
        return (
            ProductVariant.objects
            .filter(
                product__vendor__user=self.request.user,
                product_id=self.kwargs["product_id"],
            )
            .prefetch_related(
                "option_values",
                "option_values__option",
                "images",
            )
        )

    @transaction.atomic
    def perform_update(self, serializer):
        variant = self.get_object()

        requested_default = serializer.validated_data.get(
            "is_default",
            variant.is_default,
        )

        variant = serializer.save()

        if requested_default:
            ProductVariant.objects.filter(
                product=variant.product,
                is_default=True,
            ).exclude(
                pk=variant.pk,
            ).update(
                is_default=False,
            )

        elif not ProductVariant.objects.filter(
            product=variant.product,
            is_default=True,
        ).exists():
            variant.is_default = True
            variant.save(
                update_fields=[
                    "is_default",
                    "updated_at",
                ]
            )

    @transaction.atomic
    def perform_destroy(self, instance):
        product = instance.product
        was_default = instance.is_default

        instance.delete()

        if was_default:
            replacement = (
                ProductVariant.objects
                .filter(product=product)
                .order_by("created_at", "id")
                .first()
            )

            if replacement:
                replacement.is_default = True
                replacement.save(
                    update_fields=[
                        "is_default",
                        "updated_at",
                    ]
                )
