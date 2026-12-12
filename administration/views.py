
import logging
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Sum, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from rest_framework import status
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination

from accounts.models import User
from vendors.models import VendorProfile
from riders.models import RiderProfile
from order.models import Order, OrderPayment
from deliveries.models import Delivery

from .permissions import HasAdminPermission
from .serializers import (
    AdminUserSerializer,
    AdminUserStatusSerializer,
    AdminUserRoleSerializer,
    AdminVendorSerializer,
    AdminVendorVerificationSerializer,
    AdminRiderSerializer,
    AdminRiderVerificationSerializer,
    AdminDeliverySerializer,
    AdminOrderPaymentSerializer,
)
from .models import ActivityLog


logger = logging.getLogger(__name__)


# ============================================================
# Dashboard Helpers
# ============================================================

def get_status_counts(queryset, field="status"):
    return list(
        queryset.values(field)
        .annotate(total=Count("id"))
        .order_by(field)
    )


def get_revenue_by_currency(queryset):
    results = (
        queryset.values("currency")
        .annotate(total=Sum("amount"))
        .order_by("currency")
    )

    return [
        {
            "currency": item["currency"],
            "total": str(item["total"] or Decimal("0.00")),
        }
        for item in results
    ]


# ============================================================
# Administration Dashboard
# ============================================================

class AdministrationDashboardView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.view_admin_dashboard"

    def get(self, request, *args, **kwargs):
        users = User.objects.all()
        vendors = VendorProfile.objects.all()
        riders = RiderProfile.objects.all()
        orders = Order.objects.all()
        deliveries = Delivery.objects.all()
        payments = OrderPayment.objects.all()

        successful_payments = payments.filter(
            status=OrderPayment.PaymentStatus.SUCCESSFUL,
        )

        data = {
            "overview": {
                "total_users": users.count(),
                "total_vendors": vendors.count(),
                "total_riders": riders.count(),
                "total_orders": orders.count(),
                "total_deliveries": deliveries.count(),
                "total_payment_transactions": payments.count(),
            },
            "users": {
                "by_role": get_status_counts(users, field="role"),
            },
            "vendors": {
                "by_verification_status": get_status_counts(
                    vendors,
                    field="verification_status",
                ),
                "pending_approvals": vendors.filter(
                    verification_status=VendorProfile.VerificationStatus.PENDING,
                ).count(),
            },
            "riders": {
                "by_verification_status": get_status_counts(
                    riders,
                    field="verification_status",
                ),
                "pending_approvals": riders.filter(
                    verification_status=RiderProfile.VerificationStatus.PENDING,
                ).count(),
                "online": riders.filter(is_online=True).count(),
                "available": riders.filter(is_available=True).count(),
            },
            "orders": {
                "by_status": get_status_counts(orders),
                "by_payment_status": get_status_counts(
                    orders,
                    field="payment_status",
                ),
            },
            "deliveries": {
                "by_status": get_status_counts(deliveries),
                "by_payment_status": get_status_counts(
                    deliveries,
                    field="payment_status",
                ),
            },
            "payments": {
                "by_status": get_status_counts(payments),
                "by_provider": get_status_counts(
                    payments,
                    field="provider",
                ),
                "by_payment_method": get_status_counts(
                    payments,
                    field="payment_method",
                ),
                "successful_count": successful_payments.count(),
                "successful_revenue": get_revenue_by_currency(
                    successful_payments,
                ),
            },
        }

        return Response(
            {
                "success": True,
                "message": "Administration dashboard retrieved successfully.",
                "data": data,
            },
            status=status.HTTP_200_OK,
        )


# ============================================================
# User Management - Pagination
# ============================================================

class AdminUserPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data):
        return Response({
            "success": True,
            "message": "Users retrieved successfully.",
            "data": {
                "count": self.page.paginator.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "results": data,
            },
        })


# ============================================================
# User Management - List, Search and Filtering
# ============================================================

class AdminUserListView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.view_users"

    serializer_class = AdminUserSerializer
    pagination_class = AdminUserPagination

    def get_queryset(self):
        queryset = User.objects.all().order_by("-date_joined")

        search = self.request.query_params.get("search")
        role = self.request.query_params.get("role")
        is_active = self.request.query_params.get("is_active")

        if search:
            queryset = queryset.filter(
                Q(email__icontains=search)
                | Q(phone_number__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )

        if role:
            queryset = queryset.filter(role=role.upper())

        if is_active is not None:
            if is_active.lower() in ("true", "1"):
                queryset = queryset.filter(is_active=True)
            elif is_active.lower() in ("false", "0"):
                queryset = queryset.filter(is_active=False)
            else:
                queryset = queryset.none()

        return queryset

    def get(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)

        return Response({
            "success": True,
            "message": "Users retrieved successfully.",
            "data": {
                "count": len(serializer.data),
                "results": serializer.data,
            },
        })


# ============================================================
# User Management - User Details
# ============================================================

class AdminUserDetailView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.view_users"

    serializer_class = AdminUserSerializer
    queryset = User.objects.all()

    def get(self, request, user_id, *args, **kwargs):
        user = get_object_or_404(
            self.get_queryset(),
            pk=user_id,
        )

        return Response({
            "success": True,
            "message": "User retrieved successfully.",
            "data": self.get_serializer(user).data,
        })


# ============================================================
# Administration Activity Logging
# ============================================================

def log_admin_user_action(
    request,
    target,
    action,
    changes,
):
    """
    Record administrator user-management actions.
    """

    try:
        forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")

        ip_address = (
            forwarded_for.split(",")[0].strip()
            if forwarded_for
            else request.META.get("REMOTE_ADDR")
        )

        ActivityLog.objects.create(
            actor=request.user,
            action=action,
            category="USER_MANAGEMENT",
            target_entity_type="User",
            target_entity_id=str(target.pk),
            target_description=target.email,
            changes=changes,
            ip_address=ip_address,
            response_status=status.HTTP_200_OK,
            endpoint=request.path,
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

    except Exception:
        logger.exception(
            "Failed to record administrator action: %s",
            action,
        )


# ============================================================
# User Management - Activate / Deactivate
# ============================================================

class AdminUserStatusView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.manage_users"

    serializer_class = AdminUserStatusSerializer
    queryset = User.objects.all()

    def patch(self, request, user_id, *args, **kwargs):
        target = get_object_or_404(
            self.get_queryset(),
            pk=user_id,
        )

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_status = serializer.validated_data["is_active"]

        # Prevent administrators from deactivating themselves.
        if target.pk == request.user.pk and not new_status:
            return Response(
                {
                    "success": False,
                    "message": "You cannot deactivate your own account.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Protect superuser accounts.
        if target.is_superuser and not new_status:
            return Response(
                {
                    "success": False,
                    "message": (
                        "A superuser account cannot be deactivated "
                        "through this endpoint."
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        old_status = target.is_active

        if old_status == new_status:
            return Response({
                "success": True,
                "message": (
                    "User account status is already set "
                    "to the requested value."
                ),
                "data": AdminUserSerializer(target).data,
            })

        target.is_active = new_status
        target.save(update_fields=["is_active"])

        action = (
            "User account activated"
            if new_status
            else "User account deactivated"
        )

        log_admin_user_action(
            request=request,
            target=target,
            action=action,
            changes=[
                {
                    "field": "is_active",
                    "old_value": old_status,
                    "new_value": new_status,
                }
            ],
        )

        return Response({
            "success": True,
            "message": action + " successfully.",
            "data": AdminUserSerializer(target).data,
        })


# ============================================================
# User Management - Change Role
# ============================================================

class AdminUserRoleView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.manage_users"

    serializer_class = AdminUserRoleSerializer
    queryset = User.objects.all()

    def patch(self, request, user_id, *args, **kwargs):
        target = get_object_or_404(
            self.get_queryset(),
            pk=user_id,
        )

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_role = serializer.validated_data["role"]

        # Prevent administrators from changing their own role.
        if target.pk == request.user.pk:
            return Response(
                {
                    "success": False,
                    "message": "You cannot change your own role.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Protect superuser accounts.
        if target.is_superuser:
            return Response(
                {
                    "success": False,
                    "message": (
                        "A superuser's role cannot be changed "
                        "through this endpoint."
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        old_role = target.role

        if old_role == new_role:
            return Response({
                "success": True,
                "message": "User already has the requested role.",
                "data": AdminUserSerializer(target).data,
            })

        target.role = new_role
        target.save(update_fields=["role"])

        log_admin_user_action(
            request=request,
            target=target,
            action="User role changed",
            changes=[
                {
                    "field": "role",
                    "old_value": old_role,
                    "new_value": new_role,
                }
            ],
        )

        return Response({
            "success": True,
            "message": "User role updated successfully.",
            "data": AdminUserSerializer(target).data,
        })


# ============================================================
# Vendor Management - Pagination
# ============================================================

class AdminVendorPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data):
        return Response({
            "success": True,
            "message": "Vendors retrieved successfully.",
            "data": {
                "count": self.page.paginator.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "results": data,
            },
        })


# ============================================================
# Vendor Management - List, Search and Filtering
# ============================================================

class AdminVendorListView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.view_vendors"

    serializer_class = AdminVendorSerializer
    pagination_class = AdminVendorPagination

    def get_queryset(self):
        queryset = (
            VendorProfile.objects
            .select_related("user", "approved_by")
            .all()
            .order_by("-created_at")
        )

        search = self.request.query_params.get("search")
        verification_status = (
            self.request.query_params.get("verification_status")
        )

        if search:
            queryset = queryset.filter(
                Q(company_name__icontains=search)
                | Q(business_registration_number__icontains=search)
                | Q(tax_number__icontains=search)
                | Q(user__email__icontains=search)
                | Q(user__phone_number__icontains=search)
            )

        if verification_status:
            queryset = queryset.filter(
                verification_status=verification_status.upper()
            )

        return queryset

    def get(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)

        return Response({
            "success": True,
            "message": "Vendors retrieved successfully.",
            "data": {
                "count": len(serializer.data),
                "results": serializer.data,
            },
        })


# ============================================================
# Vendor Management - Vendor Details
# ============================================================

class AdminVendorDetailView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.view_vendors"

    serializer_class = AdminVendorSerializer

    def get(self, request, vendor_id, *args, **kwargs):
        vendor = get_object_or_404(
            VendorProfile.objects.select_related(
                "user",
                "approved_by",
            ),
            pk=vendor_id,
        )

        return Response({
            "success": True,
            "message": "Vendor retrieved successfully.",
            "data": self.get_serializer(vendor).data,
        })


# ============================================================
# Vendor Management - Audit Logging
# ============================================================

def log_admin_vendor_action(
    request,
    vendor,
    action,
    changes,
):
    try:
        forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")

        ip_address = (
            forwarded_for.split(",")[0].strip()
            if forwarded_for
            else request.META.get("REMOTE_ADDR")
        )

        ActivityLog.objects.create(
            actor=request.user,
            action=action,
            category="VENDOR_MANAGEMENT",
            target_entity_type="VendorProfile",
            target_entity_id=str(vendor.pk),
            target_description=(
                vendor.company_name
                or vendor.user.email
            ),
            changes=changes,
            ip_address=ip_address,
            response_status=status.HTTP_200_OK,
            endpoint=request.path,
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

    except Exception:
        logger.exception(
            "Failed to record administrator vendor action: %s",
            action,
        )


# ============================================================
# Vendor Management - Approve / Reject
# ============================================================

class AdminVendorVerificationView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.manage_vendors"

    serializer_class = AdminVendorVerificationSerializer

    def patch(self, request, vendor_id, *args, **kwargs):
        with transaction.atomic():
            vendor = get_object_or_404(
                VendorProfile.objects.select_for_update(of=("self",)).select_related(
                    "user",
                    "approved_by",
                ),
                pk=vendor_id,
            )

            serializer = self.get_serializer(
                data=request.data,
                context={"vendor": vendor},
            )
            serializer.is_valid(raise_exception=True)

            new_status = serializer.validated_data[
                "verification_status"
            ]

            rejection_reason = serializer.validated_data.get(
                "rejection_reason",
                "",
            )

            old_status = vendor.verification_status
            old_reason = vendor.rejection_reason

            if new_status == VendorProfile.VerificationStatus.APPROVED:
                vendor.verification_status = (
                    VendorProfile.VerificationStatus.APPROVED
                )
                vendor.approved_by = request.user
                vendor.approved_at = timezone.now()
                vendor.rejection_reason = ""

            else:
                vendor.verification_status = (
                    VendorProfile.VerificationStatus.REJECTED
                )
                vendor.approved_by = None
                vendor.approved_at = None
                vendor.rejection_reason = rejection_reason

            if (
                old_status == vendor.verification_status
                and old_reason == vendor.rejection_reason
                and (
                    new_status != VendorProfile.VerificationStatus.APPROVED
                    or vendor.approved_by_id == request.user.pk
                )
            ):
                return Response({
                    "success": True,
                    "message": (
                        "Vendor already has the requested verification status."
                    ),
                    "data": AdminVendorSerializer(vendor).data,
                })

            vendor.save(
                update_fields=[
                    "verification_status",
                    "approved_by",
                    "approved_at",
                    "rejection_reason",
                    "updated_at",
                ]
            )

            action = (
                "Vendor approved"
                if new_status == VendorProfile.VerificationStatus.APPROVED
                else "Vendor rejected"
            )

            log_admin_vendor_action(
                request=request,
                vendor=vendor,
                action=action,
                changes=[
                    {
                        "field": "verification_status",
                        "old_value": old_status,
                        "new_value": new_status,
                    },
                    {
                        "field": "rejection_reason",
                        "old_value": old_reason,
                        "new_value": vendor.rejection_reason,
                    },
                ],
            )

        return Response({
            "success": True,
            "message": action + " successfully.",
            "data": AdminVendorSerializer(vendor).data,
        })


# ============================================================
# Rider Management - Pagination
# ============================================================

class AdminRiderPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data):
        return Response({
            "success": True,
            "message": "Riders retrieved successfully.",
            "data": {
                "count": self.page.paginator.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "results": data,
            },
        })


# ============================================================
# Rider Management - Audit Logging
# ============================================================

def log_admin_rider_action(
    request,
    action,
    rider,
    changes=None,
):
    """
    Record an administrative rider-management action.
    Audit logging must not interrupt the main operation.
    """
    try:
        ActivityLog.objects.create(
            actor=request.user,
            action=action,
            category="RIDER_MANAGEMENT",
            target_entity_type="RiderProfile",
            target_entity_id=str(rider.pk),
            target_description=rider.user.email,
            changes=changes or [],
            ip_address=request.META.get("REMOTE_ADDR"),
            endpoint=request.path,
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )
    except Exception:
        logging.exception(
            "Failed to create rider administration activity log."
        )


# ============================================================
# Rider Management - List, Search and Filtering
# ============================================================

class AdminRiderListView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.view_riders"

    serializer_class = AdminRiderSerializer
    pagination_class = AdminRiderPagination

    def get_queryset(self):
        queryset = RiderProfile.objects.select_related(
            "user",
            "approved_by",
            "user__location",
            "user__rider_statistics",
        ).order_by("-created_at")

        params = self.request.query_params

        search = params.get("search")
        if search:
            queryset = queryset.filter(
                Q(user__email__icontains=search)
                | Q(user__phone_number__icontains=search)
                | Q(user__first_name__icontains=search)
                | Q(user__last_name__icontains=search)
                | Q(vehicle_plate_number__icontains=search)
                | Q(nin__icontains=search)
            )

        verification_status = params.get("verification_status")
        if verification_status:
            queryset = queryset.filter(
                verification_status=verification_status.upper()
            )

        vehicle_type = params.get("vehicle_type")
        if vehicle_type:
            queryset = queryset.filter(
                vehicle_type=vehicle_type.upper()
            )

        is_online = params.get("is_online")
        if is_online is not None:
            if is_online.lower() in ("true", "1", "yes"):
                queryset = queryset.filter(is_online=True)
            elif is_online.lower() in ("false", "0", "no"):
                queryset = queryset.filter(is_online=False)

        is_available = params.get("is_available")
        if is_available is not None:
            if is_available.lower() in ("true", "1", "yes"):
                queryset = queryset.filter(is_available=True)
            elif is_available.lower() in ("false", "0", "no"):
                queryset = queryset.filter(is_available=False)

        return queryset

    def get(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)

        return Response({
            "success": True,
            "message": "Riders retrieved successfully.",
            "data": serializer.data,
        })


# ============================================================
# Rider Management - Details
# ============================================================

class AdminRiderDetailView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.view_riders"

    serializer_class = AdminRiderSerializer

    def get(self, request, rider_id, *args, **kwargs):
        rider = get_object_or_404(
            RiderProfile.objects.select_related(
                "user",
                "approved_by",
                "user__location",
                "user__rider_statistics",
            ),
            pk=rider_id,
        )

        serializer = self.get_serializer(rider)

        return Response({
            "success": True,
            "message": "Rider retrieved successfully.",
            "data": serializer.data,
        })


# ============================================================
# Rider Management - Approve / Reject
# ============================================================

class AdminRiderVerificationView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.manage_riders"

    serializer_class = AdminRiderVerificationSerializer

    def patch(self, request, rider_id, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        verification_status = serializer.validated_data[
            "verification_status"
        ]
        rejection_reason = serializer.validated_data.get(
            "rejection_reason",
            "",
        )

        with transaction.atomic():
            rider = get_object_or_404(
                RiderProfile.objects.select_related(
                    "user",
                    "approved_by",
                ).select_for_update(of=("self",)),
                pk=rider_id,
            )

            old_status = rider.verification_status
            old_rejection_reason = rider.rejection_reason

            if verification_status == "APPROVED":
                rider.verification_status = (
                    RiderProfile.VerificationStatus.APPROVED
                )
                rider.approved_by = request.user
                rider.approved_at = timezone.now()
                rider.rejection_reason = ""

            else:
                rider.verification_status = (
                    RiderProfile.VerificationStatus.REJECTED
                )
                rider.approved_by = None
                rider.approved_at = None
                rider.rejection_reason = rejection_reason

            rider.save(
                update_fields=[
                    "verification_status",
                    "approved_by",
                    "approved_at",
                    "rejection_reason",
                    "updated_at",
                ]
            )

            log_admin_rider_action(
                request=request,
                action=(
                    "Approved rider registration"
                    if verification_status == "APPROVED"
                    else "Rejected rider registration"
                ),
                rider=rider,
                changes=[
                    {
                        "field": "verification_status",
                        "old": old_status,
                        "new": rider.verification_status,
                    },
                    {
                        "field": "rejection_reason",
                        "old": old_rejection_reason,
                        "new": rider.rejection_reason,
                    },
                ],
            )

        response_serializer = AdminRiderSerializer(
            rider,
            context=self.get_serializer_context(),
        )

        return Response({
            "success": True,
            "message": (
                "Rider registration approved successfully."
                if verification_status == "APPROVED"
                else "Rider registration rejected successfully."
            ),
            "data": response_serializer.data,
        }, status=status.HTTP_200_OK)


# ============================================================
# Delivery Management - Pagination
# ============================================================

class AdminDeliveryPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data):
        return Response({
            "success": True,
            "message": "Deliveries retrieved successfully.",
            "data": {
                "count": self.page.paginator.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "results": data,
            },
        })


# ============================================================
# Delivery Management - List, Search and Filtering
# ============================================================

class AdminDeliveryListView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.view_deliveries"

    serializer_class = AdminDeliverySerializer
    pagination_class = AdminDeliveryPagination

    def get_queryset(self):
        queryset = Delivery.objects.select_related(
            "customer",
            "vendor",
            "pickup_store",
            "fulfillment",
        ).order_by("-created_at")

        params = self.request.query_params

        search = params.get("search")
        if search:
            queryset = queryset.filter(
                Q(tracking_number__icontains=search)
                | Q(customer__email__icontains=search)
                | Q(customer__phone_number__icontains=search)
                | Q(vendor__company_name__icontains=search)
                | Q(pickup_store_name__icontains=search)
            )

        delivery_status = params.get("status")
        if delivery_status:
            queryset = queryset.filter(
                status=delivery_status.upper()
            )

        payment_status = params.get("payment_status")
        if payment_status:
            queryset = queryset.filter(
                payment_status=payment_status.upper()
            )

        delivery_type = params.get("delivery_type")
        if delivery_type:
            queryset = queryset.filter(
                delivery_type=delivery_type.upper()
            )

        vehicle_type = params.get("vehicle_type")
        if vehicle_type:
            queryset = queryset.filter(
                vehicle_type=vehicle_type.upper()
            )

        vendor_id = params.get("vendor_id")
        if vendor_id:
            queryset = queryset.filter(vendor_id=vendor_id)

        customer_id = params.get("customer_id")
        if customer_id:
            queryset = queryset.filter(customer_id=customer_id)

        return queryset

    def get(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)

        return Response({
            "success": True,
            "message": "Deliveries retrieved successfully.",
            "data": serializer.data,
        })


# ============================================================
# Delivery Management - Details
# ============================================================

class AdminDeliveryDetailView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.view_deliveries"

    serializer_class = AdminDeliverySerializer

    def get(self, request, delivery_id, *args, **kwargs):
        delivery = get_object_or_404(
            Delivery.objects.select_related(
                "customer",
                "vendor",
                "pickup_store",
                "fulfillment",
            ),
            pk=delivery_id,
        )

        serializer = self.get_serializer(delivery)

        return Response({
            "success": True,
            "message": "Delivery retrieved successfully.",
            "data": serializer.data,
        })


# ============================================================
# Payment Management - Pagination
# ============================================================

class AdminPaymentPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data):
        return Response({
            "success": True,
            "message": "Payments retrieved successfully.",
            "data": {
                "count": self.page.paginator.count,
                "next": self.get_next_link(),
                "previous": self.get_previous_link(),
                "results": data,
            },
        })


# ============================================================
# Payment Management - List, Search and Filtering
# ============================================================

class AdminPaymentListView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.view_payments"

    serializer_class = AdminOrderPaymentSerializer
    pagination_class = AdminPaymentPagination

    def get_queryset(self):
        queryset = OrderPayment.objects.select_related(
            "order",
            "user",
        ).order_by("-created_at")

        params = self.request.query_params

        search = params.get("search")
        if search:
            queryset = queryset.filter(
                Q(reference__icontains=search)
                | Q(provider_reference__icontains=search)
                | Q(order__order_number__icontains=search)
                | Q(user__email__icontains=search)
                | Q(user__phone_number__icontains=search)
            )

        payment_status = params.get("status")
        if payment_status:
            queryset = queryset.filter(
                status=payment_status.upper(),
            )

        payment_method = params.get("payment_method")
        if payment_method:
            queryset = queryset.filter(
                payment_method=payment_method.upper(),
            )

        provider = params.get("provider")
        if provider:
            queryset = queryset.filter(
                provider=provider.upper(),
            )

        currency = params.get("currency")
        if currency:
            queryset = queryset.filter(
                currency=currency.upper(),
            )

        order_id = params.get("order_id")
        if order_id:
            queryset = queryset.filter(
                order_id=order_id,
            )

        user_id = params.get("user_id")
        if user_id:
            queryset = queryset.filter(
                user_id=user_id,
            )

        return queryset

    def get(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(
                page,
                many=True,
            )
            return self.get_paginated_response(
                serializer.data,
            )

        serializer = self.get_serializer(
            queryset,
            many=True,
        )

        return Response({
            "success": True,
            "message": "Payments retrieved successfully.",
            "data": serializer.data,
        })


# ============================================================
# Payment Management - Details
# ============================================================

class AdminPaymentDetailView(GenericAPIView):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    required_permission = "administration.view_payments"

    serializer_class = AdminOrderPaymentSerializer

    def get(self, request, payment_id, *args, **kwargs):
        payment = get_object_or_404(
            OrderPayment.objects.select_related(
                "order",
                "user",
            ),
            pk=payment_id,
        )

        serializer = self.get_serializer(payment)

        return Response({
            "success": True,
            "message": "Payment retrieved successfully.",
            "data": serializer.data,
        })
