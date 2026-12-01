from decimal import Decimal

from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404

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

from .permissions import IsSolidTrackAdmin
from .serializers import AdminUserSerializer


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


class AdministrationDashboardView(GenericAPIView):
    permission_classes = [IsAuthenticated, IsSolidTrackAdmin]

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


class AdminUserListView(GenericAPIView):
    permission_classes = [IsAuthenticated, IsSolidTrackAdmin]
    serializer_class = AdminUserSerializer
    pagination_class = AdminUserPagination

    def get_queryset(self):
        from django.db.models import Q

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

        
class AdminUserDetailView(GenericAPIView):
    permission_classes = [IsAuthenticated, IsSolidTrackAdmin]
    serializer_class = AdminUserSerializer
    queryset = User.objects.all()

    def get(self, request, user_id, *args, **kwargs):
        user = get_object_or_404(self.get_queryset(), pk=user_id)

        return Response({
            "success": True,
            "message": "User retrieved successfully.",
            "data": self.get_serializer(user).data,
        })