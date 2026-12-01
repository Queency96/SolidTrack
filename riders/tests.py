from datetime import timedelta
from django.utils import timezone
from unittest.mock import patch
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase, APIClient

from wallet.models import Wallet, WalletTransaction

from riders.emergency_services import RiderEmergencyAlertService
from riders.models import (
    RiderEmergencyAlert,
    RiderProfile,
    RiderBankAccount,
    RiderWithdrawal,
)
from riders.withdrawal_services import RiderWithdrawalService


User = get_user_model()


class RiderEmergencyAlertAPITests(APITestCase):
    """
    Tests for rider emergency alert submission and history.
    """

    @classmethod
    def setUpTestData(cls):
        cls.rider = User.objects.create_user(
            email="rider@example.com",
            phone_number="08011111111",
            password="TestPassword123!",
            role="RIDER",
        )

        cls.other_rider = User.objects.create_user(
            email="other-rider@example.com",
            phone_number="08022222222",
            password="TestPassword123!",
            role="RIDER",
        )

        cls.admin = User.objects.create_user(
            email="admin@example.com",
            phone_number="08033333333",
            password="TestPassword123!",
            role="ADMIN",
            is_staff=True,
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.rider)
        self.emergency_url = reverse("riders:emergency")

    @patch("riders.emergency_serializers.NotificationService.notify")
    def test_rider_can_submit_emergency_alert(self, notify_mock):
        response = self.client.post(
            self.emergency_url,
            {
                "latitude": "6.524400",
                "longitude": "3.379200",
                "message": "I need emergency assistance.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        alert = RiderEmergencyAlert.objects.get()

        self.assertEqual(alert.rider, self.rider)
        self.assertEqual(alert.status, RiderEmergencyAlert.Status.OPEN)
        self.assertEqual(
            alert.message,
            "I need emergency assistance.",
        )
        self.assertEqual(str(alert.latitude), "6.524400")
        self.assertEqual(str(alert.longitude), "3.379200")

        notify_mock.assert_called_once()

    @patch("riders.emergency_serializers.NotificationService.notify")
    def test_emergency_submission_notifies_active_administrators(
        self,
        notify_mock,
    ):
        response = self.client.post(
            self.emergency_url,
            {
                "message": "Emergency notification test.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        notify_mock.assert_called_once()

        notification_kwargs = notify_mock.call_args.kwargs

        self.assertEqual(
            notification_kwargs["user"],
            self.admin,
        )
        self.assertEqual(
            notification_kwargs["title"],
            "Rider Emergency Alert",
        )
        self.assertEqual(
            notification_kwargs["data"]["rider_id"],
            str(self.rider.pk),
        )

    def test_rider_can_view_own_emergency_alerts(self):
        own_alert = RiderEmergencyAlert.objects.create(
            rider=self.rider,
            message="My emergency alert.",
        )

        RiderEmergencyAlert.objects.create(
            rider=self.other_rider,
            message="Another rider's alert.",
        )

        response = self.client.get(self.emergency_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        results = (
            response.data["results"]
            if isinstance(response.data, dict)
            else response.data
        )

        returned_ids = {
            str(item["id"])
            for item in results
        }

        self.assertEqual(
            returned_ids,
            {str(own_alert.pk)},
        )

    def test_rider_cannot_view_another_riders_alerts(self):
        RiderEmergencyAlert.objects.create(
            rider=self.other_rider,
            message="Private emergency alert.",
        )

        response = self.client.get(self.emergency_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        results = (
            response.data["results"]
            if isinstance(response.data, dict)
            else response.data
        )

        self.assertEqual(len(results), 0)

    def test_rider_cannot_create_alert_for_another_rider(self):
        response = self.client.post(
            self.emergency_url,
            {
                "assignment_id": (
                    "00000000-0000-0000-0000-000000000001"
                ),
                "message": "Invalid assignment.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )


class RiderEmergencyAlertServiceTests(APITestCase):
    """
    Tests for administrator emergency alert management.
    """

    @classmethod
    def setUpTestData(cls):
        cls.rider = User.objects.create_user(
            email="service-rider@example.com",
            phone_number="08044444444",
            password="TestPassword123!",
            role="RIDER",
        )

        cls.admin = User.objects.create_user(
            email="service-admin@example.com",
            phone_number="08055555555",
            password="TestPassword123!",
            role="ADMIN",
            is_staff=True,
        )

        cls.inactive_admin = User.objects.create_user(
            email="inactive-admin@example.com",
            phone_number="08066666666",
            password="TestPassword123!",
            role="ADMIN",
            is_staff=True,
            is_active=False,
        )

    def setUp(self):
        self.alert = RiderEmergencyAlert.objects.create(
            rider=self.rider,
            message="Emergency service test.",
        )

    def test_admin_can_acknowledge_open_alert(self):
        alert = RiderEmergencyAlertService.acknowledge(
            alert_id=self.alert.pk,
            actor=self.admin,
        )

        self.assertEqual(
            alert.status,
            RiderEmergencyAlert.Status.ACKNOWLEDGED,
        )
        self.assertEqual(alert.acknowledged_by, self.admin)
        self.assertIsNotNone(alert.acknowledged_at)

    def test_admin_can_resolve_acknowledged_alert(self):
        RiderEmergencyAlertService.acknowledge(
            alert_id=self.alert.pk,
            actor=self.admin,
        )

        alert = RiderEmergencyAlertService.resolve(
            alert_id=self.alert.pk,
            actor=self.admin,
        )

        self.assertEqual(
            alert.status,
            RiderEmergencyAlert.Status.RESOLVED,
        )
        self.assertEqual(alert.resolved_by, self.admin)
        self.assertIsNotNone(alert.resolved_at)

    def test_admin_can_cancel_open_alert(self):
        alert = RiderEmergencyAlertService.cancel(
            alert_id=self.alert.pk,
            actor=self.admin,
        )

        self.assertEqual(
            alert.status,
            RiderEmergencyAlert.Status.CANCELLED,
        )

    def test_admin_can_cancel_acknowledged_alert(self):
        RiderEmergencyAlertService.acknowledge(
            alert_id=self.alert.pk,
            actor=self.admin,
        )

        alert = RiderEmergencyAlertService.cancel(
            alert_id=self.alert.pk,
            actor=self.admin,
        )

        self.assertEqual(
            alert.status,
            RiderEmergencyAlert.Status.CANCELLED,
        )

    def test_resolved_alert_cannot_be_acknowledged_again(self):
        RiderEmergencyAlertService.acknowledge(
            alert_id=self.alert.pk,
            actor=self.admin,
        )

        RiderEmergencyAlertService.resolve(
            alert_id=self.alert.pk,
            actor=self.admin,
        )

        with self.assertRaises(ValidationError):
            RiderEmergencyAlertService.acknowledge(
                alert_id=self.alert.pk,
                actor=self.admin,
            )

    def test_open_alert_cannot_be_resolved_directly(self):
        with self.assertRaises(ValidationError):
            RiderEmergencyAlertService.resolve(
                alert_id=self.alert.pk,
                actor=self.admin,
            )

    def test_non_admin_cannot_manage_emergency_alert(self):
        with self.assertRaises(Exception):
            RiderEmergencyAlertService.acknowledge(
                alert_id=self.alert.pk,
                actor=self.rider,
            )

    def test_inactive_admin_cannot_manage_emergency_alert(self):
        with self.assertRaises(Exception):
            RiderEmergencyAlertService.acknowledge(
                alert_id=self.alert.pk,
                actor=self.inactive_admin,
            )

    def test_resolved_alert_cannot_be_cancelled(self):
        RiderEmergencyAlertService.acknowledge(
            alert_id=self.alert.pk,
            actor=self.admin,
        )

        RiderEmergencyAlertService.resolve(
            alert_id=self.alert.pk,
            actor=self.admin,
        )

        with self.assertRaises(ValidationError):
            RiderEmergencyAlertService.cancel(
                alert_id=self.alert.pk,
                actor=self.admin,
            )


class RiderWithdrawalServiceTests(APITestCase):
    """Tests for rider withdrawal reservations and payout processing."""

    @classmethod
    def setUpTestData(cls):
        cls.rider = User.objects.create_user(
            email="withdrawal-rider@example.com",
            phone_number="08077777777",
            password="TestPassword123!",
            role="RIDER",
        )

        cls.other_rider = User.objects.create_user(
            email="other-withdrawal-rider@example.com",
            phone_number="08088888888",
            password="TestPassword123!",
            role="RIDER",
        )

        cls.admin = User.objects.create_user(
            email="withdrawal-admin@example.com",
            phone_number="08099999999",
            password="TestPassword123!",
            role="ADMIN",
            is_staff=True,
        )

        for rider in (cls.rider, cls.other_rider):
            profile, _ = RiderProfile.objects.get_or_create(
                user=rider,
            )
            profile.verification_status = "APPROVED"
            profile.save(update_fields=["verification_status"])

    def setUp(self):
        self.wallet, _ = Wallet.objects.get_or_create(
            user=self.rider,
            defaults={"balance": Decimal("10000.00")},
        )

        self.wallet.balance = Decimal("10000.00")
        self.wallet.save(update_fields=["balance"])

        self.bank_account = RiderBankAccount.objects.create(
            rider=self.rider,
            bank_name="Test Bank",
            bank_code="001",
            account_number="0123456789",
            account_name="Test Rider",
            recipient_code="RCP_test_rider",
            is_verified=True,
            is_default=True,
            is_active=True,
        )

    # ---------------------------------------------------------
    # Shared webhook test helper
    # ---------------------------------------------------------

    def _create_processing_withdrawal(self):
        """Create and initiate a withdrawal for webhook tests."""

        withdrawal = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("2500.00"),
        )

        RiderWithdrawalService.approve_withdrawal(
            withdrawal_id=withdrawal.pk,
            reviewer=self.admin,
        )

        with patch(
            "riders.withdrawal_services.PaystackClient.initiate_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "pending",
                    "transfer_code": "TRF_WEBHOOK_TEST",
                },
            },
        ):
            RiderWithdrawalService.initiate_payout(
                withdrawal_id=withdrawal.pk,
            )

        withdrawal.refresh_from_db()
        return withdrawal

    # ---------------------------------------------------------
    # Withdrawal reservation tests
    # ---------------------------------------------------------

    def test_rider_withdrawal_reserves_wallet_balance(self):
        withdrawal = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("2500.00"),
        )

        self.wallet.refresh_from_db()

        self.assertEqual(
            withdrawal.status,
            RiderWithdrawal.Status.PENDING,
        )
        self.assertEqual(
            self.wallet.balance,
            Decimal("7500.00"),
        )
        self.assertIsNotNone(withdrawal.reservation_transaction)

        self.assertEqual(
            withdrawal.reservation_transaction.reference,
            f"RIDER-WD-RESERVE-{withdrawal.pk}",
        )

    def test_withdrawal_rejects_insufficient_wallet_balance(self):
        with self.assertRaises(Exception):
            RiderWithdrawalService.create_withdrawal(
                rider=self.rider,
                bank_account_id=self.bank_account.pk,
                amount=Decimal("15000.00"),
            )

        self.wallet.refresh_from_db()

        self.assertEqual(
            self.wallet.balance,
            Decimal("10000.00"),
        )
        self.assertEqual(RiderWithdrawal.objects.count(), 0)

    def test_admin_approval_changes_withdrawal_status(self):
        withdrawal = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("2000.00"),
        )

        approved = RiderWithdrawalService.approve_withdrawal(
            withdrawal_id=withdrawal.pk,
            reviewer=self.admin,
        )

        self.assertEqual(
            approved.status,
            RiderWithdrawal.Status.APPROVED,
        )
        self.assertEqual(approved.reviewed_by, self.admin)
        self.assertIsNotNone(approved.reviewed_at)

    def test_admin_rejection_releases_reserved_balance(self):
        withdrawal = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("3000.00"),
        )

        rejected = RiderWithdrawalService.reject_withdrawal(
            withdrawal_id=withdrawal.pk,
            reviewer=self.admin,
            reason="Withdrawal request rejected for testing.",
        )

        self.wallet.refresh_from_db()

        self.assertEqual(
            rejected.status,
            RiderWithdrawal.Status.REJECTED,
        )
        self.assertEqual(
            self.wallet.balance,
            Decimal("10000.00"),
        )
        self.assertIsNotNone(rejected.release_transaction)

    def test_rider_cannot_withdraw_from_another_riders_bank_account(self):
        other_bank_account = RiderBankAccount.objects.create(
            rider=self.other_rider,
            bank_name="Other Bank",
            bank_code="002",
            account_number="9876543210",
            account_name="Other Rider",
            recipient_code="RCP_other_rider",
            is_verified=True,
            is_active=True,
        )

        with self.assertRaises(Exception):
            RiderWithdrawalService.create_withdrawal(
                rider=self.rider,
                bank_account_id=other_bank_account.pk,
                amount=Decimal("1000.00"),
            )

        self.assertEqual(RiderWithdrawal.objects.count(), 0)

    # ---------------------------------------------------------
    # Payout initiation and reconciliation tests
    # ---------------------------------------------------------

    def test_payout_initiation_moves_withdrawal_to_processing(self):
        withdrawal = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("2500.00"),
        )

        RiderWithdrawalService.approve_withdrawal(
            withdrawal_id=withdrawal.pk,
            reviewer=self.admin,
        )

        with patch(
            "riders.withdrawal_services.PaystackClient.initiate_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "pending",
                    "transfer_code": "TRF_TEST_001",
                },
            },
        ) as mock_transfer:
            processing = RiderWithdrawalService.initiate_payout(
                withdrawal_id=withdrawal.pk,
            )

        processing.refresh_from_db()

        self.assertEqual(
            processing.status,
            RiderWithdrawal.Status.PROCESSING,
        )
        self.assertEqual(
            processing.paystack_transfer_code,
            "TRF_TEST_001",
        )
        self.assertTrue(processing.paystack_transfer_reference)
        mock_transfer.assert_called_once()

    def test_successful_reconciliation_completes_withdrawal(self):
        withdrawal = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("2500.00"),
        )

        RiderWithdrawalService.approve_withdrawal(
            withdrawal_id=withdrawal.pk,
            reviewer=self.admin,
        )

        with patch(
            "riders.withdrawal_services.PaystackClient.initiate_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "pending",
                    "transfer_code": "TRF_TEST_002",
                },
            },
        ):
            RiderWithdrawalService.initiate_payout(
                withdrawal_id=withdrawal.pk,
            )

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "success",
                    "transfer_code": "TRF_TEST_002",
                },
            },
        ) as mock_verify:
            completed = RiderWithdrawalService.reconcile_payout(
                withdrawal_id=withdrawal.pk,
            )

        completed.refresh_from_db()

        self.assertEqual(
            completed.status,
            RiderWithdrawal.Status.SUCCESS,
        )
        self.assertIsNotNone(completed.payout_completed_at)
        mock_verify.assert_called_once()

        self.wallet.refresh_from_db()
        self.assertEqual(
            self.wallet.balance,
            Decimal("7500.00"),
        )

    def test_failed_reconciliation_releases_reserved_balance(self):
        withdrawal = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("2500.00"),
        )

        RiderWithdrawalService.approve_withdrawal(
            withdrawal_id=withdrawal.pk,
            reviewer=self.admin,
        )

        with patch(
            "riders.withdrawal_services.PaystackClient.initiate_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "pending",
                    "transfer_code": "TRF_TEST_003",
                },
            },
        ):
            RiderWithdrawalService.initiate_payout(
                withdrawal_id=withdrawal.pk,
            )

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "failed",
                    "reason": "Transfer failed",
                },
            },
        ) as mock_verify:
            failed = RiderWithdrawalService.reconcile_payout(
                withdrawal_id=withdrawal.pk,
            )

        failed.refresh_from_db()

        self.assertEqual(
            failed.status,
            RiderWithdrawal.Status.FAILED,
        )
        self.assertTrue(failed.release_transaction_id)
        self.assertTrue(failed.failure_reason)

        self.wallet.refresh_from_db()
        self.assertEqual(
            self.wallet.balance,
            Decimal("10000.00"),
        )
        mock_verify.assert_called_once()

    def test_successful_reconciliation_is_idempotent(self):
        withdrawal = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("2500.00"),
        )

        RiderWithdrawalService.approve_withdrawal(
            withdrawal_id=withdrawal.pk,
            reviewer=self.admin,
        )

        with patch(
            "riders.withdrawal_services.PaystackClient.initiate_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "pending",
                    "transfer_code": "TRF_TEST_004",
                },
            },
        ):
            RiderWithdrawalService.initiate_payout(
                withdrawal_id=withdrawal.pk,
            )

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "success",
                    "transfer_code": "TRF_TEST_004",
                },
            },
        ) as mock_verify:
            first_result = RiderWithdrawalService.reconcile_payout(
                withdrawal_id=withdrawal.pk,
            )
            second_result = RiderWithdrawalService.reconcile_payout(
                withdrawal_id=withdrawal.pk,
            )

        self.assertEqual(
            first_result.status,
            RiderWithdrawal.Status.SUCCESS,
        )
        self.assertEqual(
            second_result.status,
            RiderWithdrawal.Status.SUCCESS,
        )
        mock_verify.assert_called_once()

        self.wallet.refresh_from_db()
        self.assertEqual(
            self.wallet.balance,
            Decimal("7500.00"),
        )

    # ---------------------------------------------------------
    # Paystack transfer webhook tests
    # ---------------------------------------------------------

    def test_transfer_success_webhook_completes_withdrawal(self):
        withdrawal = self._create_processing_withdrawal()

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "success",
                    "transfer_code": "TRF_WEBHOOK_TEST",
                },
            },
        ) as verify_mock:
            result = RiderWithdrawalService.handle_transfer_webhook(
                reference=withdrawal.paystack_transfer_reference,
                event_type="transfer.success",
            )

        withdrawal.refresh_from_db()

        self.assertEqual(
            withdrawal.status,
            RiderWithdrawal.Status.SUCCESS,
        )
        self.assertIsNotNone(withdrawal.payout_completed_at)
        self.assertEqual(
            result.status,
            RiderWithdrawal.Status.SUCCESS,
        )

        verify_mock.assert_called_once_with(
            reference=withdrawal.paystack_transfer_reference,
        )

        self.wallet.refresh_from_db()
        self.assertEqual(
            self.wallet.balance,
            Decimal("7500.00"),
        )

    def test_transfer_failed_webhook_releases_reserved_balance_once(self):
        withdrawal = self._create_processing_withdrawal()

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "failed",
                    "reason": "Transfer failed",
                },
            },
        ) as verify_mock:
            first_result = RiderWithdrawalService.handle_transfer_webhook(
                reference=withdrawal.paystack_transfer_reference,
                event_type="transfer.failed",
            )

            second_result = RiderWithdrawalService.handle_transfer_webhook(
                reference=withdrawal.paystack_transfer_reference,
                event_type="transfer.failed",
            )

        withdrawal.refresh_from_db()

        self.assertEqual(
            withdrawal.status,
            RiderWithdrawal.Status.FAILED,
        )
        self.assertIsNotNone(withdrawal.release_transaction_id)

        self.assertEqual(
            first_result.status,
            RiderWithdrawal.Status.FAILED,
        )
        self.assertIsNone(second_result)

        verify_mock.assert_called_once()

        self.wallet.refresh_from_db()
        self.assertEqual(
            self.wallet.balance,
            Decimal("10000.00"),
        )

    def test_duplicate_success_webhook_does_not_repeat_verification(self):
        withdrawal = self._create_processing_withdrawal()

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "success",
                    "transfer_code": "TRF_WEBHOOK_TEST",
                },
            },
        ) as verify_mock:
            first_result = RiderWithdrawalService.handle_transfer_webhook(
                reference=withdrawal.paystack_transfer_reference,
                event_type="transfer.success",
            )

            second_result = RiderWithdrawalService.handle_transfer_webhook(
                reference=withdrawal.paystack_transfer_reference,
                event_type="transfer.success",
            )

        self.assertEqual(
            first_result.status,
            RiderWithdrawal.Status.SUCCESS,
        )
        self.assertIsNone(second_result)

        verify_mock.assert_called_once()

        self.wallet.refresh_from_db()
        self.assertEqual(
            self.wallet.balance,
            Decimal("7500.00"),
        )

    def test_confirmed_reversal_after_success_releases_reserved_balance(self):
        withdrawal = self._create_processing_withdrawal()

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "success",
                    "transfer_code": "TRF_WEBHOOK_TEST",
                },
            },
        ):
            RiderWithdrawalService.handle_transfer_webhook(
                reference=withdrawal.paystack_transfer_reference,
                event_type="transfer.success",
            )

        withdrawal.refresh_from_db()

        self.assertEqual(
            withdrawal.status,
            RiderWithdrawal.Status.SUCCESS,
        )

        original_completed_at = withdrawal.payout_completed_at

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": "reversed",
                    "reason": "Beneficiary bank reversed transfer",
                    "transfer_code": "TRF_WEBHOOK_TEST",
                },
            },
        ) as verify_mock:
            RiderWithdrawalService.handle_transfer_webhook(
                reference=withdrawal.paystack_transfer_reference,
                event_type="transfer.reversed",
            )

        withdrawal.refresh_from_db()

        self.assertEqual(
            withdrawal.status,
            RiderWithdrawal.Status.FAILED,
        )
        self.assertIsNotNone(withdrawal.release_transaction_id)
        self.assertEqual(
            withdrawal.payout_completed_at,
            original_completed_at,
        )
        self.assertIn(
            "reversed",
            withdrawal.failure_reason.lower(),
        )

        verify_mock.assert_called_once_with(
            reference=withdrawal.paystack_transfer_reference,
        )

        self.wallet.refresh_from_db()
        self.assertEqual(
            self.wallet.balance,
            Decimal("10000.00"),
        )
    
    def test_reversal_status_is_normalized_before_completion(self):
        withdrawal = self._create_processing_withdrawal()

        # First confirm the payout succeeded.
        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {"status": "success"},
            },
        ):
            RiderWithdrawalService.handle_transfer_webhook(
                reference=withdrawal.paystack_transfer_reference,
                event_type="transfer.success",
            )

        withdrawal.refresh_from_db()
        self.assertEqual(
            withdrawal.status,
            RiderWithdrawal.Status.SUCCESS,
        )

        # Provider returns a valid reversal status with
        # uppercase characters and surrounding whitespace.
        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {
                    "status": " REVERSED ",
                    "reason": "Beneficiary bank reversed transfer",
                },
            },
        ):
            RiderWithdrawalService.handle_transfer_webhook(
                reference=withdrawal.paystack_transfer_reference,
                event_type="transfer.reversed",
            )

        withdrawal.refresh_from_db()

        self.assertEqual(
            withdrawal.status,
            RiderWithdrawal.Status.FAILED,
        )
        self.assertIsNotNone(withdrawal.release_transaction_id)

        self.wallet.refresh_from_db()
        self.assertEqual(
            self.wallet.balance,
            Decimal("10000.00"),
        )

    def test_unconfirmed_reversal_does_not_refund_successful_withdrawal(self):
        withdrawal = self._create_processing_withdrawal()

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {"status": "success"},
            },
        ):
            RiderWithdrawalService.handle_transfer_webhook(
                reference=withdrawal.paystack_transfer_reference,
                event_type="transfer.success",
            )

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {"status": "success"},
            },
        ):
            RiderWithdrawalService.handle_transfer_webhook(
                reference=withdrawal.paystack_transfer_reference,
                event_type="transfer.reversed",
            )

        withdrawal.refresh_from_db()

        self.assertEqual(
            withdrawal.status,
            RiderWithdrawal.Status.SUCCESS,
        )
        self.assertIsNone(withdrawal.release_transaction_id)

        self.wallet.refresh_from_db()
        self.assertEqual(
            self.wallet.balance,
            Decimal("7500.00"),
        )
    
    def test_duplicate_paystack_transfer_reference_is_rejected(self):
        from django.db import IntegrityError, transaction

        first = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("100.00"),
        )

        second = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("100.00"),
        )

        first.paystack_transfer_reference = "TEST-TRANSFER-UNIQUE"
        first.save(update_fields=["paystack_transfer_reference"])

        second.paystack_transfer_reference = "TEST-TRANSFER-UNIQUE"

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                second.save(
                    update_fields=["paystack_transfer_reference"],
                )

        second.refresh_from_db()

        self.assertEqual(
            second.paystack_transfer_reference,
            "",
        )
    
    def test_multiple_blank_paystack_transfer_references_are_allowed(self):
        first = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("100.00"),
        )

        second = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("100.00"),
        )

        first.refresh_from_db()
        second.refresh_from_db()

        self.assertEqual(first.paystack_transfer_reference, "")
        self.assertEqual(second.paystack_transfer_reference, "")

        self.assertEqual(
            RiderWithdrawal.objects.filter(
                pk__in=[first.pk, second.pk],
                paystack_transfer_reference="",
            ).count(),
            2,
        )


    # ---------------------------------------------------------
    # Automatic withdrawal reconciliation task
    # ---------------------------------------------------------

    def test_reconciliation_task_processes_stale_withdrawals(self):
        from riders.tasks import reconcile_pending_withdrawals

        withdrawal = self._create_processing_withdrawal()

        stale_time = timezone.now() - timedelta(minutes=10)

        RiderWithdrawal.objects.filter(
            pk=withdrawal.pk,
        ).update(updated_at=stale_time)

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
            return_value={
                "status": True,
                "data": {"status": "success"},
            },
        ) as mock_verify, patch(
            "riders.withdrawal_services.PaystackClient.initiate_transfer",
        ) as mock_initiate:

            result = reconcile_pending_withdrawals()

        withdrawal.refresh_from_db()

        self.assertEqual(
            withdrawal.status,
            RiderWithdrawal.Status.SUCCESS,
        )
        self.assertEqual(result["checked"], 1)
        self.assertEqual(result["succeeded"], 1)
        self.assertEqual(result["errors"], 0)

        mock_verify.assert_called_once_with(
            reference=withdrawal.paystack_transfer_reference,
        )
        mock_initiate.assert_not_called()

    def test_reconciliation_task_skips_recent_withdrawals(self):
        from riders.tasks import reconcile_pending_withdrawals

        withdrawal = self._create_processing_withdrawal()

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
        ) as mock_verify:

            result = reconcile_pending_withdrawals()

        withdrawal.refresh_from_db()

        self.assertEqual(
            withdrawal.status,
            RiderWithdrawal.Status.PROCESSING,
        )
        self.assertEqual(result["checked"], 0)
        mock_verify.assert_not_called()

    def test_reconciliation_task_skips_withdrawals_without_transfer_reference(
        self,
    ):
        from riders.tasks import reconcile_pending_withdrawals

        withdrawal = self._create_processing_withdrawal()

        stale_time = timezone.now() - timedelta(minutes=10)

        RiderWithdrawal.objects.filter(
            pk=withdrawal.pk,
        ).update(
            paystack_transfer_reference="",
            updated_at=stale_time,
        )

        with patch(
            "riders.withdrawal_services.PaystackClient.verify_transfer",
        ) as mock_verify:

            result = reconcile_pending_withdrawals()

        self.assertEqual(result["checked"], 0)
        mock_verify.assert_not_called()

    def test_reconciliation_task_continues_after_individual_failure(self):
        from riders.tasks import reconcile_pending_withdrawals

        first = self._create_processing_withdrawal()
        second = self._create_processing_withdrawal()

        stale_time = timezone.now() - timedelta(minutes=10)

        RiderWithdrawal.objects.filter(
            pk__in=[first.pk, second.pk],
        ).update(updated_at=stale_time)

        with patch(
            "riders.withdrawal_services.RiderWithdrawalService.reconcile_payout",
            side_effect=[
                Exception("Simulated Paystack verification failure"),
                second,
            ],
        ) as mock_reconcile:

            result = reconcile_pending_withdrawals()

        self.assertEqual(mock_reconcile.call_count, 2)
        self.assertEqual(result["checked"], 1)
        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["still_processing"], 1)

class RiderWithdrawalAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rider = User.objects.create_user(
            email="withdrawal-api-rider@example.com",
            phone_number="08066666661",
            password="TestPassword123!",
            role="RIDER",
        )
        cls.other_rider = User.objects.create_user(
            email="withdrawal-api-other@example.com",
            phone_number="08066666662",
            password="TestPassword123!",
            role="RIDER",
        )
        cls.customer = User.objects.create_user(
            email="withdrawal-api-customer@example.com",
            phone_number="08066666663",
            password="TestPassword123!",
            role="CUSTOMER",
        )
        cls.admin = User.objects.create_user(
            email="withdrawal-api-admin@example.com",
            phone_number="08066666664",
            password="TestPassword123!",
            role="ADMIN",
            is_staff=True,
        )

        for user in (cls.rider, cls.other_rider):
            profile, _ = RiderProfile.objects.get_or_create(user=user)
            profile.verification_status = "APPROVED"
            profile.save(update_fields=["verification_status"])

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.rider)

        self.wallet, _ = Wallet.objects.get_or_create(
            user=self.rider,
            defaults={"balance": Decimal("10000.00")},
        )
        self.wallet.balance = Decimal("10000.00")
        self.wallet.save(update_fields=["balance"])

        self.bank_account = RiderBankAccount.objects.create(
            rider=self.rider,
            bank_name="Test Bank",
            bank_code="001",
            account_number="0123456789",
            account_name="Test Rider",
            recipient_code="RCP_test_rider",
            is_verified=True,
            is_default=True,
            is_active=True,
        )

    def test_rider_can_list_bank_accounts_without_sensitive_data(self):
        response = self.client.get(
            reverse("riders:rider-bank-accounts"),
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        account_data = response.data[0]

        self.assertIn("masked_account_number", account_data)
        self.assertNotIn("account_number", account_data)
        self.assertNotIn("recipient_code", account_data)
        self.assertNotIn("0123456789", str(response.data))

    @patch("riders.withdrawal_views.PaystackClient.create_transfer_recipient")
    @patch("riders.withdrawal_views.PaystackClient.resolve_bank_account")
    def test_rider_can_register_verified_bank_account(
        self,
        mock_resolve,
        mock_recipient,
    ):
        mock_resolve.return_value = {
            "status": True,
            "data": {
                "account_number": "9876543210",
                "account_name": "Verified Rider",
            },
        }
        mock_recipient.return_value = {
            "status": True,
            "data": {
                "recipient_code": "RCP_verified_rider",
            },
        }

        payload = {
            "bank_name": "Another Test Bank",
            "bank_code": "002",
            "account_number": "9876543210",
        }

        response = self.client.post(
            reverse("riders:rider-bank-accounts"),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertIn("bank_account", response.data)

        account_data = response.data["bank_account"]

        self.assertEqual(
            account_data["account_name"],
            "Verified Rider",
        )
        self.assertTrue(account_data["is_verified"])
        self.assertNotIn("account_number", account_data)
        self.assertNotIn("recipient_code", account_data)
        self.assertNotIn("9876543210", str(response.data))

        mock_resolve.assert_called_once_with(
            account_number="9876543210",
            bank_code="002",
        )
        mock_recipient.assert_called_once()

        saved_account = RiderBankAccount.objects.get(
            rider=self.rider,
            account_number="9876543210",
        )
        self.assertEqual(
            saved_account.recipient_code,
            "RCP_verified_rider",
        )

    def test_non_rider_cannot_access_rider_bank_accounts(self):
        self.client.force_authenticate(user=self.customer)

        response = self.client.get(
            reverse("riders:rider-bank-accounts"),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_rider_can_create_withdrawal_and_view_history(self):
        payload = {
            "bank_account_id": str(self.bank_account.pk),
            "amount": "2500.00",
        }

        response = self.client.post(
            reverse("riders:rider-withdrawals"),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertIn("withdrawal", response.data)

        withdrawal_data = response.data["withdrawal"]

        self.assertEqual(
            withdrawal_data["status"],
            RiderWithdrawal.Status.PENDING,
        )
        self.assertEqual(
            Decimal(str(withdrawal_data["amount"])),
            Decimal("2500.00"),
        )

        self.wallet.refresh_from_db()
        self.assertEqual(
            self.wallet.balance,
            Decimal("7500.00"),
        )

        history_response = self.client.get(
            reverse("riders:rider-withdrawals"),
        )

        self.assertEqual(
            history_response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(len(history_response.data), 1)

    def test_rider_cannot_access_admin_withdrawal_actions(self):
        withdrawal = RiderWithdrawalService.create_withdrawal(
            rider=self.rider,
            bank_account_id=self.bank_account.pk,
            amount=Decimal("1000.00"),
        )

        response = self.client.post(
            reverse(
                "riders:admin-rider-withdrawal-action",
                kwargs={
                    "withdrawal_id": withdrawal.pk,
                    "action": "approve",
                },
            ),
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )