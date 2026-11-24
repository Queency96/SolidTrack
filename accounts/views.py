from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import (
    PermissionDenied,
    ValidationError as DjangoValidationError,
)
from django.db import transaction
from django.shortcuts import get_object_or_404

from drf_spectacular.utils import extend_schema

from rest_framework import serializers, status
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from rest_framework_simplejwt.tokens import RefreshToken

from common.geolocation import get_client_ip, get_location_from_ip

from vendors.models import (
    VendorProfile,
    VendorStore,
    StoreManagerInvitation,
)

from .models import (
    User,
    EmailVerification,
    PhoneOTP,
)

from .serializers import (
    LoginSerializer,
    RegisterSerializer,
    UserSerializer,
    VerifyPhoneSerializer,
    LogoutSerializer,
    LocationUpdateSerializer,
    StoreManagerCreateSerializer,
    AcceptStoreManagerInvitationSerializer,
)

from .services import AccountService
from .utils import send_verification_email


class RegisterCustomerView(GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.save(role=User.Roles.CUSTOMER)

        return Response(
            {
                "success": True,
                "message": "Customer registration successful.",
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


class RegisterVendor_Rider_Admin_View(GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        role = serializer.validated_data.get("role")

        if role not in (
            User.Roles.VENDOR,
            User.Roles.RIDER,
        ):
            return Response(
                {
                    "success": False,
                    "message": "Only vendor and rider registration is allowed.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = serializer.save(role=role)

        return Response(
            {
                "success": True,
                "message": "Registration successful.",
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


class RegisterRiderView(GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.save(role=User.Roles.RIDER)

        refresh = RefreshToken.for_user(user)

        return Response(
            {
                "success": True,
                "message": "Rider registration successful.",
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = LoginSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        user = data["user"]

        ip_address = get_client_ip(request)

        if ip_address:
            location = get_location_from_ip(ip_address)

            user.last_detected_ip = ip_address

            if location:
                user.state = location.get("state", user.state)
                user.city = location.get("city", user.city)

            user.save(
                update_fields=[
                    "last_detected_ip",
                    "state",
                    "city",
                ]
            )

        return Response(
            {
                "success": True,
                "message": "Login successful.",
                "access": data["access"],
                "refresh": data["refresh"],
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(request=LocationUpdateSerializer)
class UpdateLocationView(GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LocationUpdateSerializer

    def patch(self, request, *args, **kwargs):
        serializer = self.get_serializer(
            request.user,
            data=request.data,
            partial=True,
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(
            {
                "success": True,
                "message": "Location updated successfully.",
                "user": UserSerializer(request.user).data,
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(request=None)
class CurrentUserView(GenericAPIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        return Response(UserSerializer(request.user).data)


class LogoutView(GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LogoutSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        token = RefreshToken(
            serializer.validated_data["refresh"]
        )
        token.blacklist()

        return Response(
            {
                "success": True,
                "message": "Logout successful.",
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(request=None)
class VerifyEmailView(GenericAPIView):
    permission_classes = [AllowAny]

    def get(self, request, token, *args, **kwargs):
        try:
            with transaction.atomic():
                email_verification = (
                    EmailVerification.objects
                    .select_for_update()
                    .select_related("user")
                    .get(token=token)
                )

                if email_verification.is_used:
                    return Response(
                        {
                            "success": False,
                            "message": "This verification token has already been used.",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                if email_verification.is_expired():
                    return Response(
                        {
                            "success": False,
                            "message": "Token expired.",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                user = email_verification.user
                user.is_email_verified = True
                user.is_active = True
                user.save(
                    update_fields=[
                        "is_email_verified",
                        "is_active",
                    ]
                )

                email_verification.is_used = True
                email_verification.save(
                    update_fields=["is_used"]
                )

        except EmailVerification.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "Invalid token.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {
                "success": True,
                "message": "Email verified.",
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(request=None)
class ResendVerificationEmailView(GenericAPIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        if request.user.is_email_verified:
            return Response(
                {
                    "success": False,
                    "message": "Email already verified.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            EmailVerification.objects.filter(
                user=request.user,
                is_used=False,
            ).delete()

            verification = EmailVerification.objects.create(
                user=request.user,
            )

        try:
            send_verification_email(
                request.user,
                verification.token,
            )
        except Exception:
            return Response(
                {
                    "success": False,
                    "message": "Unable to send verification email. Please try again.",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "success": True,
                "message": "Verification email sent.",
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(request=None)
class SendPhoneOTPView(GenericAPIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        if request.user.is_phone_verified:
            return Response(
                {
                    "success": False,
                    "message": "Phone already verified.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        AccountService.send_phone_otp(request.user)

        return Response(
            {
                "success": True,
                "message": "OTP sent successfully.",
            },
            status=status.HTTP_200_OK,
        )


class VerifyPhoneView(GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = VerifyPhoneSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        otp = serializer.validated_data["otp"]

        try:
            phone_otp = PhoneOTP.objects.get(
                user=request.user,
                code=otp,
                is_used=False,
            )
        except PhoneOTP.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "Invalid OTP.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if phone_otp.is_expired():
            return Response(
                {
                    "success": False,
                    "message": "OTP expired.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        request.user.is_phone_verified = True
        request.user.save(
            update_fields=["is_phone_verified"]
        )

        phone_otp.is_used = True
        phone_otp.save(
            update_fields=["is_used"]
        )

        return Response(
            {
                "success": True,
                "message": "Phone verified.",
            },
            status=status.HTTP_200_OK,
        )


class CreateStoreManagerView(GenericAPIView):
    """
    Allows an approved vendor to invite a manager
    to one of their own stores.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = StoreManagerCreateSerializer

    def post(self, request, *args, **kwargs):
        if request.user.role != User.Roles.VENDOR:
            return Response(
                {
                    "success": False,
                    "message": "Only vendors can create store managers.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            vendor_profile = VendorProfile.objects.get(
                user=request.user
            )
        except VendorProfile.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "Vendor profile not found.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        if vendor_profile.verification_status != "APPROVED":
            return Response(
                {
                    "success": False,
                    "message": "Only approved vendors can create store managers.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        store = get_object_or_404(
            VendorStore,
            pk=serializer.validated_data["store"],
            vendor=vendor_profile,
        )

        try:
            result = AccountService.create_store_manager_invitation(
                vendor_profile=vendor_profile,
                store=store,
                created_by=request.user,
                email=serializer.validated_data["email"],
                first_name=serializer.validated_data["first_name"],
                last_name=serializer.validated_data["last_name"],
                phone_number=serializer.validated_data["phone_number"],
            )

        except PermissionDenied as exc:
            return Response(
                {
                    "success": False,
                    "message": str(exc),
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        except DjangoValidationError as exc:
            return Response(
                {
                    "success": False,
                    "message": exc.messages,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        manager_user = result["user"]
        manager = result["manager"]

        return Response(
            {
                "success": True,
                "message": "Store manager invitation queued successfully.",
                "store_manager": {
                    "id": str(manager.id),
                    "user_id": str(manager_user.id),
                    "first_name": manager_user.first_name,
                    "last_name": manager_user.last_name,
                    "email": manager_user.email,
                    "phone_number": manager_user.phone_number,
                    "store_id": str(store.id),
                    "status": manager.status,
                },
            },
            status=status.HTTP_201_CREATED,
        )


class AcceptStoreManagerInvitationView(GenericAPIView):
    """
    Allows an invited store manager to set their password
    and activate their account using a valid invitation.
    """

    permission_classes = [AllowAny]
    serializer_class = AcceptStoreManagerInvitationSerializer

    def post(self, request, token, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        password = serializer.validated_data["password"]

        try:
            with transaction.atomic():
                invitation = (
                    StoreManagerInvitation.objects
                    .select_for_update()
                    .select_related("manager__user")
                    .get(token=token)
                )

                if not invitation.is_valid:
                    return Response(
                        {
                            "success": False,
                            "message": "Invitation is invalid, expired, or already accepted.",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                manager_user = invitation.manager.user

                if manager_user.is_active or manager_user.is_email_verified:
                    return Response(
                        {
                            "success": False,
                            "message": "This manager account has already been activated.",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                try:
                    validate_password(
                        password,
                        user=manager_user,
                    )
                except DjangoValidationError as exc:
                    raise serializers.ValidationError({
                        "password": exc.messages
                    })

                manager_user.set_password(password)
                manager_user.is_active = True
                manager_user.is_email_verified = True

                manager_user.save(
                    update_fields=[
                        "password",
                        "is_active",
                        "is_email_verified",
                    ]
                )

                invitation.accept()

        except StoreManagerInvitation.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "Invalid invitation token.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {
                "success": True,
                "message": "Store manager account activated successfully. You can now log in.",
            },
            status=status.HTTP_200_OK,
        )