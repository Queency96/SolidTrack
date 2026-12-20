
from django.urls import include, path


urlpatterns = [

    # ============================================================
    # PUBLIC PRODUCT API
    # ============================================================

    path(
        "public/products/",
        include("vendors.urls.product_public"),
    ),

    # ============================================================
    # STORE MANAGER PRODUCT API
    # ============================================================

    path(
        "manager/",
        include("vendors.urls.product_manager"),
    ),

    # ============================================================
    # VENDOR DASHBOARD API
    # ============================================================

    path(
        "dashboard/",
        include("vendors.urls.dashboard"),
    ),

    # ============================================================
    # VENDOR PRODUCT API
    # ============================================================

    path(
        "products/",
        include("vendors.urls.product"),
    ),

    # ============================================================
    # VENDOR FULFILLMENTS
    # ============================================================

    path(
        "fulfillments/",
        include("vendors.urls.fulfillments"),
    ),

    # ============================================================
    # VENDOR PROFILE API
    # ============================================================

    path(
        "profiles/",
        include("vendors.urls.vendors_profile"),
    ),
]
