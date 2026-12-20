
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from celery.exceptions import Retry

from django.core.exceptions import ValidationError
from django.test import TestCase

from accounts.models import User
from wallet.models import WalletTransaction
from wallet.service.wallet_service import (
    WalletService,
    InsufficientBalance,
)
from wallet.services import RefundService
from wallet.tasks import settle_rider_earnings


class WalletServiceTests(TestCase):
    """Tests for wallet balance mutations and transaction integrity."""

    def setUp(self):
        self.user = User.objects.create_user(
            email="walletuser@example.com",
            password="ExistingPassword123!",
            first_name="Wallet",
            last_name="User",
            phone_number="08012345678",
            role=User.Roles.CUSTOMER,
        )

        self.wallet = self.user.wallet

    def test_credit_increases_wallet_balance(self):
        transaction = WalletService.credit(
            wallet=self.wallet,
            amount=Decimal("5000.00"),
            reference="TEST-CREDIT-001",
            description="Test wallet credit",
        )

        self.wallet.refresh_from_db()

        self.assertEqual(self.wallet.balance, Decimal("5000.00"))
        self.assertEqual(
            transaction.transaction_type,
            WalletTransaction.TransactionType.CREDIT,
        )
        self.assertEqual(transaction.balance_before, Decimal("0.00"))
        self.assertEqual(transaction.balance_after, Decimal("5000.00"))
        self.assertEqual(transaction.status, WalletTransaction.Status.SUCCESS)

    def test_debit_decreases_wallet_balance(self):
        WalletService.credit(
            wallet=self.wallet,
            amount=Decimal("5000.00"),
            reference="TEST-CREDIT-002",
        )

        transaction = WalletService.debit(
            wallet=self.wallet,
            amount=Decimal("1500.00"),
            reference="TEST-DEBIT-001",
            description="Test wallet debit",
        )

        self.wallet.refresh_from_db()

        self.assertEqual(self.wallet.balance, Decimal("3500.00"))
        self.assertEqual(
            transaction.transaction_type,
            WalletTransaction.TransactionType.DEBIT,
        )
        self.assertEqual(transaction.balance_before, Decimal("5000.00"))
        self.assertEqual(transaction.balance_after, Decimal("3500.00"))

    def test_debit_rejects_insufficient_balance(self):
        with self.assertRaises(InsufficientBalance):
            WalletService.debit(
                wallet=self.wallet,
                amount=Decimal("1000.00"),
                reference="TEST-DEBIT-002",
            )

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("0.00"))

        self.assertFalse(
            WalletTransaction.objects.filter(
                reference="TEST-DEBIT-002"
            ).exists()
        )

    def test_inactive_wallet_rejects_credit(self):
        self.wallet.is_active = False
        self.wallet.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            WalletService.credit(
                wallet=self.wallet,
                amount=Decimal("1000.00"),
                reference="TEST-INACTIVE-CREDIT",
            )

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("0.00"))

    def test_inactive_wallet_rejects_debit(self):
        self.wallet.is_active = False
        self.wallet.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            WalletService.debit(
                wallet=self.wallet,
                amount=Decimal("1000.00"),
                reference="TEST-INACTIVE-DEBIT",
            )

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("0.00"))

    def test_credit_with_same_reference_is_idempotent(self):
        first_transaction = WalletService.credit(
            wallet=self.wallet,
            amount=Decimal("2000.00"),
            reference="TEST-IDEMPOTENT-CREDIT",
        )

        second_transaction = WalletService.credit(
            wallet=self.wallet,
            amount=Decimal("2000.00"),
            reference="TEST-IDEMPOTENT-CREDIT",
        )

        self.wallet.refresh_from_db()

        self.assertEqual(first_transaction.pk, second_transaction.pk)
        self.assertEqual(self.wallet.balance, Decimal("2000.00"))
        self.assertEqual(
            WalletTransaction.objects.filter(
                reference="TEST-IDEMPOTENT-CREDIT"
            ).count(),
            1,
        )

    def test_debit_with_same_reference_is_idempotent(self):
        WalletService.credit(
            wallet=self.wallet,
            amount=Decimal("5000.00"),
            reference="TEST-IDEMPOTENT-FUNDING",
        )

        first_transaction = WalletService.debit(
            wallet=self.wallet,
            amount=Decimal("1000.00"),
            reference="TEST-IDEMPOTENT-DEBIT",
        )

        second_transaction = WalletService.debit(
            wallet=self.wallet,
            amount=Decimal("1000.00"),
            reference="TEST-IDEMPOTENT-DEBIT",
        )

        self.wallet.refresh_from_db()

        self.assertEqual(first_transaction.pk, second_transaction.pk)
        self.assertEqual(self.wallet.balance, Decimal("4000.00"))
        self.assertEqual(
            WalletTransaction.objects.filter(
                reference="TEST-IDEMPOTENT-DEBIT"
            ).count(),
            1,
        )

    def test_same_reference_with_different_amount_is_rejected(self):
        WalletService.credit(
            wallet=self.wallet,
            amount=Decimal("2000.00"),
            reference="TEST-REFERENCE-CONFLICT",
        )

        with self.assertRaises(ValidationError):
            WalletService.credit(
                wallet=self.wallet,
                amount=Decimal("3000.00"),
                reference="TEST-REFERENCE-CONFLICT",
            )

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("2000.00"))

    def test_same_reference_with_different_transaction_type_is_rejected(self):
        WalletService.credit(
            wallet=self.wallet,
            amount=Decimal("3000.00"),
            reference="TEST-TYPE-CONFLICT",
        )

        with self.assertRaises(ValidationError):
            WalletService.debit(
                wallet=self.wallet,
                amount=Decimal("3000.00"),
                reference="TEST-TYPE-CONFLICT",
            )

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("3000.00"))

    def test_deposit_uses_deposit_transaction_type(self):
        transaction = WalletService.deposit(
            user=self.user,
            amount=Decimal("2500.00"),
            reference="TEST-DEPOSIT-001",
            description="Test deposit",
        )

        self.wallet.refresh_from_db()

        self.assertEqual(self.wallet.balance, Decimal("2500.00"))
        self.assertEqual(
            transaction.transaction_type,
            WalletTransaction.TransactionType.DEPOSIT,
        )

    def test_withdraw_uses_withdrawal_transaction_type(self):
        WalletService.credit(
            wallet=self.wallet,
            amount=Decimal("5000.00"),
            reference="TEST-WITHDRAWAL-FUNDING",
        )

        transaction = WalletService.withdraw(
            user=self.user,
            amount=Decimal("1500.00"),
            reference="TEST-WITHDRAWAL-001",
            description="Test withdrawal",
        )

        self.wallet.refresh_from_db()

        self.assertEqual(self.wallet.balance, Decimal("3500.00"))
        self.assertEqual(
            transaction.transaction_type,
            WalletTransaction.TransactionType.WITHDRAWAL,
        )

    def test_get_balance_returns_current_balance(self):
        WalletService.credit(
            wallet=self.wallet,
            amount=Decimal("4500.00"),
            reference="TEST-BALANCE-001",
        )

        balance = WalletService.get_balance(wallet=self.wallet)

        self.assertEqual(balance, Decimal("4500.00"))


class RefundServiceTests(TestCase):
    """Tests for fulfillment refund calculation and execution."""

    def setUp(self):
        self.user = User.objects.create_user(
            email="refunduser@example.com",
            password="ExistingPassword123!",
            first_name="Refund",
            last_name="User",
            phone_number="08012345679",
            role=User.Roles.CUSTOMER,
        )

        self.wallet = self.user.wallet

        self.fulfillment = SimpleNamespace(
            pk="test-fulfillment-001",
            order=SimpleNamespace(customer=self.user),
            delivery_fee=Decimal("500.00"),
            service_fee=Decimal("100.00"),
            insurance_fee=Decimal("50.00"),
            discount_amount=Decimal("100.00"),
        )

        self.items = [
            SimpleNamespace(
                subtotal=Decimal("2000.00"),
                is_refundable=True,
            ),
            SimpleNamespace(
                subtotal=Decimal("500.00"),
                is_refundable=False,
            ),
        ]

        self.items_patcher = patch(
            "wallet.services.OrderItem.objects.filter",
            return_value=self.items,
        )
        self.mock_items = self.items_patcher.start()
        self.addCleanup(self.items_patcher.stop)

    def test_compute_refund_calculates_correct_amount(self):
        amount, breakdown = RefundService.compute_refund(
            fulfillment=self.fulfillment,
        )

        self.assertEqual(amount, Decimal("2550.00"))

        self.assertEqual(
            breakdown["refundable_subtotal"],
            Decimal("2000.00"),
        )
        self.assertEqual(
            breakdown["non_refundable_subtotal"],
            Decimal("500.00"),
        )
        self.assertEqual(
            breakdown["fees_refunded"],
            Decimal("650.00"),
        )
        self.assertEqual(
            breakdown["discount_amount"],
            Decimal("100.00"),
        )

    def test_refund_credits_customer_wallet(self):
        transaction = RefundService.refund_fulfillment(
            fulfillment=self.fulfillment,
            reason="Unavailable order items",
        )

        self.wallet.refresh_from_db()

        self.assertEqual(self.wallet.balance, Decimal("2550.00"))
        self.assertEqual(
            transaction.transaction_type,
            WalletTransaction.TransactionType.REFUND,
        )
        self.assertEqual(transaction.amount, Decimal("2550.00"))
        self.assertEqual(transaction.status, WalletTransaction.Status.SUCCESS)
        self.assertEqual(
            transaction.reference,
            "REF-FULFILLMENT-test-fulfillment-001",
        )

    def test_refund_is_allowed_on_inactive_wallet(self):
        self.wallet.is_active = False
        self.wallet.save(update_fields=["is_active"])

        transaction = RefundService.refund_fulfillment(
            fulfillment=self.fulfillment,
            reason="Fulfillment failed",
        )

        self.wallet.refresh_from_db()

        self.assertEqual(self.wallet.balance, Decimal("2550.00"))
        self.assertEqual(
            transaction.transaction_type,
            WalletTransaction.TransactionType.REFUND,
        )
        self.assertFalse(self.wallet.is_active)

    def test_repeated_refund_does_not_double_credit(self):
        first_transaction = RefundService.refund_fulfillment(
            fulfillment=self.fulfillment,
            reason="Fulfillment failed",
        )

        second_transaction = RefundService.refund_fulfillment(
            fulfillment=self.fulfillment,
            reason="Fulfillment failed",
        )

        self.wallet.refresh_from_db()

        self.assertEqual(first_transaction.pk, second_transaction.pk)
        self.assertEqual(self.wallet.balance, Decimal("2550.00"))
        self.assertEqual(
            WalletTransaction.objects.filter(
                reference="REF-FULFILLMENT-test-fulfillment-001"
            ).count(),
            1,
        )

    def test_zero_refund_creates_no_transaction(self):
        self.items_patcher.stop()
        self.items_patcher = patch(
            "wallet.services.OrderItem.objects.filter",
            return_value=[],
        )
        self.mock_items = self.items_patcher.start()

        self.fulfillment.delivery_fee = Decimal("0.00")
        self.fulfillment.service_fee = Decimal("0.00")
        self.fulfillment.insurance_fee = Decimal("0.00")
        self.fulfillment.discount_amount = Decimal("0.00")

        result = RefundService.refund_fulfillment(
            fulfillment=self.fulfillment,
            reason="No refundable items",
        )

        self.wallet.refresh_from_db()

        self.assertIsNone(result)
        self.assertEqual(self.wallet.balance, Decimal("0.00"))
        self.assertFalse(
            WalletTransaction.objects.filter(
                reference="REF-FULFILLMENT-test-fulfillment-001"
            ).exists()
        )

    def test_conflicting_refund_reference_is_rejected(self):
        WalletService.credit(
            wallet=self.wallet,
            amount=Decimal("1000.00"),
            reference="REF-FULFILLMENT-test-fulfillment-001",
        )

        with self.assertRaises(ValidationError):
            RefundService.refund_fulfillment(
                fulfillment=self.fulfillment,
                reason="Conflicting reference test",
            )

        self.wallet.refresh_from_db()

        self.assertEqual(self.wallet.balance, Decimal("1000.00"))
        self.assertEqual(
            WalletTransaction.objects.filter(
                reference="REF-FULFILLMENT-test-fulfillment-001"
            ).count(),
            1,
        )


class RiderEarningSettlementTaskTests(TestCase):
    """Tests for the scheduled rider earning settlement task."""

    def setUp(self):
        from riders.models import RiderEarning

        self.RiderEarning = RiderEarning
        self.earnings = []

        self.queryset = MagicMock()
        self.queryset.order_by.return_value = self.queryset
        self.queryset.__getitem__.return_value = self.queryset

        self.queryset.iterator.side_effect = lambda: iter(
            [
                earning
                for earning in self.earnings
                if earning.status == self.RiderEarning.Status.PENDING
            ]
        )

        self.filter_patcher = patch(
            "riders.models.RiderEarning.objects.filter",
            return_value=self.queryset,
        )
        self.mock_filter = self.filter_patcher.start()
        self.addCleanup(self.filter_patcher.stop)

    def make_earning(self, earning_id, status=None):
        return SimpleNamespace(
            pk=earning_id,
            status=status or self.RiderEarning.Status.PENDING,
            refresh_from_db=lambda fields=None: None,
        )

    def add_earnings(self, *earnings):
        self.earnings.extend(earnings)

    def settle_successfully(self, earning):
        earning.status = self.RiderEarning.Status.SETTLED

    def test_successfully_settles_pending_earnings(self):
        first = self.make_earning("earning-001")
        second = self.make_earning("earning-002")

        self.add_earnings(first, second)

        with patch(
            "riders.services.RiderEarningService.settle",
            side_effect=self.settle_successfully,
        ) as mock_settle:

            result = settle_rider_earnings.run()

        self.assertEqual(
            result,
            {
                "settled": 2,
                "failed": 0,
                "skipped": 0,
            },
        )

        self.assertEqual(mock_settle.call_count, 2)

        self.assertEqual(
            first.status,
            self.RiderEarning.Status.SETTLED,
        )
        self.assertEqual(
            second.status,
            self.RiderEarning.Status.SETTLED,
        )

    def test_missing_wallet_earning_remains_pending_and_is_skipped(self):
        earning = self.make_earning("earning-no-wallet")
        self.add_earnings(earning)

        with patch(
            "riders.services.RiderEarningService.settle",
            return_value=None,
        ) as mock_settle:

            result = settle_rider_earnings.run()

        self.assertEqual(
            result,
            {
                "settled": 0,
                "failed": 0,
                "skipped": 1,
            },
        )

        mock_settle.assert_called_once()

        self.assertEqual(
            earning.status,
            self.RiderEarning.Status.PENDING,
        )

    
    def test_batch_continues_after_individual_settlement_failure(self):
        failed_earning = self.make_earning("earning-failed")
        successful_earning = self.make_earning("earning-successful")

        self.add_earnings(
            failed_earning,
            successful_earning,
        )

        def settle_with_one_failure(earning):
            if earning.pk == "earning-failed":
                raise RuntimeError("Simulated settlement failure")

            earning.status = self.RiderEarning.Status.SETTLED

        with (
            patch(
                "riders.services.RiderEarningService.settle",
                side_effect=settle_with_one_failure,
            ) as mock_settle,
            patch.object(
                settle_rider_earnings,
                "retry",
                side_effect=Retry(),
            ) as mock_retry,
        ):
            with self.assertRaises(Retry):
                settle_rider_earnings.run()

        # Both earnings must be processed before Celery retries.
        self.assertEqual(mock_settle.call_count, 2)

        self.assertEqual(
            successful_earning.status,
            self.RiderEarning.Status.SETTLED,
        )

        self.assertEqual(
            failed_earning.status,
            self.RiderEarning.Status.PENDING,
        )

        mock_retry.assert_called_once()


    def test_celery_retry_is_requested_after_settlement_exception(self):
        earning = self.make_earning("earning-retry")
        self.add_earnings(earning)

        with (
            patch(
                "riders.services.RiderEarningService.settle",
                side_effect=RuntimeError("Temporary settlement failure"),
            ),
            patch.object(
                settle_rider_earnings,
                "retry",
                side_effect=Retry(),
            ) as mock_retry,
        ):
            with self.assertRaises(Retry):
                settle_rider_earnings.run()

        mock_retry.assert_called_once()

        retry_kwargs = mock_retry.call_args.kwargs

        self.assertIsInstance(
            retry_kwargs["exc"],
            RuntimeError,
        )

        self.assertEqual(
            settle_rider_earnings.max_retries,
            3,
        )


    def test_already_settled_earning_is_not_processed_again(self):
        earning = self.make_earning("earning-already-settled")
        self.add_earnings(earning)

        with patch(
            "riders.services.RiderEarningService.settle",
            side_effect=self.settle_successfully,
        ) as mock_settle:

            first_result = settle_rider_earnings.run()
            second_result = settle_rider_earnings.run()

        self.assertEqual(
            first_result,
            {
                "settled": 1,
                "failed": 0,
                "skipped": 0,
            },
        )

        self.assertEqual(
            second_result,
            {
                "settled": 0,
                "failed": 0,
                "skipped": 0,
            },
        )

        mock_settle.assert_called_once()

        self.assertEqual(
            earning.status,
            self.RiderEarning.Status.SETTLED,
        )
