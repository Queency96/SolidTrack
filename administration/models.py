
import uuid

from django.conf import settings
from django.db import models


class ActivityLog(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="administration_activity_logs",
    )

    action = models.CharField(max_length=255)

    category = models.CharField(
        max_length=50,
        default="OTHER",
        db_index=True,
    )

    target_entity_type = models.CharField(
        max_length=100,
        blank=True,
    )

    target_entity_id = models.CharField(
        max_length=255,
        blank=True,
        db_index=True,
    )

    target_description = models.CharField(
        max_length=255,
        blank=True,
    )

    changes = models.JSONField(
        default=list,
        blank=True,
    )

    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True,
    )

    response_status = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
    )

    endpoint = models.CharField(
        max_length=500,
        blank=True,
    )

    user_agent = models.TextField(blank=True)

    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
    )

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["actor", "-created_at"],
                name="admin_log_actor_date_idx",
            ),
            models.Index(
                fields=["category", "-created_at"],
                name="admin_log_category_date_idx",
            ),
            models.Index(
                fields=["target_entity_type", "target_entity_id"],
                name="admin_log_target_idx",
            ),
        ]

        permissions = [
            ("view_admin_dashboard", "Can view administration dashboard"),

            ("view_users", "Can view users"),
            ("manage_users", "Can manage users"),

            ("view_vendors", "Can view vendors"),
            ("manage_vendors", "Can manage vendors"),

            ("view_riders", "Can view riders"),
            ("manage_riders", "Can manage riders"),

            ("view_deliveries", "Can view deliveries"),
            ("manage_deliveries", "Can manage deliveries"),

            ("view_payments", "Can view payments"),
            ("manage_payments", "Can manage payments"),

            ("view_wallets", "Can view wallets"),
            ("manage_wallets", "Can manage wallets"),

            ("view_coupons", "Can view coupons"),
            ("manage_coupons", "Can manage coupons"),

            ("view_notifications", "Can view notifications"),
            ("manage_notifications", "Can manage notifications"),

            ("view_support", "Can view support"),
            ("manage_support", "Can manage support"),

            ("view_disputes", "Can view disputes"),
            ("manage_disputes", "Can manage disputes"),

            ("view_reports", "Can view reports"),
            ("manage_reports", "Can manage reports"),

            ("view_cms", "Can view CMS content"),
            ("manage_cms", "Can manage CMS content"),

            ("view_activity_logs", "Can view administration activity logs"),
        ]

    def __str__(self):
        return (
            f"{self.action} - "
            f"{self.target_description or self.target_entity_type}"
        )
