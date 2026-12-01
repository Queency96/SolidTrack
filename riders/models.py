import uuid
from django.conf import settings
from django.db import models
from common.models import TimeStampedModel
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator



class RiderProfile(TimeStampedModel):

    class VehicleType(models.TextChoices):
        BIKE = "BIKE", "Bike"
        CAR = "CAR", "Car"
        VAN = "VAN", "Van"
        TRUCK = "TRUCK", "Truck"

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
        related_name="rider_profile",
    )

    # ==================================================
    # Vehicle
    # ==================================================

    vehicle_type = models.CharField(
        max_length=20,
        choices=VehicleType.choices,
    )

    vehicle_plate_number = models.CharField(
        max_length=30,
    )

    # ==================================================
    # Verification
    # ==================================================

    driver_license = models.ImageField(
        upload_to="riders/licenses/",
    )

    nin = models.CharField(
        max_length=20,
    )

    verification_status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING,
    )

    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_riders",
    )

    approved_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    rejection_reason = models.TextField(
        blank=True,
    )

    # ==================================================
    # Availability
    # ==================================================

    is_online = models.BooleanField(
        default=False,
    )

    is_available = models.BooleanField(
        default=True,
    )

    # ==================================================
    # Rating
    # ==================================================

    rating = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=0,
    )

    # ==================================================
    # Meta
    # ==================================================

    class Meta:
        indexes = [
            models.Index(
                fields=[
                    "is_online",
                    "is_available",
                ]
            ),
            models.Index(
                fields=[
                    "verification_status",
                ]
            ),
            models.Index(
                fields=[
                    "vehicle_type",
                ]
            ),
        ]

    def __str__(self):
        return self.user.email


class RiderLocation(TimeStampedModel):
    """
    Stores the rider's latest GPS location.

    This model represents the rider's current physical
    position and is used by the dispatch system for:

    • Nearby-rider matching
    • Distance calculation
    • Rider tracking
    • ETA calculation
    • Location freshness checks
    """

    rider = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="location",
    )

    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
    )

    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
    )

    speed = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        default=0,
        help_text="Current rider speed in km/h.",
    )

    heading = models.PositiveSmallIntegerField(
        default=0,
        help_text="Direction of travel in degrees (0-359).",
    )

    accuracy = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        default=0,
        help_text="GPS accuracy in meters.",
    )

    last_seen = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        indexes = [
            models.Index(
                fields=["last_seen"],
            ),
        ]

    def __str__(self):
        return (
            f"{self.rider.email} "
            f"({self.latitude}, {self.longitude})"
        )


class RiderStatistics(TimeStampedModel):
    rider = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="rider_statistics",
    )

    acceptance_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
    )

    completion_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
    )

    cancellation_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
    )

    completed_deliveries = models.PositiveIntegerField(
        default=0,
    )

    def __str__(self):
        return f"Statistics - {self.rider.email}"





"""
Rider earning ledger.

One row per completed DeliveryAssignment. The row is created
the moment the assignment completes, and settled later by a
Celery task that credits the rider's wallet.
"""
class RiderEarning(TimeStampedModel):
    """
    Ledger entry representing the amount owed to a rider for
    a completed delivery.

    Lifecycle
    ---------
    PENDING   — created when the assignment completes
    SETTLED   — wallet credited, wallet_transaction populated
    FAILED    — settlement attempted but errored; retryable

    Idempotency
    -----------
    The `assignment` field is a OneToOneField, so at most one
    earning row can exist per assignment. This is the same
    pattern as DeliveryAssignment.delivery.
    """

    class Status(models.TextChoices):
        PENDING = ("PENDING", "Pending")
        SETTLED = ("SETTLED", "Settled")
        FAILED = ("FAILED", "Failed")

    # ==================================================
    # ID
    # ==================================================

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    # ==================================================
    # Rider
    # ==================================================

    rider = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="rider_earnings",
        db_index=True,
    )

    # ==================================================
    # Assignment
    # ==================================================
    #
    # OneToOne enforces one earning row per assignment.
    # ==================================================

    assignment = models.OneToOneField(
        "deliveries.DeliveryAssignment",
        on_delete=models.PROTECT,
        related_name="rider_earning",
    )

    # ==================================================
    # Amounts
    # ==================================================

    gross_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text=(
            "The delivery fee charged to the customer. "
            "Recorded at the moment of completion."
        ),
    )

    commission_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text=(
            "Platform commission deducted from the gross. "
            "Snapshotted at the moment of completion from "
            "the active PlatformCommission, so later config "
            "changes do not affect historical earnings."
        ),
    )

    net_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text=(
            "Amount credited to the rider. Computed as "
            "gross_amount - commission_amount."
        ),
    )

    currency = models.CharField(
        max_length=3,
        default="NGN",
    )

    # ==================================================
    # Status
    # ==================================================

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )

    # ==================================================
    # Settlement
    # ==================================================

    wallet_transaction = models.OneToOneField(
        "wallet.WalletTransaction",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rider_earning",
        help_text="The wallet credit created when this earning settled.",
    )

    settled_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    failure_reason = models.TextField(
        blank=True,
        default="",
    )

    # ==================================================
    # Meta
    # ==================================================

    class Meta:

        ordering = ["-created_at"]

        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["rider", "status"]),
        ]

        verbose_name = "Rider Earning"
        verbose_name_plural = "Rider Earnings"

    # ==================================================
    # String
    # ==================================================

    def __str__(self):

        return (
            f"Earning {self.net_amount} "
            f"for assignment {self.assignment_id}"
        )

    # ==================================================
    # Validation
    # ==================================================

    def clean(self):

        if self.rider_id is None:
            raise ValidationError(
                {"rider": "A rider is required."}
            )

        if self.assignment_id is None:
            raise ValidationError(
                {"assignment": "An assignment is required."}
            )

        if self.gross_amount < Decimal("0.00"):
            raise ValidationError(
                {"gross_amount": "Gross amount cannot be negative."}
            )

        if self.commission_amount < Decimal("0.00"):
            raise ValidationError(
                {
                    "commission_amount": (
                        "Commission cannot be negative."
                    )
                }
            )

        if self.commission_amount > self.gross_amount:
            raise ValidationError(
                {
                    "commission_amount": (
                        "Commission cannot exceed gross amount."
                    )
                }
            )

        expected_net = self.gross_amount - self.commission_amount

        if self.net_amount != expected_net:
            raise ValidationError(
                {
                    "net_amount": (
                        f"Net amount must equal "
                        f"gross - commission ({expected_net})."
                    )
                }
            )

        if (
            self.status == self.Status.SETTLED
            and self.settled_at is None
        ):
            raise ValidationError(
                {
                    "settled_at": (
                        "A settled earning requires a "
                        "settled timestamp."
                    )
                }
            )

        if (
            self.status == self.Status.SETTLED
            and self.wallet_transaction_id is None
        ):
            raise ValidationError(
                {
                    "wallet_transaction": (
                        "A settled earning must reference "
                        "the wallet transaction."
                    )
                }
            )

        if (
            self.status == self.Status.FAILED
            and not self.failure_reason
        ):
            raise ValidationError(
                {
                    "failure_reason": (
                        "A failed earning requires a reason."
                    )
                }
            )

    # ==================================================
    # Save
    # ==================================================

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    # ==================================================
    # Properties
    # ==================================================

    @property
    def is_settled(self):
        return self.status == self.Status.SETTLED

    @property
    def is_pending(self):
        return self.status == self.Status.PENDING

    @property
    def is_failed(self):
        return self.status == self.Status.FAILED





"""
Platform commission configuration.

Defines the percentage the platform retains from each
delivery fee. Only one row is active at a time; new
settlements read the active row.

Historical earnings snapshot their commission, so
changing the active rate does not retroactively affect
already-created RiderEarning rows.
"""
class PlatformCommission(TimeStampedModel):
    """
    Commission rate applied to a rider's delivery fee.

    Percentage is expressed in the range 0.00 - 100.00.

    Only one row should be marked is_active=True at a time.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    name = models.CharField(
        max_length=100,
        unique=True,
        help_text=(
            "Human-readable label, e.g. 'Default 10%'."
        ),
    )

    percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text=(
            "Commission percentage applied to the gross "
            "delivery fee. Range: 0.00 to 100.00."
        ),
    )

    is_active = models.BooleanField(
        default=True,
        db_index=True,
    )

    notes = models.TextField(
        blank=True,
        default="",
    )

    class Meta:

        ordering = ["-is_active", "-created_at"]

        verbose_name = "Platform Commission"
        verbose_name_plural = "Platform Commissions"

    def __str__(self):

        return (
            f"{self.name} "
            f"({self.percentage}%)"
        )

    # ==================================================
    # Validation
    # ==================================================

    def clean(self):

        if self.percentage < Decimal("0.00"):
            raise ValidationError(
                {"percentage": "Percentage cannot be negative."}
            )

        if self.percentage > Decimal("100.00"):
            raise ValidationError(
                {
                    "percentage": (
                        "Percentage cannot exceed 100."
                    )
                }
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    # ==================================================
    # Class helpers
    # ==================================================

    @classmethod
    def get_active(cls):
        """
        Return the currently active commission config,
        or None if none is configured.

        None means zero commission.
        """

        return (
            cls.objects
            .filter(is_active=True)
            .order_by("-created_at")
            .first()
        )

    @classmethod
    def compute_commission(cls, gross_amount):
        """
        Return (commission, net) for a given gross amount
        using the active commission config.

        If no active config exists, commission is zero.
        """

        commission_config = cls.get_active()

        if commission_config is None:
            return Decimal("0.00"), gross_amount

        percentage = commission_config.percentage

        commission = (
            gross_amount * percentage / Decimal("100.00")
        ).quantize(Decimal("0.01"))

        net = gross_amount - commission

        if net < Decimal("0.00"):
            net = Decimal("0.00")

        return commission, net
    



class RiderDeliveryProof(TimeStampedModel):
    """
    Proof of delivery submitted by the assigned rider.

    One proof record is allowed per delivery assignment.
    The rider submits proof after arriving at the destination
    and before final OTP verification.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    assignment = models.OneToOneField(
        "deliveries.DeliveryAssignment",
        on_delete=models.PROTECT,
        related_name="delivery_proof",
    )

    photo = models.ImageField(
        upload_to="riders/delivery_proofs/photos/",
    )

    signature = models.ImageField(
        upload_to="riders/delivery_proofs/signatures/",
    )

    notes = models.TextField(
        blank=True,
    )

    submitted_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ("-submitted_at",)
        verbose_name = "Rider Delivery Proof"
        verbose_name_plural = "Rider Delivery Proofs"

    def clean(self):
        super().clean()

        if not self.assignment_id: # typre: ignore
            raise ValidationError(
                "A delivery assignment is required."
            )

        if self.assignment_id: # type: ignore
            if (
                self.assignment.status
                != "ARRIVED_DESTINATION"
            ):
                raise ValidationError(
                    "Delivery proof can only be submitted "
                    "after the rider arrives at the destination."
                )

    def __str__(self):
        return (
            f"Proof - "
            f"{self.assignment.delivery.tracking_number}"
        )



class RiderEmergencyAlert(TimeStampedModel):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged"
        RESOLVED = "RESOLVED", "Resolved"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    rider = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="rider_emergency_alerts",
    )

    assignment = models.ForeignKey(
        "deliveries.DeliveryAssignment",
        on_delete=models.PROTECT,
        related_name="emergency_alerts",
        null=True,
        blank=True,
    )

    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
    )

    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
    )

    message = models.TextField(blank=True)

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
        db_index=True,
    )

    acknowledged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acknowledged_rider_emergencies",
    )

    acknowledged_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resolved_rider_emergencies",
    )

    resolved_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("rider", "status")),
            models.Index(fields=("status", "created_at")),
        ]

    def clean(self):
        super().clean()

        if self.assignment_id and self.rider_id: # type: ignore
            if self.assignment.rider_id != self.rider_id: # type: ignore
                raise ValidationError(
                    "The assignment must belong to this rider."
                )

        if self.latitude is not None and not (
            Decimal("-90") <= self.latitude <= Decimal("90")
        ):
            raise ValidationError("Invalid latitude.")

        if self.longitude is not None and not (
            Decimal("-180") <= self.longitude <= Decimal("180")
        ):
            raise ValidationError("Invalid longitude.")

    def __str__(self):
        return f"Emergency alert - {self.rider.email}"




def generate_rider_withdrawal_reference():
    return f"RIDER-WD-{uuid.uuid4().hex.upper()}"


class RiderBankAccount(TimeStampedModel):
    """
    A rider's bank beneficiary used for Paystack payouts.

    The Paystack recipient code is stored so approved
    withdrawals can use the registered beneficiary.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    rider = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="rider_bank_accounts",
    )

    bank_name = models.CharField(
        max_length=150,
    )

    bank_code = models.CharField(
        max_length=20,
    )

    account_number = models.CharField(
        max_length=20,
    )

    account_name = models.CharField(
        max_length=255,
    )

    recipient_code = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        unique=True,
        help_text="Paystack transfer recipient code.",
    )

    is_verified = models.BooleanField(
        default=False,
    )

    is_default = models.BooleanField(
        default=False,
    )

    is_active = models.BooleanField(
        default=True,
    )

    class Meta:
        ordering = ["-is_default", "-created_at"]
        indexes = [
            models.Index(
                fields=["rider", "is_active"],
                name="rider_bank_active_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "rider",
                    "bank_code",
                    "account_number",
                ],
                name="unique_rider_bank_account",
            ),
        ]

    def clean(self):
        super().clean()

        if self.rider_id: # type: ignore
            if getattr(self.rider, "role", None) != "RIDER":
                raise ValidationError(
                    "Only rider accounts can register bank accounts."
                )

        if self.account_number and not self.account_number.isdigit():
            raise ValidationError(
                "Bank account number must contain digits only."
            )

        if self.is_default and not self.is_active:
            raise ValidationError(
                "An inactive bank account cannot be the default account."
            )

    def __str__(self):
        return (
            f"{self.rider.email} - "
            f"{self.bank_name} ({self.account_number})"
        )


class RiderWithdrawal(TimeStampedModel):
    """
    Auditable rider wallet withdrawal request.

    Wallet reservation and release are recorded through
    WalletTransaction references. Paystack transfer status
    is tracked separately from admin approval.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending approval"
        APPROVED = "APPROVED", "Approved"
        PROCESSING = "PROCESSING", "Processing payout"
        SUCCESS = "SUCCESS", "Successful"
        FAILED = "FAILED", "Failed"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    rider = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="rider_withdrawals",
    )

    bank_account = models.ForeignKey(
        RiderBankAccount,
        on_delete=models.PROTECT,
        related_name="withdrawals",
    )

    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.01")),
        ],
    )

    currency = models.CharField(
        max_length=3,
        default="NGN",
    )

    reference = models.CharField(
        max_length=100,
        unique=True,
        default=generate_rider_withdrawal_reference,
        editable=False,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )

    # Wallet reservation transaction.
    reservation_transaction = models.ForeignKey(
        "wallet.WalletTransaction",
        on_delete=models.PROTECT,
        related_name="rider_withdrawal_reservations",
        null=True,
        blank=True,
    )

    # Wallet credit transaction used to release reserved funds.
    release_transaction = models.ForeignKey(
        "wallet.WalletTransaction",
        on_delete=models.PROTECT,
        related_name="rider_withdrawal_releases",
        null=True,
        blank=True,
    )

    # Admin approval/rejection audit.
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="reviewed_rider_withdrawals",
        null=True,
        blank=True,
    )

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    rejection_reason = models.TextField(
        blank=True,
    )

    # Paystack payout tracking.
    paystack_transfer_code = models.CharField(
        max_length=100,
        blank=True,
    )

    paystack_transfer_reference = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
    )

    paystack_response = models.JSONField(
        default=dict,
        blank=True,
    )

    failure_reason = models.TextField(
        blank=True,
    )

    payout_completed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["rider", "status"],
                name="rider_withdraw_status_idx",
            ),
            models.Index(
                fields=["status", "created_at"],
                name="withdraw_status_created_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["paystack_transfer_reference"],
                condition=~models.Q(paystack_transfer_reference=""),
                name="unique_nonempty_rider_transfer_ref",
            ),
        ]

    def clean(self):
        super().clean()

        if self.rider_id and self.bank_account_id:
            if self.bank_account.rider_id != self.rider_id:
                raise ValidationError(
                    "The selected bank account does not belong "
                    "to this rider."
                )

            if not self.bank_account.is_active:
                raise ValidationError(
                    "The selected bank account is inactive."
                )

            if not self.bank_account.is_verified:
                raise ValidationError(
                    "The selected bank account has not been verified."
                )

        if self.currency != "NGN":
            raise ValidationError(
                "Rider withdrawals currently support NGN only."
            )

        if self.status == self.Status.REJECTED:
            if not self.rejection_reason:
                raise ValidationError(
                    "A rejection reason is required."
                )

    def __str__(self):
        return (
            f"{self.rider.email} - "
            f"{self.reference} - {self.status}"
        )
