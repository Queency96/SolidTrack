from django.urls import path

from .views import (
    RiderKYCSubmissionView,
    RiderLocationView,
    RiderOnlineStatusView,
    RiderProfileView,
)

from .dashboard_views import RiderDashboardView
from .history_views import RiderDeliveryHistoryView
from .proof_views import RiderDeliveryProofSubmissionView
from .emergency_views import RiderEmergencyAlertListCreateView
from .emergency_admin_views import RiderEmergencyAlertAdminActionView

from riders.withdrawal_views import (
    RiderBankAccountListCreateView,
    RiderWithdrawalListCreateView,
    RiderWithdrawalAdminActionView,
    RiderWithdrawalPayoutView,
)



app_name = "riders"

urlpatterns = [
    path(
        "profile/",
        RiderProfileView.as_view(),
        name="profile",
    ),
    path(
        "kyc/submit/",
        RiderKYCSubmissionView.as_view(),
        name="kyc-submit",
    ),
    path(
        "online-status/",
        RiderOnlineStatusView.as_view(),
        name="online-status",
    ),
    path(
        "location/",
        RiderLocationView.as_view(),
        name="location",
    ),
    path(
        "dashboard/",
        RiderDashboardView.as_view(),
        name="dashboard",
    ),

    # Optional status filtering:

    # /riders/delivery-history/?status=COMPLETED
    # /riders/delivery-history/?status=CANCELLED
    # /riders/delivery-history/?status=FAILED
    
    path(
        "delivery-history/",
        RiderDeliveryHistoryView.as_view(),
        name="delivery-history",
    ),
    path(
        "delivery-proof/",
        RiderDeliveryProofSubmissionView.as_view(),
        name="delivery-proof",
    ),
    path(
        "emergency/",
        RiderEmergencyAlertListCreateView.as_view(),
        name="emergency",
    ),

    # Administrator emergency alert actions
    path(
        "admin/emergency/<uuid:pk>/<str:action>/",
        RiderEmergencyAlertAdminActionView.as_view(),
        name="admin-emergency-action",
    ),

    # Rider bank beneficiaries and withdrawals
    path(
        "bank-accounts/",
        RiderBankAccountListCreateView.as_view(),
        name="rider-bank-accounts",
    ),
    path(
        "withdrawals/",
        RiderWithdrawalListCreateView.as_view(),
        name="rider-withdrawals",
    ),

    # Admin withdrawal review and payout
    path(
        "admin/withdrawals/<uuid:withdrawal_id>/<str:action>/",
        RiderWithdrawalAdminActionView.as_view(),
        name="admin-rider-withdrawal-action",
    ),
    path(
        "admin/withdrawals/<uuid:withdrawal_id>/payout/",
        RiderWithdrawalPayoutView.as_view(),
        {"action": "payout"},
        name="admin-rider-withdrawal-payout",
    ),
    path(
        "admin/withdrawals/<uuid:withdrawal_id>/reconcile/",
        RiderWithdrawalPayoutView.as_view(),
        {"action": "reconcile"},
        name="admin-rider-withdrawal-reconcile",
    ),
]
