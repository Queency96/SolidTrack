
from rest_framework.permissions import BasePermission

from .models import User
from vendors.models import VendorProfile
from riders.models import RiderProfile


class IsCustomer(BasePermission):
    def has_permission(self, request, view):
        return (
            request.user.is_authenticated
            and request.user.role == User.Roles.CUSTOMER
        )


class IsVendor(BasePermission):
    def has_permission(self, request, view):
        return (
            request.user.is_authenticated
            and request.user.role == User.Roles.VENDOR
        )


class IsRider(BasePermission):
    def has_permission(self, request, view):
        return (
            request.user.is_authenticated
            and request.user.role == User.Roles.RIDER
        )


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return (
            request.user.is_authenticated
            and request.user.role == User.Roles.ADMIN
        )


class IsApprovedVendor(BasePermission):
    """
    Allows access only to authenticated vendors whose
    vendor profiles have been approved.
    """

    message = "Only approved vendors can access this resource."

    def has_permission(self, request, view):
        user = request.user

        if not user.is_authenticated:
            return False

        if user.role != User.Roles.VENDOR:
            return False

        vendor_profile = getattr(user, "vendor_profile", None)

        if vendor_profile is None:
            return False

        return (
            vendor_profile.verification_status
            == VendorProfile.VerificationStatus.APPROVED
        )


class IsApprovedRider(BasePermission):
    """
    Allows access only to authenticated riders whose
    rider profiles have been approved.
    """

    message = "Only approved riders can access this resource."

    def has_permission(self, request, view):
        user = request.user

        if not user.is_authenticated:
            return False

        if user.role != User.Roles.RIDER:
            return False

        rider_profile = getattr(user, "rider_profile", None)

        if rider_profile is None:
            return False

        return (
            rider_profile.verification_status
            == RiderProfile.VerificationStatus.APPROVED
        )
