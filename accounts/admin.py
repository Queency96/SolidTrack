
import logging
import uuid

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.db import transaction

from administration.models import ActivityLog

from .models import User


logger = logging.getLogger(__name__)


@admin.register(User)
class CustomUserAdmin(UserAdmin):

    ordering = ("id",)

    list_display = (
        "id",
        "email",
        "first_name",
        "last_name",
        "role",
        "is_email_verified",
        "is_phone_verified",
        "is_staff",
        "is_active",
    )

    list_filter = (
        "role",
        "is_staff",
        "is_active",
        "is_email_verified",
        "is_phone_verified",
    )

    search_fields = (
        "email",
        "phone_number",
        "first_name",
        "last_name",
    )

    actions = [
        "anonymize_selected_users",
    ]

    fieldsets = (
        ("Authentication", {
            "fields": (
                "email",
                "password",
            )
        }),
        ("Personal Information", {
            "fields": (
                "first_name",
                "last_name",
                "phone_number",
                "profile_picture",
            )
        }),
        ("Verification", {
            "fields": (
                "is_email_verified",
                "is_phone_verified",
            )
        }),
        ("Role", {
            "fields": (
                "role",
            )
        }),
        ("Permissions", {
            "fields": (
                "is_active",
                "is_staff",
                "is_superuser",
                "groups",
                "user_permissions",
            )
        }),
        ("Important Dates", {
            "fields": (
                "last_login",
                "date_joined",
            )
        }),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "first_name",
                    "last_name",
                    "phone_number",
                    "password1",
                    "password2",
                    "role",
                ),
            },
        ),
    )

    def has_delete_permission(self, request, obj=None):
        """
        Prevent physical deletion of user accounts through Django Admin.

        Financial and operational records must remain intact.
        """
        return False

    @admin.action(
        description="Anonymise selected users (preserve financial records)"
    )
    def anonymize_selected_users(self, request, queryset):
        """
        Deactivate and anonymise selected non-superuser accounts.

        Wallets, wallet transactions and other related records
        are deliberately preserved.
        """

        if not request.user.is_superuser:
            self.message_user(
                request,
                "Only superusers can anonymise user accounts.",
                level=messages.ERROR,
            )
            return

        anonymized_count = 0
        skipped_count = 0

        for user in queryset.iterator():

            # Never anonymise the current administrator
            # or another superuser account.
            if user.pk == request.user.pk or user.is_superuser:
                skipped_count += 1
                continue

            token = uuid.uuid4().hex

            with transaction.atomic():

                user.email = (
                    f"anonymized-{token}@anonymized.solidtrack.invalid"
                )

                # User.phone_number has max_length=20.
                user.phone_number = f"A{token[:19]}"

                user.first_name = "Anonymized"
                user.last_name = "User"

                user.profile_picture = None

                user.state = ""
                user.city = ""
                user.last_detected_ip = None

                user.is_active = False
                user.is_staff = False

                user.is_email_verified = False
                user.is_phone_verified = False

                user.save(
                    update_fields=[
                        "email",
                        "phone_number",
                        "first_name",
                        "last_name",
                        "profile_picture",
                        "state",
                        "city",
                        "last_detected_ip",
                        "is_active",
                        "is_staff",
                        "is_email_verified",
                        "is_phone_verified",
                        "updated_at",
                    ],
                )

                # Remove administrative privileges from the
                # anonymised account without deleting the user.
                user.groups.clear()
                user.user_permissions.clear()

                # Remove pending authentication verification records.
                user.email_verifications.all().delete()
                user.phone_otps.all().delete()

            # Audit logging happens after the anonymisation transaction.
            # A logging failure must not undo the anonymisation.
            try:
                forwarded_for = request.META.get(
                    "HTTP_X_FORWARDED_FOR"
                )

                ip_address = (
                    forwarded_for.split(",")[0].strip()
                    if forwarded_for
                    else request.META.get("REMOTE_ADDR")
                )

                ActivityLog.objects.create(
                    actor=request.user,
                    action="USER_ANONYMIZED",
                    category="USER_MANAGEMENT",
                    target_entity_type="User",
                    target_entity_id=str(user.pk),
                    target_description=user.email,
                    changes=[
                        {
                            "field": "personal_information",
                            "operation": "anonymized",
                        },
                        {
                            "field": "account_access",
                            "operation": "deactivated",
                        },
                        {
                            "field": "verification",
                            "operation": "cleared",
                        },
                        {
                            "field": "administrative_permissions",
                            "operation": "cleared",
                        },
                        {
                            "field": "wallet_and_financial_records",
                            "operation": "preserved",
                        },
                    ],
                    ip_address=ip_address,
                    response_status=200,
                    endpoint=request.path,
                    user_agent=request.META.get(
                        "HTTP_USER_AGENT",
                        "",
                    ),
                )

            except Exception:
                logger.exception(
                    "Failed to create audit log for anonymised user %s",
                    user.pk,
                )

            anonymized_count += 1

        if anonymized_count:
            self.message_user(
                request,
                (
                    f"Successfully anonymised {anonymized_count} "
                    "user account(s). Wallets and financial "
                    "transaction records were preserved."
                ),
                level=messages.SUCCESS,
            )

        if skipped_count:
            self.message_user(
                request,
                (
                    f"Skipped {skipped_count} account(s): "
                    "the current administrator and superuser "
                    "accounts cannot be anonymised."
                ),
                level=messages.WARNING,
            )
