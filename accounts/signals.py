
"""
Account-level signals.

Responsibilities:

    1. Create the correct profile (customer / vendor / rider).
    2. Create a Wallet for every non-admin, non-staff user.
    3. Provision full administration group membership for ADMIN users.

Profile and wallet provisioning run only when a User is created.
Administrator access is maintained whenever a User is saved.
"""

import logging

from django.contrib.auth.models import Group
from django.db.models.signals import post_save
from django.dispatch import receiver

from accounts.models import User
from customers.models import CustomerProfile
from vendors.models import VendorProfile
from riders.models import RiderProfile


logger = logging.getLogger(__name__)

ADMIN_GROUP_NAME = "SolidTrack Administrators"


@receiver(
    post_save,
    sender=User,
    dispatch_uid="accounts.provision_new_user",
)
def provision_new_user(sender, instance, created, **kwargs):
    """
    Provision a newly created user.

    Profile and wallet provisioning happen only once, on creation.
    """

    if not created:
        return

    _create_role_profile(instance)
    _create_wallet_if_eligible(instance)


@receiver(
    post_save,
    sender=User,
    dispatch_uid="accounts.provision_solidtrack_admin",
)
def provision_solidtrack_admin(sender, instance, **kwargs):
    """
    Maintain full administrator group membership.

    ADMIN users receive staff status and the full administrator group.

    Users demoted from ADMIN lose membership in that group.
    Their other group memberships and staff status are preserved.
    """

    if instance.role == User.Roles.ADMIN:
        admin_group, _ = Group.objects.get_or_create(
            name=ADMIN_GROUP_NAME,
        )

        if not instance.is_staff:
            sender.objects.filter(
                pk=instance.pk,
                is_staff=False,
            ).update(is_staff=True)

            instance.is_staff = True

        instance.groups.add(admin_group)

    else:
        admin_group = Group.objects.filter(
            name=ADMIN_GROUP_NAME,
        ).first()

        if admin_group:
            instance.groups.remove(admin_group)


# ==================================================
# Profile provisioning
# ==================================================

def _create_role_profile(user):

    try:

        if user.role == User.Roles.CUSTOMER:
            CustomerProfile.objects.create(
                user=user,
                referral_code=f"REF{user.id.hex[:8].upper()}",
            )

        elif user.role == User.Roles.VENDOR:
            VendorProfile.objects.create(
                user=user,
                company_name="",
            )

        elif user.role == User.Roles.RIDER:
            RiderProfile.objects.create(
                user=user,
                vehicle_type=RiderProfile.VehicleType.BIKE,
                vehicle_plate_number="",
                nin="",
                driver_license="",
            )

    except Exception:

        logger.exception(
            "Failed to create role profile for user %s "
            "(role=%s).",
            user.pk,
            getattr(user, "role", None),
        )

        # Re-raise so signup fails loudly rather than leaving
        # a user without a profile.
        raise


# ==================================================
# Wallet provisioning
# ==================================================

def _create_wallet_if_eligible(user):

    # Staff and superusers do not need wallets.
    if getattr(user, "is_staff", False):
        return

    if getattr(user, "is_superuser", False):
        return

    # Role-based check.
    role = getattr(user, "role", None)
    role_value = getattr(role, "value", role)

    if str(role_value).upper() == "ADMIN":
        return

    try:
        from wallet.models import Wallet

        Wallet.objects.get_or_create(user=user)

    except Exception:

        logger.exception(
            "Failed to create wallet for user %s.",
            user.pk,
        )

        # Wallet creation is best-effort. Do NOT fail signup
        # because of a wallet issue — the wallet can be
        # created later via the backfill command.
