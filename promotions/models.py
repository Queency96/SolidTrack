from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class Coupon(models.Model):
    class DiscountType(models.TextChoices):
        PERCENTAGE = "PERCENTAGE", "Percentage"
        FIXED_AMOUNT = "FIXED_AMOUNT", "Fixed Amount"

    id = models.BigAutoField(primary_key=True)

    code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
    )
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)

    discount_type = models.CharField(
        max_length=20,
        choices=DiscountType.choices,
    )
    discount_value = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    currency = models.CharField(max_length=3, default="NGN")

    minimum_order_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    maximum_discount_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    starts_at = models.DateTimeField()
    expires_at = models.DateTimeField()

    usage_limit = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Maximum total redemptions. Leave blank for unlimited.",
    )
    usage_limit_per_customer = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Maximum redemptions per customer. Leave blank for unlimited.",
    )

    is_active = models.BooleanField(default=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_coupons",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_coupons",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["is_active", "starts_at", "expires_at"],
                name="coupon_active_dates_idx",
            ),
        ]

    def clean(self):
        super().clean()

        self.code = (self.code or "").strip().upper()
        self.currency = (self.currency or "").strip().upper()

        if self.starts_at and self.expires_at:
            if self.expires_at <= self.starts_at:
                raise ValidationError({
                    "expires_at": "Expiry must be later than the start date."
                })

        if self.discount_type == self.DiscountType.PERCENTAGE:
            if self.discount_value is not None and self.discount_value > Decimal("100"):
                raise ValidationError({
                    "discount_value": "Percentage discount cannot exceed 100."
                })

        if (
            self.usage_limit is not None
            and self.usage_limit_per_customer is not None
            and self.usage_limit_per_customer > self.usage_limit
        ):
            raise ValidationError({
                "usage_limit_per_customer":
                    "Per-customer usage limit cannot exceed the total usage limit."
            })

        if len(self.currency) != 3:
            raise ValidationError({
                "currency": "Currency must contain exactly three characters."
            })

    def save(self, *args, **kwargs):
        self.code = (self.code or "").strip().upper()
        self.currency = (self.currency or "").strip().upper()

        if self._state.adding:
            self.full_clean()

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.code} - {self.name}"


class CouponRedemption(models.Model):
    class Status(models.TextChoices):
        APPLIED = "APPLIED", "Applied"
        REVERSED = "REVERSED", "Reversed"

    id = models.BigAutoField(primary_key=True)

    coupon = models.ForeignKey(
        Coupon,
        on_delete=models.PROTECT,
        related_name="redemptions",
    )
    order = models.ForeignKey(
        "order.Order",
        on_delete=models.PROTECT,
        related_name="coupon_redemptions",
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="coupon_redemptions",
    )

    discount_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    currency = models.CharField(max_length=3, default="NGN")

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.APPLIED,
    )

    applied_at = models.DateTimeField(default=timezone.now)
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversal_reason = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["coupon", "order"],
                name="unique_coupon_order_redemption",
            ),
        ]
        indexes = [
            models.Index(
                fields=["coupon", "status"],
                name="coupon_redemption_status_idx",
            ),
            models.Index(
                fields=["customer", "status"],
                name="coupon_customer_status_idx",
            ),
        ]

    def clean(self):
        super().clean()

        if self.order_id and self.customer_id:
            if self.order.customer_id != self.customer_id:
                raise ValidationError({
                    "customer": "The redemption customer must own the order."
                })

        if self.status == self.Status.REVERSED and not self.reversed_at:
            raise ValidationError({
                "reversed_at": "A reversal timestamp is required for reversed redemptions."
            })

        if self.status == self.Status.APPLIED and self.reversed_at:
            raise ValidationError({
                "reversed_at": "An applied redemption cannot have a reversal timestamp."
            })

        self.currency = (self.currency or "").strip().upper()

        if len(self.currency) != 3:
            raise ValidationError({
                "currency": "Currency must contain exactly three characters."
            })

    def save(self, *args, **kwargs):
        self.currency = (self.currency or "").strip().upper()

        if self._state.adding:
            self.full_clean()

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.coupon.code} - {self.order_id} - {self.status}"