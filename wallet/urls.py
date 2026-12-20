
from django.urls import path

from .views import (
    WalletView,
    WalletTransactionView,
    AdminWalletListView,
    AdminWalletDetailView,
    AdminWalletAdjustmentView,
)

urlpatterns = [
    # Customer wallet endpoints
    path(
        "",
        WalletView.as_view(),
        name="wallet",
    ),
    path(
        "transactions/",
        WalletTransactionView.as_view(),
        name="wallet-transactions",
    ),

    # Administration wallet endpoints
    path(
        "admin/",
        AdminWalletListView.as_view(),
        name="admin-wallet-list",
    ),
    path(
        "admin/<uuid:wallet_id>/",
        AdminWalletDetailView.as_view(),
        name="admin-wallet-detail",
    ),
    path(
        "admin/<uuid:wallet_id>/adjust/",
        AdminWalletAdjustmentView.as_view(),
        name="admin-wallet-adjustment",
    ),
]
