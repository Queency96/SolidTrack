
from decimal import Decimal

from django.db.models import Count, Q, Sum

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import RiderEarning, RiderStatistics
from .permissions import IsRider
from wallet.models import Wallet


class RiderDashboardView(APIView):
    """
    Earnings and performance overview for the authenticated rider.

    Figures are read from the existing wallet, earning ledger,
    and rider statistics records.
    """

    permission_classes = [IsAuthenticated, IsRider]

    def get(self, request):
        rider = request.user

        earnings = RiderEarning.objects.filter(rider=rider)

        earning_summary = earnings.aggregate(
            total_records=Count("id"),
            total_gross=Sum("gross_amount"),
            total_commission=Sum("commission_amount"),
            total_net=Sum("net_amount"),
            settled_amount=Sum(
                "net_amount",
                filter=Q(status=RiderEarning.Status.SETTLED),
            ),
            pending_amount=Sum(
                "net_amount",
                filter=Q(status=RiderEarning.Status.PENDING),
            ),
            failed_amount=Sum(
                "net_amount",
                filter=Q(status=RiderEarning.Status.FAILED),
            ),
            settled_count=Count(
                "id",
                filter=Q(status=RiderEarning.Status.SETTLED),
            ),
            pending_count=Count(
                "id",
                filter=Q(status=RiderEarning.Status.PENDING),
            ),
            failed_count=Count(
                "id",
                filter=Q(status=RiderEarning.Status.FAILED),
            ),
        )

        wallet_balance = Wallet.objects.filter(
            user=rider,
        ).values_list(
            "balance",
            flat=True,
        ).first()

        statistics = RiderStatistics.objects.filter(
            rider=rider,
        ).first()

        recent_earnings = earnings.select_related(
            "assignment__delivery",
        ).order_by(
            "-created_at",
        )[:5]

        recent_items = [
            {
                "earning_id": str(earning.pk),
                "assignment_id": str(earning.assignment_id), # type: ignore
                "tracking_number": (
                    earning.assignment.delivery.tracking_number
                ),
                "gross_amount": str(earning.gross_amount),
                "commission_amount": str(earning.commission_amount),
                "net_amount": str(earning.net_amount),
                "currency": earning.currency,
                "status": earning.status,
                "created_at": earning.created_at,
                "settled_at": earning.settled_at,
            }
            for earning in recent_earnings
        ]

        return Response({
            "wallet": {
                "balance": str(
                    wallet_balance
                    if wallet_balance is not None
                    else Decimal("0.00")
                ),
                "currency": "NGN",
            },
            "earnings": {
                "total_records": earning_summary["total_records"] or 0,
                "total_gross": str(
                    earning_summary["total_gross"] or Decimal("0.00")
                ),
                "total_commission": str(
                    earning_summary["total_commission"] or Decimal("0.00")
                ),
                "total_net": str(
                    earning_summary["total_net"] or Decimal("0.00")
                ),
                "settled_amount": str(
                    earning_summary["settled_amount"] or Decimal("0.00")
                ),
                "pending_amount": str(
                    earning_summary["pending_amount"] or Decimal("0.00")
                ),
                "failed_amount": str(
                    earning_summary["failed_amount"] or Decimal("0.00")
                ),
                "settled_count": earning_summary["settled_count"] or 0,
                "pending_count": earning_summary["pending_count"] or 0,
                "failed_count": earning_summary["failed_count"] or 0,
            },
            "performance": {
                "completed_deliveries": (
                    statistics.completed_deliveries
                    if statistics
                    else 0
                ),
                "acceptance_rate": (
                    str(statistics.acceptance_rate)
                    if statistics
                    else "0.00"
                ),
                "completion_rate": (
                    str(statistics.completion_rate)
                    if statistics
                    else "0.00"
                ),
                "cancellation_rate": (
                    str(statistics.cancellation_rate)
                    if statistics
                    else "0.00"
                ),
            },
            "recent_earnings": recent_items,
        })
