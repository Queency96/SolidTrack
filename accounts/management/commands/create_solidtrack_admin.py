
import getpass

from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import User


ADMIN_GROUP_NAME = "SolidTrack Administrators"


ADMIN_PERMISSIONS = [
    "view_admin_dashboard",
    "view_users",
    "manage_users",
    "view_vendors",
    "manage_vendors",
    "view_riders",
    "manage_riders",
    "view_deliveries",
    "manage_deliveries",
    "view_payments",
    "manage_payments",
    "view_wallets",
    "manage_wallets",
    "view_coupons",
    "manage_coupons",
    "view_notifications",
    "manage_notifications",
    "view_support",
    "manage_support",
    "view_disputes",
    "manage_disputes",
    "view_reports",
    "manage_reports",
    "view_cms",
    "manage_cms",
    "view_activity_logs",
]


class Command(BaseCommand):
    help = "Create a SolidTrack operational administrator."

    def handle(self, *args, **options):

        if User.objects.filter(
            role=User.Roles.ADMIN,
            is_superuser=False,
        ).exists():
            raise CommandError(
                "An ADMIN account already exists. "
                "This command is intended for initial administrator setup."
            )

        self.stdout.write(
            self.style.NOTICE(
                "Create the first SolidTrack administrator."
            )
        )

        email = input("Email address: ").strip().lower()
        first_name = input("First name: ").strip()
        last_name = input("Last name: ").strip()
        phone_number = input("Phone number: ").strip()

        if not all([email, first_name, last_name, phone_number]):
            raise CommandError(
                "Email, first name, last name and phone number are required."
            )

        if User.objects.filter(email__iexact=email).exists():
            raise CommandError(
                "An account with this email already exists."
            )

        if User.objects.filter(phone_number=phone_number).exists():
            raise CommandError(
                "An account with this phone number already exists."
            )

        password = getpass.getpass("Password: ")
        confirm_password = getpass.getpass("Confirm password: ")

        if password != confirm_password:
            raise CommandError("Passwords do not match.")

        candidate = User(
            email=email,
            first_name=first_name,
            last_name=last_name,
            phone_number=phone_number,
            role=User.Roles.ADMIN,
        )

        try:
            validate_password(password, user=candidate)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages))

        with transaction.atomic():

            permissions = Permission.objects.filter(
                content_type__app_label="administration",
                content_type__model="activitylog",
                codename__in=ADMIN_PERMISSIONS,
            )

            found = set(
                permissions.values_list("codename", flat=True)
            )

            missing = set(ADMIN_PERMISSIONS) - found

            if missing:
                raise CommandError(
                    "Cannot create administrator. "
                    "These permissions are missing: "
                    + ", ".join(sorted(missing))
                )

            if permissions.count() != len(ADMIN_PERMISSIONS):
                raise CommandError(
                    "Unexpected administration permission configuration."
                )

            admin_group, _ = Group.objects.get_or_create(
                name=ADMIN_GROUP_NAME,
            )

            admin_group.permissions.set(permissions)

            user = User.objects.create_user(
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                phone_number=phone_number,
                role=User.Roles.ADMIN,
                is_active=True,
                is_staff=True,
                is_superuser=False,
            )

            user.groups.add(admin_group)

            if not user.has_perms(
                [
                    f"administration.{codename}"
                    for codename in ADMIN_PERMISSIONS
                ]
            ):
                raise CommandError(
                    "Administrator permission verification failed."
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Administrator created successfully: {user.email}"
            )
        )

        self.stdout.write(
            "Role: ADMIN\n"
            "Staff: Yes\n"
            "Superuser: No\n"
            f"Group: {ADMIN_GROUP_NAME}\n"
            f"Granular permissions: {len(ADMIN_PERMISSIONS)}"
        )
