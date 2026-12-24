from django.db import transaction
from django.db.models import Prefetch

from rest_framework import generics
from rest_framework.exceptions import NotFound

from accounts.permissions import IsApprovedVendor
from vendors.models import (
    Product,
    ProductVariant,
    ProductVariantImage,
)

from vendors.serializers.product_variant import (
    ProductVariantSerializer,
    ProductVariantCreateSerializer,
    ProductVariantUpdateSerializer,
)


class ProductVariantListCreateView(generics.ListCreateAPIView):
    """
    List and create variants belonging to the authenticated
    approved vendor's product.
    """

    permission_classes = [IsApprovedVendor]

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

        variant_option_link_model = (
            ProductVariant._meta
            .get_field("variant_option_values")
            .related_model
        )

        option_links = (
            variant_option_link_model.objects
            .select_related(
                "option_value",
                "option_value__option",
            )
        )

        active_images = (
            ProductVariantImage.objects
            .filter(is_active=True)
            .order_by(
                "-is_primary",
                "display_order",
                "created_at",
            )
        )

        return (
            ProductVariant.objects
            .filter(product=product)
            .prefetch_related(
                Prefetch(
                    "variant_option_values",
                    queryset=option_links,
                    to_attr="_prefetched_variant_option_links",
                ),
                Prefetch(
                    "images",
                    queryset=active_images,
                    to_attr="_prefetched_variant_images",
                ),
            )
        )

    @transaction.atomic
    def perform_create(self, serializer):
        product = self.get_product()

        if product is None:
            raise NotFound("Product not found.")

        requested_default = serializer.validated_data.get(
            "is_default",
            False,
        )

        # Clear the existing default before saving the new variant.
        # This is required by unique_default_variant_per_product.
        if requested_default:
            ProductVariant.objects.filter(
                product=product,
                is_default=True,
            ).update(is_default=False)

        variant = serializer.save(product=product)

        # Ensure every product with variants has a default.
        if not ProductVariant.objects.filter(
            product=product,
            is_default=True,
        ).exists():
            variant.is_default = True
            variant.save(update_fields=["is_default", "updated_at"])

class ProductVariantDetailView(
    generics.RetrieveUpdateDestroyAPIView
):
    """
    Retrieve, update and delete variants belonging to the
    authenticated approved vendor's product.

    Vendor create/update serializers expose the internal
    low-stock threshold setting.
    """

    permission_classes = [IsApprovedVendor]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return ProductVariantUpdateSerializer

        return ProductVariantSerializer

    def get_queryset(self):
        variant_option_link_model = (
            ProductVariant._meta
            .get_field("variant_option_values")
            .related_model
        )

        option_links = (
            variant_option_link_model.objects
            .select_related(
                "option_value",
                "option_value__option",
            )
        )

        active_images = (
            ProductVariantImage.objects
            .filter(is_active=True)
            .order_by(
                "-is_primary",
                "display_order",
                "created_at",
            )
        )

        return (
            ProductVariant.objects
            .filter(
                product__vendor__user=self.request.user,
                product_id=self.kwargs["product_id"],
            )
            .prefetch_related(
                Prefetch(
                    "variant_option_values",
                    queryset=option_links,
                    to_attr="_prefetched_variant_option_links",
                ),
                Prefetch(
                    "images",
                    queryset=active_images,
                    to_attr="_prefetched_variant_images",
                ),
            )
        )

    @transaction.atomic
    def perform_update(self, serializer):
        variant = self.get_object()

        requested_default = serializer.validated_data.get(
            "is_default",
            variant.is_default,
        )

        # Clear other defaults before saving this variant as default.
        if requested_default:
            ProductVariant.objects.filter(
                product=variant.product,
                is_default=True,
            ).exclude(
                pk=variant.pk,
            ).update(is_default=False)

        variant = serializer.save()

        # If the updated variant is not default and no other default
        # exists, restore the default invariant.
        if not ProductVariant.objects.filter(
            product=variant.product,
            is_default=True,
        ).exists():
            variant.is_default = True
            variant.save(update_fields=["is_default", "updated_at"])
            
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
