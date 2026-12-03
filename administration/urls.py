from django.urls import path

from .views import (
    AdministrationDashboardView,
    AdminUserListView,
    AdminUserDetailView,
    AdminUserStatusView,
    AdminUserRoleView,
    AdminVendorListView,
    AdminVendorDetailView,
    AdminVendorVerificationView,
    AdminRiderListView,
    AdminRiderDetailView,
    AdminRiderVerificationView,
    AdminDeliveryListView,
    AdminDeliveryDetailView,
)

app_name = "administration"

urlpatterns = [
    # Dashboard
    path("dashboard/", AdministrationDashboardView.as_view(), name="dashboard"),

    # User management
    path("users/", AdminUserListView.as_view(), name="users"),
    path("users/<uuid:user_id>/", AdminUserDetailView.as_view(), name="user-detail"),
    path("users/<uuid:user_id>/status/", AdminUserStatusView.as_view(), name="user-status"),
    path("users/<uuid:user_id>/role/", AdminUserRoleView.as_view(), name="user-role"),

    # Vendor management
    path("vendors/", AdminVendorListView.as_view(), name="vendors"),
    path("vendors/<uuid:vendor_id>/", AdminVendorDetailView.as_view(), name="vendor-detail"),
    path("vendors/<uuid:vendor_id>/verification/", AdminVendorVerificationView.as_view(), name="vendor-verification"),

    # Rider management
    path("riders/", AdminRiderListView.as_view(), name="riders"),
    path("riders/<uuid:rider_id>/", AdminRiderDetailView.as_view(), name="rider-detail"),
    path("riders/<uuid:rider_id>/verification/", AdminRiderVerificationView.as_view(), name="rider-verification"),

    # Delivery management
    path("deliveries/", AdminDeliveryListView.as_view(), name="deliveries"),
    path("deliveries/<uuid:delivery_id>/", AdminDeliveryDetailView.as_view(), name="delivery-detail"),
]