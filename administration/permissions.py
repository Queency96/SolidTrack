
from rest_framework.permissions import BasePermission


class IsSolidTrackAdmin(BasePermission):
    """
    Allow access only to authenticated SolidTrack administrators.

    Superusers are also permitted.
    """

    message = "You do not have permission to access SolidTrack administration."

    def has_permission(self, request, view):
        user = request.user

        if not user or not user.is_authenticated:
            return False

        return (
            getattr(user, "role", None) == "ADMIN"
            or user.is_superuser
        )
