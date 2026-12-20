
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import EmailOutbox, User
from accounts.services import AccountService
from accounts.tasks import deliver_email_outbox, sweep_email_outbox

from vendors.models import (
    StoreManager,
    StoreManagerInvitation,
    VendorProfile,
    VendorStore,
)

from django.contrib import admin
from django.test import RequestFactory

from accounts.admin import CustomUserAdmin
from administration.models import ActivityLog
from wallet.models import WalletTransaction


class StoreManagerTestMixin:
    """Shared fixtures for Store Manager tests."""

    def create_user(
        self,
        email,
        role=User.Roles.CUSTOMER,
        password="ExistingPassword123!",
        **extra_fields,
    ):
        return User.objects.create_user(
            email=email,
            password=password,
            first_name=extra_fields.pop("first_name", "Test"),
            last_name=extra_fields.pop("last_name", "User"),
            phone_number=extra_fields.pop(
                "phone_number",
                f"080{User.objects.count() + 1:08d}",
            ),
            role=role,
            **extra_fields,
        )

    def create_approved_vendor(self):
        # VendorProfile is automatically created by the User post_save
        # signal. Use a unique email for every vendor fixture.
        suffix = User.objects.count() + 1

        owner = self.create_user(
            f"vendor{suffix}@example.com",
            role=User.Roles.VENDOR,
        )

        approver = self.create_user(
            f"approver{suffix}@example.com",
            role=User.Roles.ADMIN,
            is_staff=True,
            is_superuser=True,
        )

        vendor = owner.vendor_profile
        vendor.company_name = "Test Vendor Company"
        vendor.verification_status = "APPROVED"
        vendor.approved_by = approver
        vendor.approved_at = timezone.now()
        vendor.save(full_clean=True)

        return owner, vendor

    def create_store(self, vendor, **overrides):
        data = {
            "vendor": vendor,
            "name": "Test Store",
            "slug": "test-store",
            "address_line_1": "12 Test Street",
            "city": "Lagos",
            "state": "Lagos",
            "latitude": Decimal("6.524400"),
            "longitude": Decimal("3.379200"),
        }
        data.update(overrides)

        return VendorStore.objects.create(**data)

    def create_manager_assignment(
        self,
        vendor,
        store,
        created_by,
        email="manager@example.com",
        **overrides,
    ):
        manager_user = self.create_user(
            email,
            role=User.Roles.STORE_MANAGER,
            is_active=False,
        )
        manager_user.set_unusable_password()
        manager_user.save(update_fields=["password"])

        data = {
            "vendor": vendor,
            "store": store,
            "user": manager_user,
            "created_by": created_by,
            "status": "ACTIVE",
        }
        data.update(overrides)

        manager = StoreManager.objects.create(**data)

        return manager_user, manager

    def create_pending_vendor(self, email="pendingvendor@example.com"):
        # The User post_save signal has already created this profile.
        owner = self.create_user(
            email,
            role=User.Roles.VENDOR,
        )

        vendor = owner.vendor_profile
        vendor.company_name = "Pending Vendor"
        vendor.verification_status = "PENDING"
        vendor.save(full_clean=True)

        return owner, vendor


class StoreManagerServiceTests(StoreManagerTestMixin, TestCase):

    def setUp(self):
        self.owner, self.vendor = self.create_approved_vendor()
        self.store = self.create_store(self.vendor)

    @patch("accounts.services.deliver_email_outbox.delay")
    def test_invitation_creates_inactive_manager_and_outbox(
        self,
        dispatch,
    ):
        with self.captureOnCommitCallbacks(execute=True):
            result = AccountService.create_store_manager_invitation(
                vendor_profile=self.vendor,
                store=self.store,
                created_by=self.owner,
                email="newmanager@example.com",
                first_name="New",
                last_name="Manager",
                phone_number="08012345678",
            )

        manager_user = result["user"]
        manager = result["manager"]
        invitation = result["invitation"]
        outbox = result["outbox"]

        self.assertEqual(manager_user.email, "newmanager@example.com")
        self.assertEqual(manager_user.role, User.Roles.STORE_MANAGER)
        self.assertFalse(manager_user.is_active)
        self.assertFalse(manager_user.is_email_verified)
        self.assertFalse(manager_user.has_usable_password())

        self.assertEqual(manager.vendor, self.vendor)
        self.assertEqual(manager.store, self.store)
        self.assertEqual(manager.created_by, self.owner)
        self.assertEqual(manager.status, "ACTIVE")

        self.assertFalse(invitation.is_accepted)
        self.assertFalse(invitation.is_expired)
        self.assertTrue(invitation.is_valid)

        self.assertEqual(outbox.recipient_email, manager_user.email)
        self.assertEqual(outbox.status, "PENDING")

        dispatch.assert_called_once_with(str(outbox.pk))

    @patch("accounts.services.deliver_email_outbox.delay")
    def test_invitation_email_is_normalized(self, dispatch):
        with self.captureOnCommitCallbacks(execute=True):
            result = AccountService.create_store_manager_invitation(
                vendor_profile=self.vendor,
                store=self.store,
                created_by=self.owner,
                email="  NEWMANAGER@example.com  ",
                first_name="New",
                last_name="Manager",
                phone_number="08012345678",
            )

        self.assertEqual(
            result["user"].email,
            "newmanager@example.com",
        )

    def test_unapproved_vendor_cannot_create_manager(self):
        pending_owner, pending_vendor = self.create_pending_vendor()

        pending_store = self.create_store(
            pending_vendor,
            name="Pending Store",
            slug="pending-store",
        )

        with self.assertRaises(ValidationError):
            AccountService.create_store_manager_invitation(
                vendor_profile=pending_vendor,
                store=pending_store,
                created_by=pending_owner,
                email="manager@example.com",
                first_name="Test",
                last_name="Manager",
                phone_number="08012345678",
            )

    def test_non_owner_cannot_create_manager_for_vendor(self):
        another_owner = self.create_user(
            "anotherowner@example.com",
            role=User.Roles.VENDOR,
        )

        with self.assertRaises(PermissionDenied):
            AccountService.create_store_manager_invitation(
                vendor_profile=self.vendor,
                store=self.store,
                created_by=another_owner,
                email="manager@example.com",
                first_name="Test",
                last_name="Manager",
                phone_number="08012345678",
            )

    def test_store_from_another_vendor_is_rejected(self):
        another_owner, another_vendor = self.create_approved_vendor()
        another_store = self.create_store(
            another_vendor,
            name="Another Store",
            slug="another-store",
        )

        with self.assertRaises(PermissionDenied):
            AccountService.create_store_manager_invitation(
                vendor_profile=self.vendor,
                store=another_store,
                created_by=self.owner,
                email="manager@example.com",
                first_name="Test",
                last_name="Manager",
                phone_number="08012345678",
            )

    def test_inactive_store_cannot_receive_manager(self):
        self.store.is_active = False
        self.store.save()

        with self.assertRaises(ValidationError):
            AccountService.create_store_manager_invitation(
                vendor_profile=self.vendor,
                store=self.store,
                created_by=self.owner,
                email="manager@example.com",
                first_name="Test",
                last_name="Manager",
                phone_number="08012345678",
            )

    def test_duplicate_email_is_rejected(self):
        self.create_user("existing@example.com")

        with self.assertRaises(ValidationError):
            AccountService.create_store_manager_invitation(
                vendor_profile=self.vendor,
                store=self.store,
                created_by=self.owner,
                email="existing@example.com",
                first_name="Test",
                last_name="Manager",
                phone_number="08012345678",
            )

    def test_duplicate_phone_number_is_rejected(self):
        self.create_user(
            "existing@example.com",
            phone_number="08012345678",
        )

        with self.assertRaises(ValidationError):
            AccountService.create_store_manager_invitation(
                vendor_profile=self.vendor,
                store=self.store,
                created_by=self.owner,
                email="newmanager@example.com",
                first_name="Test",
                last_name="Manager",
                phone_number="08012345678",
            )

    def test_existing_active_manager_blocks_new_assignment(self):
        self.create_manager_assignment(
            self.vendor,
            self.store,
            self.owner,
        )

        with self.assertRaises(ValidationError):
            AccountService.create_store_manager_invitation(
                vendor_profile=self.vendor,
                store=self.store,
                created_by=self.owner,
                email="secondmanager@example.com",
                first_name="Second",
                last_name="Manager",
                phone_number="08012345678",
            )

    def test_existing_suspended_manager_blocks_new_assignment(self):
        manager_user, manager = self.create_manager_assignment(
            self.vendor,
            self.store,
            self.owner,
        )

        manager.status = "SUSPENDED"
        manager.deactivated_at = timezone.now()
        manager.save()

        with self.assertRaises(ValidationError):
            AccountService.create_store_manager_invitation(
                vendor_profile=self.vendor,
                store=self.store,
                created_by=self.owner,
                email="secondmanager@example.com",
                first_name="Second",
                last_name="Manager",
                phone_number="08012345678",
            )


class StoreManagerAPITests(StoreManagerTestMixin, TestCase):

    def setUp(self):
        self.client = APIClient()
        self.owner, self.vendor = self.create_approved_vendor()
        self.store = self.create_store(self.vendor)

        self.create_url = reverse("create_store_manager")

    @patch("accounts.services.deliver_email_outbox.delay")
    def test_vendor_can_create_store_manager_invitation(
        self,
        dispatch,
    ):
        self.client.force_authenticate(self.owner)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.create_url,
                {
                    "store": str(self.store.pk),
                    "email": "manager@example.com",
                    "first_name": "Store",
                    "last_name": "Manager",
                    "phone_number": "08012345678",
                },
                format="json",
            )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertTrue(response.data["success"])

        self.assertEqual(
            response.data["store_manager"]["email"],
            "manager@example.com",
        )

        self.assertTrue(
            StoreManager.objects.filter(
                store=self.store,
                user__email="manager@example.com",
            ).exists()
        )

        dispatch.assert_called_once()

    def test_unauthenticated_user_cannot_create_manager(self):
        response = self.client.post(
            self.create_url,
            {
                "store": str(self.store.pk),
                "email": "manager@example.com",
                "first_name": "Store",
                "last_name": "Manager",
                "phone_number": "08012345678",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_non_vendor_cannot_create_manager(self):
        customer = self.create_user("customer@example.com")
        self.client.force_authenticate(customer)

        response = self.client.post(
            self.create_url,
            {
                "store": str(self.store.pk),
                "email": "manager@example.com",
                "first_name": "Store",
                "last_name": "Manager",
                "phone_number": "08012345678",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_unapproved_vendor_cannot_create_manager(self):
        pending_owner, pending_vendor = self.create_pending_vendor(
            "pending@example.com",
        )

        self.client.force_authenticate(pending_owner)

        response = self.client.post(
            self.create_url,
            {
                "store": str(self.store.pk),
                "email": "manager@example.com",
                "first_name": "Store",
                "last_name": "Manager",
                "phone_number": "08012345678",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_vendor_cannot_select_another_vendors_store(self):
        another_owner, another_vendor = self.create_approved_vendor()
        another_store = self.create_store(
            another_vendor,
            name="Another Store",
            slug="another-store",
        )

        self.client.force_authenticate(self.owner)

        response = self.client.post(
            self.create_url,
            {
                "store": str(another_store.pk),
                "email": "manager@example.com",
                "first_name": "Store",
                "last_name": "Manager",
                "phone_number": "08012345678",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_duplicate_email_is_rejected_by_serializer(self):
        self.create_user("existing@example.com")
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            self.create_url,
            {
                "store": str(self.store.pk),
                "email": "existing@example.com",
                "first_name": "Store",
                "last_name": "Manager",
                "phone_number": "08012345678",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_invitation_acceptance_activates_manager_account(self):
        manager_user, manager = self.create_manager_assignment(
            self.vendor,
            self.store,
            self.owner,
        )

        invitation = StoreManagerInvitation.objects.create(
            manager=manager,
        )

        url = reverse(
            "accept_store_manager_invitation",
            kwargs={"token": invitation.token},
        )

        response = self.client.post(
            url,
            {
                "password": "Zx9!qL4#vN8@pR2",
                "confirm_password": "Zx9!qL4#vN8@pR2",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        manager_user.refresh_from_db()
        invitation.refresh_from_db()

        self.assertTrue(manager_user.is_active)
        self.assertTrue(manager_user.is_email_verified)
        self.assertTrue(manager_user.has_usable_password())
        self.assertTrue(
            manager_user.check_password("Zx9!qL4#vN8@pR2")
        )
        self.assertTrue(invitation.is_accepted)

    def test_invitation_cannot_be_accepted_twice(self):
        manager_user, manager = self.create_manager_assignment(
            self.vendor,
            self.store,
            self.owner,
        )

        invitation = StoreManagerInvitation.objects.create(
            manager=manager,
        )

        url = reverse(
            "accept_store_manager_invitation",
            kwargs={"token": invitation.token},
        )

        payload = {
            "password": "Zx9!qL4#vN8@pR2",
            "confirm_password": "Zx9!qL4#vN8@pR2",
        }

        first_response = self.client.post(
            url,
            payload,
            format="json",
        )

        second_response = self.client.post(
            url,
            payload,
            format="json",
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            second_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_expired_invitation_is_rejected(self):
        manager_user, manager = self.create_manager_assignment(
            self.vendor,
            self.store,
            self.owner,
        )

        invitation = StoreManagerInvitation.objects.create(
            manager=manager,
            expires_at=timezone.now() - timedelta(minutes=1),
        )

        url = reverse(
            "accept_store_manager_invitation",
            kwargs={"token": invitation.token},
        )

        response = self.client.post(
            url,
            {
                "password": "Zx9!qL4#vN8@pR2",
                "confirm_password": "Zx9!qL4#vN8@pR2",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        manager_user.refresh_from_db()
        self.assertFalse(manager_user.is_active)

    def test_unknown_invitation_token_returns_not_found(self):
        url = reverse(
            "accept_store_manager_invitation",
            kwargs={"token": uuid.uuid4()},
        )

        response = self.client.post(
            url,
            {
                "password": "Zx9!qL4#vN8@pR2",
                "confirm_password": "Zx9!qL4#vN8@pR2",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_mismatched_password_confirmation_is_rejected(self):
        manager_user, manager = self.create_manager_assignment(
            self.vendor,
            self.store,
            self.owner,
        )

        invitation = StoreManagerInvitation.objects.create(
            manager=manager,
        )

        url = reverse(
            "accept_store_manager_invitation",
            kwargs={"token": invitation.token},
        )

        response = self.client.post(
            url,
            {
                "password": "Zx9!qL4#vN8@pR2",
                "confirm_password": "DifferentPassword123!",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        manager_user.refresh_from_db()
        self.assertFalse(manager_user.is_active)


class EmailOutboxTaskTests(TestCase):

    def create_outbox(self, **overrides):
        data = {
            "recipient_email": "recipient@example.com",
            "subject": "Test email",
            "body": "Test email body",
            "status": "PENDING",
            "attempts": 0,
            "max_attempts": 5,
            "next_attempt_at": timezone.now(),
        }
        data.update(overrides)

        return EmailOutbox.objects.create(**data)

    @patch("accounts.tasks.send_mail", return_value=1)
    def test_delivery_marks_outbox_as_sent(self, send_mail_mock):
        outbox = self.create_outbox()

        deliver_email_outbox.run(str(outbox.pk))

        outbox.refresh_from_db()

        self.assertEqual(outbox.status, "SENT")
        self.assertEqual(outbox.attempts, 1)
        self.assertIsNotNone(outbox.sent_at)
        self.assertIsNone(outbox.locked_at)
        self.assertEqual(outbox.last_error, "")

        send_mail_mock.assert_called_once()

    @patch(
        "accounts.tasks.send_mail",
        side_effect=RuntimeError("SMTP unavailable"),
    )
    def test_delivery_failure_schedules_retry(self, send_mail_mock):
        outbox = self.create_outbox()

        deliver_email_outbox.run(str(outbox.pk))

        outbox.refresh_from_db()

        self.assertEqual(outbox.status, "PENDING")
        self.assertEqual(outbox.attempts, 1)
        self.assertIsNone(outbox.locked_at)
        self.assertIn("SMTP unavailable", outbox.last_error)

        self.assertGreater(
            outbox.next_attempt_at,
            outbox.last_attempt_at,
        )

        send_mail_mock.assert_called_once()

    @patch("accounts.tasks.send_mail")
    def test_delivery_marks_exhausted_outbox_as_failed(
        self,
        send_mail_mock,
    ):
        outbox = self.create_outbox(
            attempts=5,
            max_attempts=5,
        )

        deliver_email_outbox.run(str(outbox.pk))

        outbox.refresh_from_db()

        self.assertEqual(outbox.status, "FAILED")
        self.assertEqual(outbox.attempts, 5)
        send_mail_mock.assert_not_called()

    @patch("accounts.tasks.send_mail")
    def test_future_pending_outbox_is_not_delivered(
        self,
        send_mail_mock,
    ):
        outbox = self.create_outbox(
            next_attempt_at=timezone.now() + timedelta(hours=1),
        )

        deliver_email_outbox.run(str(outbox.pk))

        outbox.refresh_from_db()

        self.assertEqual(outbox.status, "PENDING")
        self.assertEqual(outbox.attempts, 0)
        send_mail_mock.assert_not_called()

    @patch("accounts.tasks.deliver_email_outbox.delay")
    def test_sweep_recovers_stale_processing_record(
        self,
        dispatch,
    ):
        outbox = self.create_outbox(
            status="PROCESSING",
            attempts=1,
            locked_at=timezone.now() - timedelta(minutes=16),
        )

        sweep_email_outbox.run()

        outbox.refresh_from_db()

        self.assertEqual(outbox.status, "PENDING")
        self.assertIsNone(outbox.locked_at)

        dispatch.assert_called_once_with(str(outbox.pk))

    @patch("accounts.tasks.deliver_email_outbox.delay")
    def test_sweep_dispatches_due_pending_records(
        self,
        dispatch,
    ):
        outbox = self.create_outbox()

        sweep_email_outbox.run()

        dispatch.assert_called_once_with(str(outbox.pk))

    @patch(
        "accounts.tasks.deliver_email_outbox.delay",
        side_effect=RuntimeError("Broker unavailable"),
    )
    def test_sweep_dispatch_failure_does_not_delete_outbox(
        self,
        dispatch,
    ):
        outbox = self.create_outbox()

        sweep_email_outbox.run()

        outbox.refresh_from_db()

        self.assertEqual(outbox.status, "PENDING")
        self.assertEqual(outbox.attempts, 0)
        dispatch.assert_called_once_with(str(outbox.pk))



class UserAnonymizationAdminTests(TestCase):

    def setUp(self):
        self.request_factory = RequestFactory()

        self.admin_user = User.objects.create_user(
            email="admin@example.com",
            password="AdminPassword123!",
            phone_number="08090000001",
            first_name="System",
            last_name="Administrator",
            is_staff=True,
            is_superuser=True,
        )

        self.target_user = User.objects.create_user(
            email="customer@example.com",
            password="CustomerPassword123!",
            phone_number="08090000002",
            first_name="John",
            last_name="Customer",
        )

        self.model_admin = CustomUserAdmin(User, admin.site)

    def run_anonymization(self, user):
        request = self.request_factory.post(
            "/admin/accounts/user/"
        )
        request.user = self.admin_user

        queryset = User.objects.filter(pk=user.pk)

        # Avoid requiring Django's message storage in this direct
        # admin-action test.
        with patch.object(self.model_admin, "message_user"):
            self.model_admin.anonymize_selected_users(
                request,
                queryset,
            )

    def test_anonymization_preserves_wallet_and_transactions(self):
        wallet = self.target_user.wallet
        wallet.balance = Decimal("1250.50")
        wallet.save(update_fields=["balance"])

        transaction_record = WalletTransaction.objects.create(
            wallet=wallet,
            transaction_type=WalletTransaction.TransactionType.CREDIT,
            amount=Decimal("1250.50"),
            balance_before=Decimal("0.00"),
            balance_after=Decimal("1250.50"),
            reference="ANONYMIZATION-TEST-001",
            description="Test wallet credit",
            status=WalletTransaction.Status.SUCCESS,
        )

        original_email = self.target_user.email
        original_phone = self.target_user.phone_number
        original_wallet_id = wallet.pk

        self.run_anonymization(self.target_user)

        self.target_user.refresh_from_db()
        wallet.refresh_from_db()
        transaction_record.refresh_from_db()

        # Account must be anonymised and deactivated.
        self.assertNotEqual(
            self.target_user.email,
            original_email,
        )
        self.assertNotEqual(
            self.target_user.phone_number,
            original_phone,
        )
        self.assertEqual(
            self.target_user.first_name,
            "Anonymized",
        )
        self.assertEqual(
            self.target_user.last_name,
            "User",
        )
        self.assertFalse(self.target_user.is_active)

        # The original wallet must remain intact.
        self.assertEqual(
            self.target_user.wallet.pk,
            original_wallet_id,
        )
        self.assertEqual(
            wallet.balance,
            Decimal("1250.50"),
        )

        # The original transaction must remain intact.
        self.assertEqual(
            WalletTransaction.objects.filter(
                wallet=wallet,
            ).count(),
            1,
        )
        self.assertEqual(
            transaction_record.reference,
            "ANONYMIZATION-TEST-001",
        )
        self.assertEqual(
            transaction_record.amount,
            Decimal("1250.50"),
        )
        self.assertEqual(
            transaction_record.balance_before,
            Decimal("0.00"),
        )
        self.assertEqual(
            transaction_record.balance_after,
            Decimal("1250.50"),
        )

    def test_original_email_and_phone_can_be_reused(self):
        original_email = self.target_user.email
        original_phone = self.target_user.phone_number

        self.run_anonymization(self.target_user)

        self.target_user.refresh_from_db()

        new_user = User.objects.create_user(
            email=original_email,
            password="NewCustomerPassword123!",
            phone_number=original_phone,
            first_name="John",
            last_name="Customer",
        )

        self.assertNotEqual(
            new_user.pk,
            self.target_user.pk,
        )

        self.assertEqual(
            new_user.email,
            original_email,
        )
        self.assertEqual(
            new_user.phone_number,
            original_phone,
        )

        # The new registration receives its own wallet.
        self.assertNotEqual(
            new_user.wallet.pk,
            self.target_user.wallet.pk,
        )

    def test_anonymization_creates_administration_activity_log(self):
        self.run_anonymization(self.target_user)

        log = ActivityLog.objects.get(
            action="USER_ANONYMIZED",
            target_entity_id=str(self.target_user.pk),
        )

        self.assertEqual(
            log.actor,
            self.admin_user,
        )
        self.assertEqual(
            log.category,
            "USER_MANAGEMENT",
        )
        self.assertEqual(
            log.target_entity_type,
            "User",
        )
        self.assertTrue(
            any(
                item["field"] == "wallet_and_financial_records"
                and item["operation"] == "preserved"
                for item in log.changes
            )
        )

    def test_superuser_account_cannot_be_anonymized(self):
        protected_user = User.objects.create_user(
            email="protected@example.com",
            password="ProtectedPassword123!",
            phone_number="08090000003",
            is_staff=True,
            is_superuser=True,
        )

        original_email = protected_user.email
        original_phone = protected_user.phone_number

        self.run_anonymization(protected_user)

        protected_user.refresh_from_db()

        self.assertEqual(
            protected_user.email,
            original_email,
        )
        self.assertEqual(
            protected_user.phone_number,
            original_phone,
        )
        self.assertTrue(protected_user.is_active)
        self.assertTrue(protected_user.is_superuser)

        self.assertFalse(
            ActivityLog.objects.filter(
                action="USER_ANONYMIZED",
                target_entity_id=str(protected_user.pk),
            ).exists()
        )
