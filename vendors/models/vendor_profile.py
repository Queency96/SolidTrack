import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from common.models import TimeStampedModel


def store_manager_invitation_expiry():
    return timezone.now() + timedelta(hours=24)


# ======================================================
# VendorProfile
# ======================================================

class VendorProfile(TimeStampedModel):

    class VerificationStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="vendor_profile",
    )

    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_vendors",
    )

    approved_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    rejection_reason = models.TextField(
        blank=True,
        default="",
    )

    company_name = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )

    business_registration_number = models.CharField(
        max_length=100,
        blank=True,
        default="",
    )

    tax_number = models.CharField(
        max_length=100,
        blank=True,
        default="",
    )

    company_logo = models.ImageField(
        upload_to="vendors/",
        blank=True,
        null=True,
    )

    verification_status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING,
        db_index=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.company_name

    def clean(self):
        if self.verification_status == self.VerificationStatus.APPROVED:
            if not self.company_name.strip():
                raise ValidationError({
                    "company_name": (
                        "Company name is required before approval."
                    )
                })

            if self.approved_at is None:
                raise ValidationError({
                    "approved_at": (
                        "Approved vendors require an approval timestamp."
                    )
                })

            if self.approved_by_id is None: # type: ignore
                raise ValidationError({
                    "approved_by": (
                        "Approved vendors require an approver."
                    )
                })

        if self.verification_status == self.VerificationStatus.REJECTED:
            if not self.rejection_reason.strip():
                raise ValidationError({
                    "rejection_reason": (
                        "Rejected vendors require a rejection reason."
                    )
                })

    def save(self, *args, **kwargs):
        if self._state.adding or kwargs.pop("full_clean", False):
            self.full_clean()

        super().save(*args, **kwargs)


# ======================================================
# StoreManager
# ======================================================

class StoreManager(TimeStampedModel):
    """
    Represents a manager account created by a vendor
    to manage one of the vendor's stores.

    Business rules:
        - Only an approved vendor can create a manager.
        - Each store can have only one current manager assignment.
        - Previous inactive assignments are retained as history.
        - Each manager account belongs to one manager profile.
        - A manager cannot manage another vendor's store.
        - A manager cannot create another manager account.
        - Deactivation does not delete the User account.
    """

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        INACTIVE = "INACTIVE", "Inactive"
        SUSPENDED = "SUSPENDED", "Suspended"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    vendor = models.ForeignKey(
        "vendors.VendorProfile",
        on_delete=models.CASCADE,
        related_name="store_managers",
    )

    store = models.ForeignKey(
        "vendors.VendorStore",
        on_delete=models.CASCADE,
        related_name="manager_assignments",
    )

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="store_manager_profile",
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_store_managers",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )

    assigned_at = models.DateTimeField(
        auto_now_add=True,
    )

    deactivated_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["vendor", "status"],
            ),
            models.Index(
                fields=["store", "status"],
            ),
        ]

        constraints = [
            models.UniqueConstraint(
                fields=["store"],
                condition=models.Q(
                    status__in=["ACTIVE", "SUSPENDED"]
                ),
                name="uniq_current_store_mgr",
            ),
        ]

    def __str__(self):
        return (
            f"{self.user.get_full_name()} - "
            f"{self.store.name}"
        )

    def clean(self):
        super().clean()

        errors = {}

        if self.vendor_id: # type: ignore
            if (
                self.vendor.verification_status
                != VendorProfile.VerificationStatus.APPROVED
            ):
                errors["vendor"] = (
                    "Only approved vendors can create "
                    "store manager accounts."
                )

        if (
            self.vendor_id # type: ignore
            and self.store_id # type: ignore
            and self.store.vendor_id != self.vendor_id # type: ignore
        ):
            errors["store"] = (
                "This store does not belong to the "
                "selected vendor."
            )

        if self.user_id: # type: ignore
            if self.user.role != self.user.Roles.STORE_MANAGER:
                errors["user"] = (
                    "The assigned user must have the "
                    "STORE_MANAGER role."
                )

        if (
            self.vendor_id # type: ignore
            and self.created_by_id # type: ignore
            and self.created_by_id != self.vendor.user_id # type: ignore
        ):
            errors["created_by"] = (
                "Only the owning vendor can create "
                "this store manager account."
            )

        if self.status == self.Status.ACTIVE:
            if self.deactivated_at is not None:
                errors["deactivated_at"] = (
                    "An active manager cannot have "
                    "a deactivation timestamp."
                )

        if (
            self.status in [
                self.Status.INACTIVE,
                self.Status.SUSPENDED,
            ]
            and self.deactivated_at is None
        ):
            errors["deactivated_at"] = (
                "Inactive or suspended managers "
                "must have a deactivation timestamp."
            )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self._state.adding or kwargs.pop("full_clean", False):
            self.full_clean()

        super().save(*args, **kwargs)

    @property
    def is_active(self):
        return (
            self.status == self.Status.ACTIVE
            and self.user.is_active
            and self.store.is_active
        )

    def deactivate(self):
        self.status = self.Status.INACTIVE
        self.deactivated_at = timezone.now()

        self.save(
            update_fields=[
                "status",
                "deactivated_at",
                "updated_at",
            ],
        )

        return self

    def suspend(self):
        self.status = self.Status.SUSPENDED
        self.deactivated_at = timezone.now()

        self.save(
            update_fields=[
                "status",
                "deactivated_at",
                "updated_at",
            ],
        )

        return self

    def reactivate(self):
        self.status = self.Status.ACTIVE
        self.deactivated_at = None

        self.save(
            update_fields=[
                "status",
                "deactivated_at",
                "updated_at",
            ],
        )

        return self


# ======================================================
# StoreManagerInvitation
# ======================================================

class StoreManagerInvitation(TimeStampedModel):
    """
    Single-use invitation sent to a store manager's
    personal email address.

    The invited user remains inactive until the invitation
    is accepted and their password is set.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    manager = models.OneToOneField(
        StoreManager,
        on_delete=models.CASCADE,
        related_name="invitation",
    )

    token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    expires_at = models.DateTimeField(
        default=store_manager_invitation_expiry,
        db_index=True,
    )

    accepted_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"Invitation for {self.manager.user.email}"
        )

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @property
    def is_accepted(self):
        return self.accepted_at is not None

    @property
    def is_valid(self):
        return (
            not self.is_accepted
            and not self.is_expired
        )

    def accept(self):
        if self.is_accepted:
            raise ValidationError(
                "This invitation has already been accepted."
            )

        if self.is_expired:
            raise ValidationError(
                "This invitation has expired."
            )

        self.accepted_at = timezone.now()

        self.save(
            update_fields=[
                "accepted_at",
                "updated_at",
            ],
        )

        return self
