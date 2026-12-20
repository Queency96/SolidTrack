
from uuid import UUID

from django.db.models import (
    Case,
    CharField,
    Exists,
    F,
    OuterRef,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404

from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsApprovedVendor
from common.pagination import StandardPageNumberPagination

from vendors.models import (
    Product,
    ProductVariant,
    VendorProfile,
)
from vendors.serializers.dashboard_inventory import (
    VendorDashboardInventorySerializer,
)


class VendorDashboardInventoryView(generics.ListAPIView):
    """
    Read-only inventory overview for an approved vendor.

    Combines tracked standalone products and tracked variants
    into one database-level UNION ALL queryset.

    Query parameters:
        store_id: Filter inventory by store UUID.
        stock_status: OUT_OF_STOCK, LOW_STOCK, or HEALTHY.
        page: Page number.
        page_size: Number of results per page (maximum 100).
    """

    permission_classes = [
        IsAuthenticated,
        IsApprovedVendor,
    ]

    serializer_class = VendorDashboardInventorySerializer
    pagination_class = StandardPageNumberPagination

    STOCK_STATUSES = {
        "OUT_OF_STOCK",
        "LOW_STOCK",
        "HEALTHY",
    }

    def get_vendor(self):
        return get_object_or_404(
            VendorProfile,
            user=self.request.user,
        )

    def get_store_filter(self):
        store_id = self.request.query_params.get("store_id")

        if not store_id:
            return None

        try:
            return UUID(store_id)
        except (ValueError, TypeError, AttributeError):
            raise ValidationError({
                "store_id": "A valid store UUID is required."
            })

    def get_stock_status_filter(self):
        status = self.request.query_params.get("stock_status")

        if not status:
            return None

        status = status.strip().upper()

        if status not in self.STOCK_STATUSES:
            raise ValidationError({
                "stock_status": (
                    "Choose OUT_OF_STOCK, LOW_STOCK, or HEALTHY."
                )
            })

        return status

    @staticmethod
    def apply_stock_status(queryset, status):
        if status == "OUT_OF_STOCK":
            return queryset.filter(
                stock_quantity__lte=0,
            )

        if status == "LOW_STOCK":
            return queryset.filter(
                stock_quantity__gt=0,
                stock_quantity__lte=F("effective_threshold"),
            )

        if status == "HEALTHY":
            return queryset.filter(
                stock_quantity__gt=F("effective_threshold"),
            )

        return queryset

    @staticmethod
    def annotate_stock_status(queryset):
        queryset = queryset.annotate(
            effective_threshold=Coalesce(
                "low_stock_threshold",
                Value(Product.DEFAULT_LOW_STOCK_THRESHOLD),
            ),
        )

        return queryset.annotate(
            stock_status=Case(
                When(
                    stock_quantity__lte=0,
                    then=Value("OUT_OF_STOCK"),
                ),
                When(
                    stock_quantity__lte=F("effective_threshold"),
                    then=Value("LOW_STOCK"),
                ),
                default=Value("HEALTHY"),
                output_field=CharField(),
            ),
        )

    def get_queryset(self):
        vendor = self.get_vendor()

        store_id = self.get_store_filter()
        stock_status = self.get_stock_status_filter()

        # STANDALONE PRODUCT INVENTORY
        product_variants = ProductVariant.objects.filter(
            product_id=OuterRef("pk"),
        )

        products = (
            Product.objects
            .filter(
                vendor=vendor,
                track_inventory=True,
            )
            .annotate(
                has_variants=Exists(product_variants),
            )
            .filter(
                has_variants=False,
            )
        )

        if store_id is not None:
            products = products.filter(
                store_id=store_id,
            )

        products = self.annotate_stock_status(products)

        products = products.annotate(
            item_type=Value(
                "PRODUCT",
                output_field=CharField(),
            ),
            store_name=F("store__name"),
            product_id=F("pk"),
            product_name=F("name"),
            effective_low_stock_threshold=F(
                "effective_threshold",
            ),
        )

        products = self.apply_stock_status(
            products,
            stock_status,
        )

        product_inventory = products.values(
            "id",
            "item_type",
            "name",
            "sku",
            "store_id",
            "store_name",
            "product_id",
            "product_name",
            "stock_quantity",
            "effective_low_stock_threshold",
            "stock_status",
        ).annotate(
            low_stock_threshold=F(
                "effective_low_stock_threshold",
            ),
        ).values(
            "id",
            "item_type",
            "name",
            "sku",
            "store_id",
            "store_name",
            "product_id",
            "product_name",
            "stock_quantity",
            "low_stock_threshold",
            "stock_status",
        )

        # VARIANT INVENTORY
        variants = ProductVariant.objects.filter(
            product__vendor=vendor,
            track_inventory=True,
        )

        if store_id is not None:
            variants = variants.filter(
                product__store_id=store_id,
            )

        variants = self.annotate_stock_status(variants)

        variants = variants.annotate(
            item_type=Value(
                "VARIANT",
                output_field=CharField(),
            ),
            store_id=F("product__store_id"),
            store_name=F("product__store__name"),
            product_name=F("product__name"),
            effective_low_stock_threshold=F(
                "effective_threshold",
            ),
        )

        variants = self.apply_stock_status(
            variants,
            stock_status,
        )

        variant_inventory = variants.values(
            "id",
            "item_type",
            "name",
            "sku",
            "store_id",
            "store_name",
            "product_id",
            "product_name",
            "stock_quantity",
            "effective_low_stock_threshold",
            "stock_status",
        ).annotate(
            low_stock_threshold=F(
                "effective_low_stock_threshold",
            ),
        ).values(
            "id",
            "item_type",
            "name",
            "sku",
            "store_id",
            "store_name",
            "product_id",
            "product_name",
            "stock_quantity",
            "low_stock_threshold",
            "stock_status",
        )

        return (
            product_inventory
            .union(
                variant_inventory,
                all=True,
            )
            .order_by(
                "stock_status",
                "name",
                "id",
            )
        )

    def list(self, request, *args, **kwargs):
        response = super().list(
            request,
            *args,
            **kwargs,
        )

        return Response({
            "success": True,
            "data": response.data,
        })
