
from datetime import datetime, time, timedelta

from django.db.models import (
    CharField,
    Count,
    Exists,
    F,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Cast, Concat
from django.utils import timezone

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsApprovedVendor

from order.models.order import Order
from order.models.order_fulfillment import OrderFulfillment
from order.models.order_item import OrderItem
from order.models.order_payment import OrderPayment

from vendors.models import (
    Product,
    ProductVariant,
    StoreManager,
    VendorProfile,
    VendorStore,
)

from wallet.models import WalletTransaction


class VendorDashboardOverviewView(APIView):
    """
    Read-only overview for an approved vendor.

    All dashboard data is restricted to stores owned by
    the authenticated vendor.

    Completed sales include only paid, delivered fulfillments.
    Successful refunds are reported separately.
    """

    permission_classes = [
        IsAuthenticated,
        IsApprovedVendor,
    ]

    def get(self, request):
        vendor = VendorProfile.objects.get(
            user=request.user,
        )

        today = timezone.localdate()

        # Use a timezone-aware range so the payment timestamp
        # column can use its index more effectively than __date.
        today_start = timezone.make_aware(
            datetime.combine(today, time.min),
        )
        tomorrow_start = timezone.make_aware(
            datetime.combine(today + timedelta(days=1), time.min),
        )

        # STORES
        stores = VendorStore.objects.filter(
            vendor=vendor,
        )

        store_metrics = stores.aggregate(
            total=Count("pk"),
            active=Count(
                "pk",
                filter=Q(is_active=True),
            ),
            inactive=Count(
                "pk",
                filter=Q(is_active=False),
            ),
            verified=Count(
                "pk",
                filter=Q(is_verified=True),
            ),
        )

        # STORE MANAGERS
        managers = StoreManager.objects.filter(
            vendor=vendor,
        )

        manager_metrics = managers.aggregate(
            total=Count("pk"),
            active=Count(
                "pk",
                filter=Q(
                    status=StoreManager.Status.ACTIVE,
                    user__is_active=True,
                    store__is_active=True,
                ),
            ),
            inactive=Count(
                "pk",
                filter=Q(
                    status=StoreManager.Status.INACTIVE,
                ),
            ),
            suspended=Count(
                "pk",
                filter=Q(
                    status=StoreManager.Status.SUSPENDED,
                ),
            ),
            account_inactive=Count(
                "pk",
                filter=(
                    Q(status=StoreManager.Status.ACTIVE)
                    & (
                        Q(user__is_active=False)
                        | Q(store__is_active=False)
                    )
                ),
            ),
        )

        # FULFILLMENTS
        fulfillments = OrderFulfillment.objects.filter(
            store__vendor=vendor,
        )

        fulfillment_metrics = fulfillments.aggregate(
            total=Count("pk"),
            pending=Count(
                "pk",
                filter=Q(status=OrderFulfillment.Status.PENDING),
            ),
            processing=Count(
                "pk",
                filter=Q(status=OrderFulfillment.Status.PROCESSING),
            ),
            packing=Count(
                "pk",
                filter=Q(status=OrderFulfillment.Status.PACKING),
            ),
            ready_for_dispatch=Count(
                "pk",
                filter=Q(
                    status=OrderFulfillment.Status.READY_FOR_DISPATCH,
                ),
            ),
            dispatched=Count(
                "pk",
                filter=Q(status=OrderFulfillment.Status.DISPATCHED),
            ),
            out_for_delivery=Count(
                "pk",
                filter=Q(
                    status=OrderFulfillment.Status.OUT_FOR_DELIVERY,
                ),
            ),
            delivered=Count(
                "pk",
                filter=Q(status=OrderFulfillment.Status.DELIVERED),
            ),
            cancelled=Count(
                "pk",
                filter=Q(status=OrderFulfillment.Status.CANCELLED),
            ),
            failed=Count(
                "pk",
                filter=Q(status=OrderFulfillment.Status.FAILED),
            ),
        )

        # COMPLETED SALES
        # Refunded and partially refunded orders remain included
        # because these figures represent gross completed sales.
        paid_payment_statuses = [
            Order.PaymentStatus.PAID,
            Order.PaymentStatus.REFUNDED,
            Order.PaymentStatus.PARTIALLY_REFUNDED,
        ]

        completed_fulfillments = fulfillments.filter(
            status=OrderFulfillment.Status.DELIVERED,
            order__payment_status__in=paid_payment_statuses,
        )

        completed_sales = completed_fulfillments.aggregate(
            paid_orders=Count("order_id", distinct=True),
            paid_fulfillments=Count("pk"),
            product_sales=Sum("subtotal"),
            fulfillment_value=Sum("total_amount"),
        )

        # Use EXISTS rather than joining payment rows directly.
        # This prevents multiple successful payment attempts from
        # duplicating fulfillment amounts in today's sales.
        successful_payments_today = OrderPayment.objects.filter(
            order_id=OuterRef("order_id"),
            status=OrderPayment.PaymentStatus.SUCCESSFUL,
            paid_at__gte=today_start,
            paid_at__lt=tomorrow_start,
        )

        today_completed_fulfillments = completed_fulfillments.filter(
            Exists(successful_payments_today),
        )

        today_sales = today_completed_fulfillments.aggregate(
            product_sales=Sum("subtotal"),
            fulfillment_value=Sum("total_amount"),
        )

        sales_metrics = {
            "paid_orders": completed_sales["paid_orders"],
            "paid_fulfillments": completed_sales["paid_fulfillments"],
            "product_sales": completed_sales["product_sales"] or 0,
            "fulfillment_value": completed_sales["fulfillment_value"] or 0,
            "today_product_sales": today_sales["product_sales"] or 0,
            "today_fulfillment_value": today_sales["fulfillment_value"] or 0,
            "currency": "NGN",
        }

        # PRODUCT UNITS SOLD
        paid_items = OrderItem.objects.filter(
            fulfillment__in=completed_fulfillments,
            fulfillment_status=OrderItem.FulfillmentStatus.FULFILLED,
        )

        item_metrics = paid_items.aggregate(
            units_sold=Sum("quantity"),
            item_sales=Sum("subtotal"),
        )

        sales_metrics["units_sold"] = item_metrics["units_sold"] or 0
        sales_metrics["item_sales"] = item_metrics["item_sales"] or 0

        # INVENTORY
        # Parent product stock is excluded when the product has
        # variants. Each tracked variant is counted separately.
        simple_products = Product.objects.filter(
            store__vendor=vendor,
            track_inventory=True,
            variants__isnull=True,
        )

        tracked_variants = ProductVariant.objects.filter(
            product__store__vendor=vendor,
            track_inventory=True,
        )

        low_stock_products = (
            Q(
                low_stock_threshold__isnull=True,
                stock_quantity__lte=5,
            )
            | Q(
                low_stock_threshold__isnull=False,
                stock_quantity__lte=F("low_stock_threshold"),
            )
        )

        product_inventory = simple_products.aggregate(
            tracked_items=Count("pk"),
            low_stock=Count(
                "pk",
                filter=low_stock_products,
            ),
            out_of_stock=Count(
                "pk",
                filter=Q(stock_quantity__lte=0),
            ),
            units_in_stock=Sum("stock_quantity"),
        )

        variant_inventory = tracked_variants.aggregate(
            tracked_items=Count("pk"),
            low_stock=Count(
                "pk",
                filter=low_stock_products,
            ),
            out_of_stock=Count(
                "pk",
                filter=Q(stock_quantity__lte=0),
            ),
            units_in_stock=Sum("stock_quantity"),
        )

        inventory_metrics = {
            "tracked_items": (
                product_inventory["tracked_items"]
                + variant_inventory["tracked_items"]
            ),
            "low_stock": (
                product_inventory["low_stock"]
                + variant_inventory["low_stock"]
            ),
            "out_of_stock": (
                product_inventory["out_of_stock"]
                + variant_inventory["out_of_stock"]
            ),
            "units_in_stock": (
                product_inventory["units_in_stock"] or 0
            ) + (
                variant_inventory["units_in_stock"] or 0
            ),
        }

        # SUCCESSFUL REFUNDS
        # Keep the vendor ownership restriction inside the SQL
        # subquery. This avoids materializing every fulfillment ID
        # and building a potentially huge Python IN-list.
        refund_references = (
            fulfillments.annotate(
                refund_reference=Concat(
                    Value("REF-FULFILLMENT-"),
                    Cast(
                        "pk",
                        output_field=CharField(),
                    ),
                ),
            )
            .values("refund_reference")
        )

        refunds = WalletTransaction.objects.filter(
            reference__in=Subquery(refund_references),
            transaction_type=WalletTransaction.TransactionType.REFUND,
            status=WalletTransaction.Status.SUCCESS,
        )

        refund_metrics = refunds.aggregate(
            count=Count("pk"),
            total_amount=Sum("amount"),
        )

        refund_data = {
            "count": refund_metrics["count"],
            "total_amount": refund_metrics["total_amount"] or 0,
            "currency": "NGN",
        }

        return Response({
            "success": True,
            "data": {
                "stores": store_metrics,
                "managers": manager_metrics,
                "fulfillments": fulfillment_metrics,
                "sales": sales_metrics,
                "inventory": inventory_metrics,
                "refunds": refund_data,
                "generated_at": timezone.now(),
            },
        })
