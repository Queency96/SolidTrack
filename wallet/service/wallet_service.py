
"""
Wallet operations service.

This module is the single entry point for mutating Wallet.balance.
Every balance change is recorded in WalletTransaction.

Concurrency
-----------
Wallet rows are locked with SELECT FOR UPDATE.

Idempotency
-----------
Every mutation requires a unique reference. Reusing a reference
returns the original transaction only when the wallet, amount,
and transaction type match. Conflicting reuse is rejected.

All database writes that may raise IntegrityError use nested
atomic blocks so the surrounding transaction remains usable.
"""

from __future__ import annotations

import logging

from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from wallet.models import Wallet, WalletTransaction


logger = logging.getLogger(__name__)


class InsufficientBalance(ValidationError):
    """Raised when a debit would take the wallet below zero."""


class WalletService:
    """Atomic wallet credit and debit operations."""

    MIN_AMOUNT = Decimal("0.01")
    MAX_AMOUNT = Decimal("10000000.00")
    MAX_BALANCE = Decimal("9999999999.99")

    CREDIT_TYPES = {
        WalletTransaction.TransactionType.CREDIT,
        WalletTransaction.TransactionType.DEPOSIT,
        WalletTransaction.TransactionType.REFUND,
    }

    DEBIT_TYPES = {
        WalletTransaction.TransactionType.DEBIT,
        WalletTransaction.TransactionType.WITHDRAWAL,
    }

    # ==================================================
    # Wallet lifecycle
    # ==================================================

    @classmethod
    @transaction.atomic
    def get_or_create_wallet(cls, *, user) -> Wallet:
        if user is None:
            raise ValidationError("User is required.")

        wallet = Wallet.objects.filter(user=user).first()
        if wallet is not None:
            return wallet

        try:
            with transaction.atomic():
                return Wallet.objects.create(
                    user=user,
                    balance=Decimal("0.00"),
                    is_active=True,
                )
        except IntegrityError:
            wallet = Wallet.objects.filter(user=user).first()
            if wallet is not None:
                return wallet
            raise

    # ==================================================
    # Public primitives
    # ==================================================

    @classmethod
    @transaction.atomic
    def credit(
        cls,
        *,
        wallet,
        amount,
        reference,
        description="",
        transaction_type=WalletTransaction.TransactionType.CREDIT,
    ) -> WalletTransaction:
        if transaction_type == WalletTransaction.TransactionType.REFUND:
            raise ValidationError(
                "Use WalletService.refund() for system-generated refunds."
            )

        return cls._apply(
            wallet=wallet,
            amount=amount,
            reference=reference,
            description=description,
            transaction_type=transaction_type,
            direction="credit",
        )

    @classmethod
    @transaction.atomic
    def debit(
        cls,
        *,
        wallet,
        amount,
        reference,
        description="",
        transaction_type=WalletTransaction.TransactionType.DEBIT,
    ) -> WalletTransaction:
        return cls._apply(
            wallet=wallet,
            amount=amount,
            reference=reference,
            description=description,
            transaction_type=transaction_type,
            direction="debit",
        )

    @classmethod
    @transaction.atomic
    def refund(
        cls,
        *,
        wallet,
        amount,
        reference,
        description="",
    ) -> WalletTransaction:
        """
        Apply a legitimate system-generated refund.

        Unlike ordinary credits, refunds are permitted on inactive
        wallets. This method is intended for trusted internal
        services, not customer-initiated wallet operations.
        """
        return cls._apply(
            wallet=wallet,
            amount=amount,
            reference=reference,
            description=description,
            transaction_type=WalletTransaction.TransactionType.REFUND,
            direction="credit",
            allow_inactive=True,
        )

    # ==================================================
    # Convenience wrappers
    # ==================================================

    @classmethod
    @transaction.atomic
    def deposit(
        cls,
        *,
        user,
        amount,
        reference,
        description="",
    ) -> WalletTransaction:
        wallet = cls._lock_wallet_for_user(user=user)

        return cls.credit(
            wallet=wallet,
            amount=amount,
            reference=reference,
            description=description,
            transaction_type=WalletTransaction.TransactionType.DEPOSIT,
        )

    @classmethod
    @transaction.atomic
    def withdraw(
        cls,
        *,
        user,
        amount,
        reference,
        description="",
    ) -> WalletTransaction:
        wallet = cls._lock_wallet_for_user(user=user)

        return cls.debit(
            wallet=wallet,
            amount=amount,
            reference=reference,
            description=description,
            transaction_type=WalletTransaction.TransactionType.WITHDRAWAL,
        )

    # ==================================================
    # Balance queries
    # ==================================================

    @staticmethod
    def get_balance(*, wallet) -> Decimal:
        if wallet is None:
            raise ValidationError("Wallet is required.")

        return Wallet.objects.values_list(
            "balance",
            flat=True,
        ).get(pk=wallet.pk)

    # ==================================================
    # Internal mutation
    # ==================================================

    @classmethod
    def _apply(
        cls,
        *,
        wallet,
        amount,
        reference,
        description,
        transaction_type,
        direction,
        allow_inactive=False,
    ) -> WalletTransaction:
        if wallet is None:
            raise ValidationError("Wallet is required.")

        amount = cls._normalize_amount(amount)
        reference = cls._normalize_reference(reference)
        description = str(description or "")

        if direction == "credit":
            allowed_types = cls.CREDIT_TYPES
        elif direction == "debit":
            allowed_types = cls.DEBIT_TYPES
        else:
            raise ValidationError("Invalid wallet transaction direction.")

        if transaction_type not in allowed_types:
            raise ValidationError(
                "Transaction type does not match the requested operation."
            )

        locked_wallet = (
            Wallet.objects
            .select_for_update(of=("self",))
            .get(pk=wallet.pk)
        )

        existing = WalletTransaction.objects.filter(
            reference=reference
        ).first()

        if existing is not None:
            return cls._validate_idempotent_replay(
                existing=existing,
                wallet=locked_wallet,
                amount=amount,
                transaction_type=transaction_type,
            )

        if not locked_wallet.is_active and not allow_inactive:
            raise ValidationError("Wallet is inactive.")

        balance_before = locked_wallet.balance

        if direction == "credit":
            balance_after = (
                balance_before + amount
            ).quantize(Decimal("0.01"))

            if balance_after > cls.MAX_BALANCE:
                raise ValidationError({
                    "amount": "This transaction would exceed the maximum wallet balance."
                })

        else:
            balance_after = (
                balance_before - amount
            ).quantize(Decimal("0.01"))

            if balance_after < Decimal("0.00"):
                raise InsufficientBalance({
                    "amount": (
                        "Insufficient wallet balance "
                        f"(have {balance_before}, need {amount})."
                    )
                })

        try:
            with transaction.atomic():
                transaction_row = WalletTransaction.objects.create(
                    wallet=locked_wallet,
                    transaction_type=transaction_type,
                    amount=amount,
                    balance_before=balance_before,
                    balance_after=balance_after,
                    reference=reference,
                    description=description,
                    status=WalletTransaction.Status.SUCCESS,
                )
        except IntegrityError:
            existing = WalletTransaction.objects.filter(
                reference=reference
            ).first()

            if existing is None:
                raise

            return cls._validate_idempotent_replay(
                existing=existing,
                wallet=locked_wallet,
                amount=amount,
                transaction_type=transaction_type,
            )

        locked_wallet.balance = balance_after
        locked_wallet.save(
            update_fields=["balance", "updated_at"]
        )

        logger.info(
            "Wallet %s %s %s (balance %s -> %s, ref=%s)",
            locked_wallet.pk,
            direction,
            amount,
            balance_before,
            balance_after,
            reference,
        )

        return transaction_row

    @staticmethod
    def _validate_idempotent_replay(
        *,
        existing,
        wallet,
        amount,
        transaction_type,
    ) -> WalletTransaction:
        matches = (
            existing.wallet_id == wallet.pk
            and existing.amount == amount
            and existing.transaction_type == transaction_type
            and existing.status == WalletTransaction.Status.SUCCESS
        )

        if not matches:
            logger.warning(
                "Conflicting wallet reference reuse: %s",
                existing.reference,
            )
            raise ValidationError({
                "reference": (
                    "This reference has already been used for "
                    "a different wallet transaction."
                )
            })

        logger.info(
            "Wallet transaction %s replayed (reference=%s).",
            existing.pk,
            existing.reference,
        )

        return existing

    # ==================================================
    # Internal wallet locking
    # ==================================================

    @staticmethod
    def _lock_wallet_for_user(*, user) -> Wallet:
        if user is None:
            raise ValidationError("User is required.")

        wallet = (
            Wallet.objects
            .select_for_update(of=("self",))
            .filter(user=user)
            .first()
        )

        if wallet is not None:
            return wallet

        try:
            with transaction.atomic():
                Wallet.objects.create(
                    user=user,
                    balance=Decimal("0.00"),
                    is_active=True,
                )
        except IntegrityError:
            pass

        wallet = (
            Wallet.objects
            .select_for_update(of=("self",))
            .filter(user=user)
            .first()
        )

        if wallet is None:
            raise ValidationError("Unable to retrieve or create wallet.")

        return wallet

    # ==================================================
    # Input normalization
    # ==================================================

    @classmethod
    def _normalize_amount(cls, amount) -> Decimal:
        if amount is None or isinstance(amount, bool):
            raise ValidationError({
                "amount": "A valid monetary amount is required."
            })

        try:
            amount = Decimal(str(amount))

            if not amount.is_finite():
                raise InvalidOperation

            normalized_amount = amount.quantize(
                Decimal("0.01")
            )

            # Reject fractional kobo instead of silently rounding.
            if amount != normalized_amount:
                raise ValidationError({
                    "amount": (
                        "Amount cannot have more than "
                        "two decimal places."
                    )
                })

            amount = normalized_amount

        except (InvalidOperation, TypeError, ValueError):
            raise ValidationError({
                "amount": "Amount must be a valid monetary value."
            })

        if amount <= Decimal("0.00"):
            raise ValidationError({
                "amount": "Amount must be greater than zero."
            })

        if amount < cls.MIN_AMOUNT:
            raise ValidationError({
                "amount": f"Amount must be at least {cls.MIN_AMOUNT}."
            })

        if amount > cls.MAX_AMOUNT:
            raise ValidationError({
                "amount": f"Amount cannot exceed {cls.MAX_AMOUNT}."
            })

        return amount


    @staticmethod
    def _normalize_reference(reference) -> str:
        if reference is None:
            raise ValidationError({
                "reference": "Reference is required."
            })

        reference = str(reference).strip()

        if not reference:
            raise ValidationError({
                "reference": "Reference cannot be empty."
            })

        if len(reference) > 100:
            raise ValidationError({
                "reference": "Reference cannot exceed 100 characters."
            })

        return reference
