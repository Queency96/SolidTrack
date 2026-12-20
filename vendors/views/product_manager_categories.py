
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from vendors.models import CategoryOption, ProductCategory
from vendors.serializers.category_option import (
    CategoryOptionSimpleSerializer,
)
from vendors.serializers.product_category import (
    PublicProductCategorySerializer,
)
from vendors.views.product_category import (
    attach_root_category_ids,
    get_public_category_queryset,
)
from vendors.views.product_manager import StoreManagerAccessMixin


class StoreManagerCategoryListView(
    StoreManagerAccessMixin,
    generics.ListAPIView,
):
    """
    List active platform product categories.

    Store managers can view categories but cannot create,
    update, or delete them.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = PublicProductCategorySerializer

    def get_queryset(self):
        return get_public_category_queryset()

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        categories = list(queryset)

        attach_root_category_ids(categories)

        serializer = self.get_serializer(
            categories,
            many=True,
        )

        return Response(serializer.data)


class StoreManagerCategoryDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveAPIView,
):
    """
    Retrieve an active category by slug.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = PublicProductCategorySerializer
    lookup_field = "slug"

    def get_queryset(self):
        return get_public_category_queryset()

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()

        attach_root_category_ids([instance])

        serializer = self.get_serializer(instance)

        return Response(serializer.data)


class StoreManagerCategoryOptionsView(
    StoreManagerAccessMixin,
    APIView,
):
    """
    Retrieve active category options.

    Only authenticated Store Managers with an active assignment
    can access active categories and category options.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, category_slug):
        self.get_manager_assignment()

        category = get_object_or_404(
            ProductCategory.objects.filter(is_active=True),
            slug=category_slug,
        )

        category_options = (
            CategoryOption.objects
            .filter(
                category_id=category.pk,  # type: ignore
                is_active=True,
            )
            .only(
                "id",
                "name",
                "slug",
                "sort_order",
            )
            .order_by(
                "sort_order",
                "name",
            )
        )

        serializer = CategoryOptionSimpleSerializer(
            category_options,
            many=True,
        )

        return Response(
            {
                "category": {
                    "id": str(category.id),
                    "name": category.name,
                    "slug": category.slug,
                },
                "options": serializer.data,
                "count": len(serializer.data),
            }
        )