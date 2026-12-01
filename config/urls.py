from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
)


urlpatterns = [

    # ============================================================
    # Admin
    # ============================================================

    path("admin/", admin.site.urls),

    path(
        "administration/",
        include("administration.urls"),
    ),

    # ============================================================
    # API Schema + Docs
    # ============================================================

    path(
        "schema/",
        SpectacularAPIView.as_view(),
        name="schema",
    ),

    path(
        "docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),

    # ============================================================
    # Apps
    # ============================================================

    path("accounts/", include("accounts.urls")),
    path("wallet/", include("wallet.urls")),
    path("notifications/", include("notifications.urls")),

    # ============================================================
    # Vendors
    # ============================================================
    #
    # All vendor-owned API routes are mounted under
    # "vendors/" via the package at vendors/urls/__init__.py.
    #
    # Public product catalogue: /vendors/public/products/
    # Vendor product CRUD:      /vendors/products/
    # Vendor fulfillments:      /vendors/fulfillments/
    #
    path("vendors/", include("vendors.urls")),

    # ------------------------------------------------------------
    # Public category endpoints (Decision A2)
    # ------------------------------------------------------------
    #
    # Category routes remain at the root because existing
    # clients reference them without the "vendors/" prefix.
    #
    path("", include("vendors.urls.product_category")),

    # ============================================================
    # Dispatch (offers, assignments, dispatch triggers)
    # ============================================================
    #
    # Offers:              /dispatch/offers/
    # Rider offer response: /dispatch/offers/<uuid>/respond/
    # Assignments:         /dispatch/assignments/
    # Assignment progress: /dispatch/assignments/<uuid>/<action>/
    # Admin dispatch:      /dispatch/deliveries/<uuid>/dispatch/
    #
    path(
        "dispatch/",
        include("deliveries.dispatch.views.urls"),
    ),

    # ============================================================
    # Customers
    # ============================================================

    path("customers/", include("customers.urls")),

    # ============================================================
    # Locations
    # ============================================================

    path("locations/", include("common.urls")),

    # ============================================================
    # Orders
    # ============================================================

    path("orders/", include("order.urls")),

    # ============================================================
    # Admin order API
    # ============================================================

    path("admin/order/", include("order.admin_urls.fulfillment")),

    # ============================================================
    # Riders
    # ============================================================
    path("riders/", include("riders.urls")),

    # ============================================================
    # Paystack webhook: /webhooks/paystack/
    # ============================================================
    path("", include("checkout.urls")),
]