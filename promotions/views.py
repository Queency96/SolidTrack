
import logging

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from rest_framework import status
from rest_framework.generics import GenericAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from administration.models import ActivityLog
from administration.permissions import HasAdminPermission

from .models import Coupon, CouponRedemption
from .serializers import CouponSerializer, CouponRedemptionSerializer


logger = logging.getLogger(__name__)


class CouponAdminPermissionMixin:
    """
    Select the appropriate granular coupon permission
    according to the HTTP method.

    Read operations:
        administration.view_coupons

    Write operations:
        administration.manage_coupons
    """

    def get_permissions(self):
        permissions = super().get_permissions()

        required_permission = (
            "administration.manage_coupons"
            if self.request.method in (
                "POST",
                "PATCH",
                "PUT",
                "DELETE",
            )
            else "administration.view_coupons"
        )

        for permission in permissions:
            if isinstance(permission, HasAdminPermission):
                permission.required_permission = required_permission

        return permissions


def log_coupon_action(request, action, coupon, changes=None):
    """
    Record coupon administration actions without interrupting
    the operation.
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
            category="PROMOTION_MANAGEMENT",
            target_entity_type="Coupon",
            target_entity_id=str(coupon.pk),
            target_description=f"{coupon.code} - {coupon.name}",
            changes=changes or [],
            ip_address=ip_address,
            response_status=status.HTTP_200_OK,
            endpoint=request.path,
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
        )

    except Exception:
        logger.exception(
            "Failed to create activity log for coupon %s",
            coupon.pk,
        )


class AdminCouponPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class AdminCouponListCreateView(
    CouponAdminPermissionMixin,
    GenericAPIView,
):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    serializer_class = CouponSerializer
    pagination_class = AdminCouponPagination

    def get_queryset(self):
        queryset = Coupon.objects.all().order_by("-created_at")

        search = self.request.query_params.get("search")
        discount_type = self.request.query_params.get("discount_type")
        is_active = self.request.query_params.get("is_active")
        currency = self.request.query_params.get("currency")
        validity = self.request.query_params.get("validity")

        if search:
            queryset = queryset.filter(
                Q(code__icontains=search)
                | Q(name__icontains=search)
                | Q(description__icontains=search)
            )

        if discount_type:
            queryset = queryset.filter(
                discount_type=discount_type.upper()
            )

        if is_active is not None:
            value = is_active.strip().lower()

            if value in ("true", "1", "yes"):
                queryset = queryset.filter(is_active=True)

            elif value in ("false", "0", "no"):
                queryset = queryset.filter(is_active=False)

            else:
                return queryset.none()

        if currency:
            queryset = queryset.filter(
                currency__iexact=currency.strip()
            )

        now = timezone.now()

        if validity == "currently_valid":
            queryset = queryset.filter(
                is_active=True,
                starts_at__lte=now,
                expires_at__gt=now,
            )

        elif validity == "upcoming":
            queryset = queryset.filter(starts_at__gt=now)

        elif validity == "expired":
            queryset = queryset.filter(expires_at__lte=now)

        return queryset

    def get(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(page, many=True)

            return self.get_paginated_response({
                "success": True,
                "message": "Coupons retrieved successfully.",
                "data": serializer.data,
            })

        serializer = self.get_serializer(queryset, many=True)

        return Response({
            "success": True,
            "message": "Coupons retrieved successfully.",
            "data": serializer.data,
        })

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            with transaction.atomic():
                coupon = serializer.save(
                    created_by=request.user,
                    updated_by=request.user,
                )

        except IntegrityError:
            return Response(
                {
                    "success": False,
                    "message": "A coupon with this code already exists.",
                    "errors": {
                        "code": [
                            "This coupon code is already in use."
                        ]
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        log_coupon_action(
            request,
            "Created coupon",
            coupon,
            changes=[
                {
                    "field": "code",
                    "new": coupon.code,
                },
                {
                    "field": "discount_type",
                    "new": coupon.discount_type,
                },
                {
                    "field": "discount_value",
                    "new": str(coupon.discount_value),
                },
            ],
        )

        return Response(
            {
                "success": True,
                "message": "Coupon created successfully.",
                "data": CouponSerializer(coupon).data,
            },
            status=status.HTTP_201_CREATED,
        )


class AdminCouponDetailView(
    CouponAdminPermissionMixin,
    GenericAPIView,
):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    serializer_class = CouponSerializer
    lookup_url_kwarg = "coupon_id"

    def get_queryset(self):
        return Coupon.objects.all()

    def get_object(self):
        return get_object_or_404(
            self.get_queryset(),
            pk=self.kwargs["coupon_id"],
        )

    def get(self, request, *args, **kwargs):
        coupon = self.get_object()

        return Response({
            "success": True,
            "message": "Coupon retrieved successfully.",
            "data": self.get_serializer(coupon).data,
        })

    def patch(self, request, *args, **kwargs):
        coupon = self.get_object()

        old_values = {
            "code": coupon.code,
            "name": coupon.name,
            "discount_type": coupon.discount_type,
            "discount_value": str(coupon.discount_value),
            "is_active": coupon.is_active,
        }

        serializer = self.get_serializer(
            coupon,
            data=request.data,
            partial=True,
        )

        serializer.is_valid(raise_exception=True)

        try:
            with transaction.atomic():
                coupon = serializer.save(updated_by=request.user)

        except IntegrityError:
            return Response(
                {
                    "success": False,
                    "message": "A coupon with this code already exists.",
                    "errors": {
                        "code": [
                            "This coupon code is already in use."
                        ]
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        new_values = {
            "code": coupon.code,
            "name": coupon.name,
            "discount_type": coupon.discount_type,
            "discount_value": str(coupon.discount_value),
            "is_active": coupon.is_active,
        }

        changes = [
            {
                "field": field,
                "old": old_values[field],
                "new": new_values[field],
            }
            for field in old_values
            if old_values[field] != new_values[field]
        ]

        log_coupon_action(
            request,
            "Updated coupon",
            coupon,
            changes=changes,
        )

        return Response({
            "success": True,
            "message": "Coupon updated successfully.",
            "data": self.get_serializer(coupon).data,
        })


class AdminCouponRedemptionPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class AdminCouponRedemptionListView(
    CouponAdminPermissionMixin,
    GenericAPIView,
):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    serializer_class = CouponRedemptionSerializer
    pagination_class = AdminCouponRedemptionPagination

    def get_queryset(self):
        queryset = CouponRedemption.objects.select_related(
            "coupon",
            "order",
            "customer",
        ).order_by("-created_at")

        search = self.request.query_params.get("search")
        coupon_id = self.request.query_params.get("coupon_id")
        customer_id = self.request.query_params.get("customer_id")
        redemption_status = self.request.query_params.get("status")
        code = self.request.query_params.get("coupon_code")

        if search:
            queryset = queryset.filter(
                Q(coupon__code__icontains=search)
                | Q(coupon__name__icontains=search)
                | Q(order__order_number__icontains=search)
                | Q(customer__email__icontains=search)
            )

        if coupon_id:
            queryset = queryset.filter(coupon_id=coupon_id)

        if customer_id:
            queryset = queryset.filter(customer_id=customer_id)

        if redemption_status:
            queryset = queryset.filter(
                status=redemption_status.upper()
            )

        if code:
            queryset = queryset.filter(
                coupon__code__iexact=code.strip()
            )

        return queryset

    def get(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        page = self.paginate_queryset(queryset)

        if page is not None:
            serializer = self.get_serializer(page, many=True)

            return self.get_paginated_response({
                "success": True,
                "message": "Coupon redemptions retrieved successfully.",
                "data": serializer.data,
            })

        serializer = self.get_serializer(queryset, many=True)

        return Response({
            "success": True,
            "message": "Coupon redemptions retrieved successfully.",
            "data": serializer.data,
        })


class AdminCouponRedemptionDetailView(
    CouponAdminPermissionMixin,
    GenericAPIView,
):
    permission_classes = [IsAuthenticated, HasAdminPermission]
    serializer_class = CouponRedemptionSerializer

    def get(self, request, *args, **kwargs):
        redemption = get_object_or_404(
            CouponRedemption.objects.select_related(
                "coupon",
                "order",
                "customer",
            ),
            pk=kwargs["redemption_id"],
        )

        return Response({
            "success": True,
            "message": "Coupon redemption retrieved successfully.",
            "data": self.get_serializer(redemption).data,
        })
