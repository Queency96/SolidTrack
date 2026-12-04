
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
    AdminPaymentListView,
    AdminPaymentDetailView,
)

from promotions.views import (
    AdminCouponListCreateView,
    AdminCouponDetailView,
    AdminCouponRedemptionListView,
    AdminCouponRedemptionDetailView,
)

app_name = "administration"

urlpatterns = [
    path("dashboard/", AdministrationDashboardView.as_view(), name="dashboard"),

    # Users
    path("users/", AdminUserListView.as_view(), name="users"),
    path("users/<uuid:user_id>/", AdminUserDetailView.as_view(), name="user-detail"),
    path("users/<uuid:user_id>/status/", AdminUserStatusView.as_view(), name="user-status"),
    path("users/<uuid:user_id>/role/", AdminUserRoleView.as_view(), name="user-role"),

    # Vendors
    path("vendors/", AdminVendorListView.as_view(), name="vendors"),
    path("vendors/<uuid:vendor_id>/", AdminVendorDetailView.as_view(), name="vendor-detail"),
    path("vendors/<uuid:vendor_id>/verification/", AdminVendorVerificationView.as_view(), name="vendor-verification"),

    # Riders
    path("riders/", AdminRiderListView.as_view(), name="riders"),
    path("riders/<uuid:rider_id>/", AdminRiderDetailView.as_view(), name="rider-detail"),
    path("riders/<uuid:rider_id>/verification/", AdminRiderVerificationView.as_view(), name="rider-verification"),

    # Deliveries
    path("deliveries/", AdminDeliveryListView.as_view(), name="deliveries"),
    path("deliveries/<uuid:delivery_id>/", AdminDeliveryDetailView.as_view(), name="delivery-detail"),

    # Payments
    path("payments/", AdminPaymentListView.as_view(), name="payments"),
    path("payments/<uuid:payment_id>/", AdminPaymentDetailView.as_view(), name="payment-detail"),

    # Coupons and discounts
    path("coupons/", AdminCouponListCreateView.as_view(), name="coupons"),
    path("coupons/<int:coupon_id>/", AdminCouponDetailView.as_view(), name="coupon-detail"),

    # Coupon redemption reports
    path("coupon-redemptions/", AdminCouponRedemptionListView.as_view(), name="coupon-redemptions"),
    path("coupon-redemptions/<int:redemption_id>/", AdminCouponRedemptionDetailView.as_view(), name="coupon-redemption-detail"),
]
