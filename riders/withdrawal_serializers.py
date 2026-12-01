
"""
Serializers for rider bank beneficiaries and withdrawals.
"""

from rest_framework import serializers
from decimal import Decimal
from riders.models import (
    RiderBankAccount,
    RiderWithdrawal,
)


class RiderBankAccountCreateSerializer(serializers.ModelSerializer):
    """
    Input serializer for registering a rider bank account.

    account_name is intentionally not accepted from the
    client. It must come from Paystack account resolution.
    """

    account_number = serializers.CharField(
        write_only=True,
        min_length=10,
        max_length=20,
        trim_whitespace=True,
    )

    class Meta:
        model = RiderBankAccount
        fields = [
            "id",
            "bank_name",
            "bank_code",
            "account_number",
        ]
        read_only_fields = ["id"]

    def validate_account_number(self, value):
        value = value.strip()

        if not value.isdigit():
            raise serializers.ValidationError(
                "Account number must contain digits only."
            )

        return value

    def validate_bank_code(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Bank code is required."
            )

        return value

    def validate_bank_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Bank name is required."
            )

        return value


class RiderBankAccountSerializer(serializers.ModelSerializer):
    """
    Safe bank account representation.

    Full account numbers and Paystack recipient codes
    are never exposed in API responses.
    """

    masked_account_number = serializers.SerializerMethodField()

    class Meta:
        model = RiderBankAccount
        fields = [
            "id",
            "bank_name",
            "bank_code",
            "account_name",
            "masked_account_number",
            "is_verified",
            "is_default",
            "is_active",
            "created_at",
        ]
        read_only_fields = fields

    def get_masked_account_number(self, obj):
        account_number = obj.account_number or ""

        if len(account_number) <= 4:
            return "*" * len(account_number)

        return (
            "*" * (len(account_number) - 4)
            + account_number[-4:]
        )


class RiderWithdrawalCreateSerializer(serializers.Serializer):
    """
    Input serializer for a rider withdrawal request.
    """

    bank_account_id = serializers.UUIDField()

    amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )

    def validate_bank_account_id(self, value):
        request = self.context.get("request")

        if request is None or not request.user.is_authenticated:
            raise serializers.ValidationError(
                "Authentication is required."
            )

        exists = RiderBankAccount.objects.filter(
            pk=value,
            rider=request.user,
            is_active=True,
            is_verified=True,
            recipient_code__isnull=False,
        ).exclude(
            recipient_code="",
        ).exists()

        if not exists:
            raise serializers.ValidationError(
                "Select a verified and active bank account "
                "belonging to your rider profile."
            )

        return value


class RiderWithdrawalSerializer(serializers.ModelSerializer):
    """
    Read-only withdrawal representation for riders.

    Internal Paystack responses and recipient details
    are deliberately excluded.
    """

    bank_account = RiderBankAccountSerializer(
        read_only=True,
    )

    class Meta:
        model = RiderWithdrawal
        fields = [
            "id",
            "reference",
            "bank_account",
            "amount",
            "currency",
            "status",
            "reviewed_at",
            "rejection_reason",
            "failure_reason",
            "payout_completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
