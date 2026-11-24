
import logging

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from vendors.models import (
    StoreManager,
    StoreManagerInvitation,
    VendorProfile,
    VendorStore,
)

from .models import (
    EmailOutbox,
    EmailVerification,
    PhoneOTP,
    User,
)
from .tasks import deliver_email_outbox
from .utils import send_sms, send_verification_email


logger = logging.getLogger(__name__)


class AccountService:

    @staticmethod
    def create_user(validated_data):
        """
        Create a regular account and its email verification record.

        Existing registration email behavior is preserved.
        """

        data = validated_data.copy()
        password = data.pop("password")

        user = User.objects.create_user(  # type: ignore
            password=password,
            **data,
        )

        verification = EmailVerification.objects.create(
            user=user,
        )

        try:
            send_verification_email(user, verification.token)
        except Exception:
            logger.exception(
                "Could not send email verification email to %s.",
                user.email,
            )

        return user

    @staticmethod
    def send_phone_otp(user):
        """
        Generate and send a new phone OTP.
        """

        PhoneOTP.objects.filter(
            user=user,
            is_used=False,
        ).delete()

        otp = PhoneOTP.objects.create(user=user)

        send_sms(user.phone_number, otp.code)

        return otp

    @staticmethod
    def _queue_outbox_delivery(outbox_id):
        """
        Best-effort immediate Celery dispatch.

        The database record remains PENDING if dispatch fails.
        The periodic sweep will pick it up later.
        """

        try:
            deliver_email_outbox.delay(str(outbox_id))  # type: ignore
        except Exception:
            logger.exception(
                "Could not queue email outbox record %s. "
                "The periodic sweep will retry it.",
                outbox_id,
            )

    @staticmethod
    def _validate_manager_user_uniqueness(email, phone_number):
        """
        Check whether the manager email or phone is already registered.
        """

        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError(
                {
                    "email": (
                        "An account with this email address already exists."
                    )
                }
            )

        if User.objects.filter(phone_number=phone_number).exists():
            raise ValidationError(
                {
                    "phone_number": (
                        "An account with this phone number already exists."
                    )
                }
            )

    @staticmethod
    def _create_manager_user(
        *,
        email,
        first_name,
        last_name,
        phone_number,
    ):
        """
        Create the inactive store-manager user.

        A nested transaction provides a savepoint so a concurrent
        uniqueness conflict does not invalidate the outer transaction.
        """

        try:
            with transaction.atomic():
                return User.objects.create_user(  # type: ignore
                    email=email,
                    first_name=first_name,
                    last_name=last_name,
                    phone_number=phone_number,
                    role=User.Roles.STORE_MANAGER,
                    password=None,
                    is_active=False,
                    is_email_verified=False,
                    is_phone_verified=False,
                )

        except IntegrityError:
            # Another request may have registered the same email
            # or phone after the initial uniqueness check.
            if User.objects.filter(email__iexact=email).exists():
                raise ValidationError(
                    {
                        "email": (
                            "An account with this email address "
                            "already exists."
                        )
                    }
                )

            if User.objects.filter(phone_number=phone_number).exists():
                raise ValidationError(
                    {
                        "phone_number": (
                            "An account with this phone number "
                            "already exists."
                        )
                    }
                )

            # The integrity error was caused by something other
            # than an email or phone uniqueness conflict.
            raise

    @staticmethod
    def create_store_manager_invitation(
        *,
        vendor_profile,
        store,
        created_by,
        email,
        first_name,
        last_name,
        phone_number,
    ):
        """
        Create a store-manager account and invitation.

        Only the owner of an approved vendor profile can create
        a manager for one of that vendor's active stores.

        The user, manager assignment, invitation and email outbox
        record are created in one database transaction.

        The manager sets their own password through the invitation.
        """

        normalized_email = User.objects.normalize_email( # type: ignore
            email
        ).strip()  # type: ignore

        if not normalized_email:
            raise ValidationError(
                {"email": "Manager email is required."}
            )

        if not phone_number:
            raise ValidationError(
                {"phone_number": "Manager phone number is required."}
            )

        with transaction.atomic():

            # Lock and re-fetch the vendor profile. Do not rely
            # exclusively on the potentially stale view instance.
            try:
                locked_vendor = (
                    VendorProfile.objects
                    .select_for_update()
                    .get(pk=vendor_profile.pk)
                )
            except VendorProfile.DoesNotExist:
                raise ValidationError(
                    "The vendor profile could not be found."
                )

            if locked_vendor.user_id != created_by.pk: # type: ignore
                raise PermissionDenied(
                    "You can only create store managers for "
                    "your own vendor account."
                )

            if (
                locked_vendor.verification_status
                != VendorProfile.VerificationStatus.APPROVED
            ):
                raise ValidationError(
                    "Your vendor account must be approved before "
                    "creating store managers."
                )

            # Lock and re-fetch the store, verifying ownership
            # against the locked vendor profile.
            try:
                locked_store = (
                    VendorStore.objects
                    .select_for_update()
                    .get(
                        pk=store.pk,
                        vendor_id=locked_vendor.pk, # type: ignore
                    )
                )
            except VendorStore.DoesNotExist:
                raise PermissionDenied(
                    "You can only assign a manager to a store "
                    "owned by your vendor account."
                )

            if not locked_store.is_active:
                raise ValidationError(
                    "A store manager cannot be assigned to an inactive store."
                )

            # A store may have only one current assignment.
            # Suspended assignments also reserve the store under
            # the existing conditional unique constraint.
            existing_assignment = StoreManager.objects.filter(
                store=locked_store,
                status__in=[
                    StoreManager.Status.ACTIVE,
                    StoreManager.Status.SUSPENDED,
                ],
            ).exists()

            if existing_assignment:
                raise ValidationError(
                    "This store already has a current manager assignment."
                )

            # Check uniqueness inside the transaction as well.
            AccountService._validate_manager_user_uniqueness(
                normalized_email,
                phone_number,
            )

            manager_user = AccountService._create_manager_user(
                email=normalized_email,
                first_name=first_name,
                last_name=last_name,
                phone_number=phone_number,
            )

            manager = StoreManager.objects.create(
                vendor=locked_vendor,
                store=locked_store,
                user=manager_user,
                created_by=created_by,
                status=StoreManager.Status.ACTIVE,
            )

            invitation = StoreManagerInvitation.objects.create(
                manager=manager,
            )

            invitation_url = (
                f"{settings.FRONTEND_URL.rstrip('/')}"
                f"/store-manager/accept-invitation/"
                f"{invitation.token}/"
            )

            subject = "Your SolidTrack Store Manager Invitation"

            message = (
                f"Hello {manager_user.first_name},\n\n"
                "You have been invited to manage a store on SolidTrack.\n\n"
                "To accept your invitation and set your account password, "
                "open the link below:\n\n"
                f"{invitation_url}\n\n"
                "This invitation expires in 24 hours and can only be used once.\n\n"
                "If you were not expecting this invitation, you can ignore "
                "this email."
            )

            outbox = EmailOutbox.objects.create(
                recipient_email=manager_user.email,
                subject=subject,
                body=message,
            )

            # Dispatch only after the database transaction commits.
            # If dispatch fails, the periodic sweep recovers the
            # still-pending outbox record.
            transaction.on_commit(
                lambda outbox_id=outbox.pk: (
                    AccountService._queue_outbox_delivery(outbox_id)
                )
            )

        return {
            "user": manager_user,
            "manager": manager,
            "invitation": invitation,
            "outbox": outbox,
        }
