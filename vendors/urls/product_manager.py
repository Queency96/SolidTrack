
from django.urls import path

from vendors.views.product_manager import (
    StoreManagerProductDetailView,
    StoreManagerProductListCreateView,
)
from vendors.views.product_manager_store import (
    StoreManagerStoreDetailView,
)
from vendors.views.product_manager_images import (
    StoreManagerProductImageDetailView,
    StoreManagerProductImageListCreateView,
)
from vendors.views.product_manager_variants import (
    StoreManagerProductVariantDetailView,
    StoreManagerProductVariantListCreateView,
)
from vendors.views.product_manager_variant_images import (
    StoreManagerProductVariantImageDetailView,
    StoreManagerProductVariantImageListCreateView,
)
from vendors.views.product_manager_options import (
    StoreManagerProductOptionListCreateView,
    StoreManagerProductOptionDetailView,
    StoreManagerProductOptionValueListCreateView,
    StoreManagerProductOptionValueDetailView,
)
from vendors.views.product_manager_variant_option_values import (
    StoreManagerProductVariantOptionValueDetailView,
    StoreManagerProductVariantOptionValueListCreateView,
)
from vendors.views.product_manager_categories import (
    StoreManagerCategoryListView,
    StoreManagerCategoryDetailView,
    StoreManagerCategoryOptionsView,
)
from vendors.views.product_manager_inventory import (
    StoreManagerProductInventoryView,
    StoreManagerVariantInventoryView,
)



app_name = "store-manager-products"


urlpatterns = [
    # ============================================================
    # ASSIGNED STORE DETAILS
    # GET /api/vendors/manager/store/
    # ============================================================

    path(
        "store/",
        StoreManagerStoreDetailView.as_view(),
        name="store-detail",
    ),

    # ============================================================
    # PRODUCT MANAGEMENT
    # ============================================================

    path(
        "products/",
        StoreManagerProductListCreateView.as_view(),
        name="product-list-create",
    ),

    path(
        "products/<uuid:pk>/",
        StoreManagerProductDetailView.as_view(),
        name="product-detail",
    ),

    # ============================================================
    # PRODUCT IMAGES
    # ============================================================

    path(
        "products/<uuid:product_id>/images/",
        StoreManagerProductImageListCreateView.as_view(),
        name="product-image-list-create",
    ),

    path(
        "products/<uuid:product_id>/images/<uuid:pk>/",
        StoreManagerProductImageDetailView.as_view(),
        name="product-image-detail",
    ),

    # ============================================================
    # PRODUCT VARIANTS
    # ============================================================

    path(
        "products/<uuid:product_id>/variants/",
        StoreManagerProductVariantListCreateView.as_view(),
        name="product-variant-list-create",
    ),

    path(
        "products/<uuid:product_id>/variants/<uuid:pk>/",
        StoreManagerProductVariantDetailView.as_view(),
        name="product-variant-detail",
    ),

    # ============================================================
    # VARIANT IMAGES
    # ============================================================

    path(
        "products/<uuid:product_id>/variants/<uuid:variant_id>/images/",
        StoreManagerProductVariantImageListCreateView.as_view(),
        name="product-variant-image-list-create",
    ),

    path(
        "products/<uuid:product_id>/variants/<uuid:variant_id>/images/<uuid:pk>/",
        StoreManagerProductVariantImageDetailView.as_view(),
        name="product-variant-image-detail",
    ),

    # ============================================================
    # PRODUCT OPTIONS
    # ============================================================

    path(
        "options/",
        StoreManagerProductOptionListCreateView.as_view(),
        name="product-option-list-create",
    ),

    path(
        "options/<uuid:pk>/",
        StoreManagerProductOptionDetailView.as_view(),
        name="product-option-detail",
    ),

    # ============================================================
    # PRODUCT OPTION VALUES
    # ============================================================

    path(
        "option-values/",
        StoreManagerProductOptionValueListCreateView.as_view(),
        name="product-option-value-list-create",
    ),

    path(
        "option-values/<uuid:pk>/",
        StoreManagerProductOptionValueDetailView.as_view(),
        name="product-option-value-detail",
    ),

    # ============================================================
    # VARIANT OPTION VALUES
    # ============================================================

    path(
        "products/<uuid:product_id>/variants/<uuid:variant_id>/option-values/",
        StoreManagerProductVariantOptionValueListCreateView.as_view(),
        name="product-variant-option-value-list-create",
    ),

    path(
        "products/<uuid:product_id>/variants/<uuid:variant_id>/option-values/<uuid:pk>/",
        StoreManagerProductVariantOptionValueDetailView.as_view(),
        name="product-variant-option-value-detail",
    ),

    # ============================================================
    # PRODUCT CATEGORIES
    # ============================================================

    path(
        "categories/",
        StoreManagerCategoryListView.as_view(),
        name="category-list",
    ),

    path(
        "categories/<slug:slug>/",
        StoreManagerCategoryDetailView.as_view(),
        name="category-detail",
    ),

    path(
        "categories/<slug:category_slug>/options/",
        StoreManagerCategoryOptionsView.as_view(),
        name="category-options",
    ),


    # ============================================================
    # PRODUCT INVENTORY
    # ============================================================

    path(
        "products/<uuid:product_id>/inventory/",
        StoreManagerProductInventoryView.as_view(),
        name="product-inventory",
    ),

    path(
        "products/<uuid:product_id>/variants/<uuid:variant_id>/inventory/",
        StoreManagerVariantInventoryView.as_view(),
        name="product-variant-inventory",
    ),
]
