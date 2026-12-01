
from rest_framework.permissions import BasePermission


class IsRider(BasePermission):
    """
    Allows access only to authenticated users
    whose account role is RIDER.
    """

    message = "Only registered riders can access this resource."

    def has_permission(self, request, view):
        user = request.user

        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role == "RIDER"
        )
