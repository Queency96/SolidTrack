
from django.contrib import admin

from .models import Wallet, WalletTransaction


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):

    list_display = (
        "user",
        "balance",
        "is_active",
        "created_at",
    )

    search_fields = (
        "user__email",
        "user__phone_number",
    )

    list_filter = (
        "is_active",
        "created_at",
    )

    readonly_fields = (
        "id",
        "user",
        "balance",
        "created_at",
        "updated_at",
    )

    ordering = (
        "-created_at",
    )

    list_per_page = 50

    def has_add_permission(self, request):
        # Wallets are provisioned by account signals.
        return False

    def has_delete_permission(self, request, obj=None):
        # Wallet deletion must not happen through Django Admin.
        return False

    def has_change_permission(self, request, obj=None):
        # Prevent direct wallet balance or status modification.
        return False


@admin.register(WalletTransaction)
class WalletTransactionAdmin(admin.ModelAdmin):

    list_display = (
        "reference",
        "wallet",
        "transaction_type",
        "amount",
        "balance_before",
        "balance_after",
        "status",
        "created_at",
    )

    search_fields = (
        "reference",
        "wallet__user__email",
    )

    list_filter = (
        "transaction_type",
        "status",
        "created_at",
    )

    readonly_fields = (
        "id",
        "wallet",
        "transaction_type",
        "amount",
        "balance_before",
        "balance_after",
        "reference",
        "description",
        "status",
        "created_at",
        "updated_at",
    )

    ordering = (
        "-created_at",
    )

    list_per_page = 50

    def has_add_permission(self, request):
        # Transactions must be created through WalletService.
        return False

    def has_delete_permission(self, request, obj=None):
        # Preserve the financial audit trail.
        return False

    def has_change_permission(self, request, obj=None):
        # Financial transaction records are immutable.
        return False
