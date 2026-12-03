import uuid

from django.conf import settings
from django.db import models


class ActivityLog(models.Model):
    """
    Audit trail for administrative actions performed in SolidTrack.
    """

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

    def __str__(self):
        return f"{self.action} - {self.target_description or self.target_entity_type}"