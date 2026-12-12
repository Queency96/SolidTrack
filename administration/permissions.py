
from rest_framework.permissions import BasePermission


class HasAdminPermission(BasePermission):
    """
    Enforces granular administration permissions.

    Each view must declare a required_permission attribute.

    Examples:
        required_permission = "administration.view_users"

        required_permission = [
            "administration.view_users",
            "administration.manage_users",
        ]

    Multiple permissions are treated as AND: the user must have
    every listed permission.

    Superusers bypass individual permission checks.
    """

    message = (
        "You do not have the required permission "
        "to perform this administration action."
    )

    def has_permission(self, request, view):
        user = request.user

        if not user or not user.is_authenticated:
            return False

        if user.is_superuser:
            return True

        if not user.is_staff:
            return False

        required = getattr(
            view,
            "required_permission",
            None,
        )

        if not required:
            return False

        if isinstance(required, str):
            required = [required]

        if not isinstance(required, (list, tuple)) or not required:
            return False

        return user.has_perms(required)


class IsSolidTrackAdmin(BasePermission):
    """
    Temporary compatibility permission for existing admin endpoints.

    Retain this while migrating existing views to HasAdminPermission.
    Do not use it for new administration endpoints.
    """

    message = (
        "You do not have permission to access "
        "SolidTrack administration."
    )

    def has_permission(self, request, view):
        user = request.user

        if not user or not user.is_authenticated:
            return False

        return (
            user.is_superuser
            or getattr(user, "role", None) == "ADMIN"
        )
