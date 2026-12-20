
from rest_framework import serializers

from .models import Wallet, WalletTransaction


class WalletSerializer(serializers.ModelSerializer):
    user_id = serializers.UUIDField(
        read_only=True,
    )
    user_email = serializers.EmailField(
        source="user.email",
        read_only=True,
    )

    class Meta:
        model = Wallet
        fields = [
            "id",
            "user_id",
            "user_email",
            "balance",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class WalletTransactionSerializer(serializers.ModelSerializer):
    wallet_id = serializers.UUIDField(
        source="wallet.id",
        read_only=True,
    )

    class Meta:
        model = WalletTransaction
        fields = [
            "id",
            "wallet_id",
            "transaction_type",
            "amount",
            "balance_before",
            "balance_after",
            "reference",
            "description",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
