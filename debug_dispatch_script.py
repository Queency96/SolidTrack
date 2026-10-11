"""
Debug script: run the happy-path setup manually and print
the DispatchResult from the delivery_created call.

Usage:
    python manage.py shell < debug_dispatch.py
"""

from decimal import Decimal
from unittest.mock import patch

from django.db import transaction

from tests.integration.base import (
    add_item_to_cart,
    create_active_cart,
    create_customer,
    create_product,
    create_rider,
    create_vendor_with_store,
    default_shipping_address,
    ensure_dispatch_configuration,
    ensure_pricing_configuration,
    fund_wallet,
)


def _fake_distance(*args, **kwargs):
    return {"distance_km": 5.0, "duration_minutes": 15.0}


@patch(
    "deliveries.distance_service.DistanceService.get_distance",
    side_effect=_fake_distance,
)
@patch(
    "notifications.services.NotificationService.notify",
    return_value=None,
)
def main(_notify, _distance):

    ensure_dispatch_configuration()
    ensure_pricing_configuration()

    customer = create_customer()
    fund_wallet(
        user=customer,
        amount=Decimal("50000.00"),
        reference=f"DEBUG-TOPUP-{customer.id.hex[:8]}",
    )

    vendor_user, vendor, store = create_vendor_with_store()

    product = create_product(
        vendor=vendor,
        store=store,
        name="Debug Product",
        price=Decimal("3000.00"),
    )

    rider, rider_profile = create_rider()

    # --------------------------------------------------
    # Check the dispatch context manually before running.
    # --------------------------------------------------

    from deliveries.dispatch.service import DispatchConfigurationService
    config = DispatchConfigurationService.get_active_config()
    print("=== CONFIG ===")
    print("config:", config)
    print("initial_radius_km:", config.initial_search_radius_km if config else None)
    print("maximum_radius_km:", config.maximum_search_radius_km if config else None)
    print("increment_km:", config.search_radius_increment_km if config else None)
    print()

    from riders.models import RiderProfile
    profile = RiderProfile.objects.get(user=rider)
    print("=== RIDER ===")
    print("rider:", rider.email)
    print("role:", rider.role)
    print("is_active:", rider.is_active)
    print("is_email_verified:", rider.is_email_verified)
    print("is_phone_verified:", rider.is_phone_verified)
    print("profile.is_online:", profile.is_online)
    print("profile.is_available:", profile.is_available)
    print("profile.verification_status:", profile.verification_status)
    print()

    # --------------------------------------------------
    # Run the flow.
    # --------------------------------------------------

    cart = create_active_cart(customer=customer)
    add_item_to_cart(cart=cart, product=product, quantity=1)

    from order.services import CheckoutService
    result = CheckoutService.create_order(
        customer=customer,
        cart=cart,
        shipping_address=default_shipping_address(),
        payment_method="wallet",
        package_size="SMALL",
        delivery_type="INSTANT",
        vehicle_type="BIKE",
    )

    order = result["order"]
    print("=== ORDER ===")
    print("order:", order.order_number)
    print("status:", order.status)
    print()

    from order.services.order_fulfillment_service import OrderFulfillmentService
    from order.models import OrderFulfillment

    fulfillment = OrderFulfillment.objects.get(order=order)

    OrderFulfillmentService.start_processing(fulfillment=fulfillment)
    OrderFulfillmentService.start_packing(fulfillment=fulfillment)

    package = OrderFulfillmentService.create_package(
        fulfillment=fulfillment,
        weight=Decimal("1.500"),
    )

    OrderFulfillmentService.mark_package_packed(package=package)

    # --------------------------------------------------
    # Manually call mark_ready_for_dispatch instead of
    # going through mark_package_ready, so we can catch
    # the exception.
    # --------------------------------------------------

    OrderFulfillmentService.mark_package_ready(package=package)

    fulfillment.refresh_from_db()
    # The auto-transition from mark_package_ready swallows
    # exceptions. Call mark_ready_for_dispatch directly so
    # any failure surfaces.
    if fulfillment.status == fulfillment.Status.PACKING:
        print("Auto-transition did not fire. Calling directly...")
        OrderFulfillmentService.mark_ready_for_dispatch(
            fulfillment=fulfillment,
        )
        fulfillment.refresh_from_db()

    print("fulfillment.status:", fulfillment.status)

    from deliveries.dispatch.coordinator import DispatchCoordinator
    from deliveries.models import Delivery, DeliveryOffer

    delivery = Delivery.objects.filter(fulfillment=fulfillment).first()
    print("delivery:", delivery)
    print("delivery.status:", delivery.status if delivery else None)
    print()

    if delivery is None:
        print("!!! No delivery was created.")
        return

    # Check the pipeline result manually.
    from deliveries.dispatch.pipeline import DispatchPipeline
    from deliveries.dispatch.context import DispatchContext
    from deliveries.dispatch.status import DispatchStatus

    context = DispatchContext(
        delivery=delivery,
        config=config,
        customer=delivery.customer,
        vendor=delivery.vendor,
        store=getattr(delivery, "pickup_store", None),
        attempt=1,
        excluded_rider_ids=set(),
    )

    print("=== PIPELINE ===")
    pipeline_result = DispatchPipeline(context).run()
    print("pipeline status:", pipeline_result.status)
    print("pipeline message:", pipeline_result.message)
    print("pipeline errors:", pipeline_result.errors)
    print("pipeline warnings:", pipeline_result.warnings)
    print()

    print("=== CONTEXT ERRORS ===")
    print("context.errors:", context.errors)
    print("context.warnings:", context.warnings)
    print("context.matches:", len(context.matches))
    print("context.ranked_matches:", len(context.ranked_matches))
    print()

    offers = DeliveryOffer.objects.filter(delivery=delivery)
    print("=== OFFERS ===")
    print("offer count:", offers.count())
    for offer in offers:
        print("  -", offer.rider.email, offer.status)


main()