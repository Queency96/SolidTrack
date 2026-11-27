
"""
Signals for the vendors app.
"""

from django.db import transaction
from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from django.utils.text import slugify

from vendors.models import (
    Product,
    ProductOption,
    CategoryOption,
    ProductVariant,
    StoreManager,
)

from notifications.services import NotificationService
from notifications.models import Notification


# ============================================================
# INVENTORY STATE
# ============================================================

def _previous_inventory_state(instance, sender):
    """
    Retrieve the previously persisted inventory state.

    Used to detect transitions into low stock without adding
    another database field.
    """

    if instance._state.adding or not instance.pk:
        return None

    return (
        sender.objects
        .filter(pk=instance.pk)
        .values(
            "stock_quantity",
            "track_inventory",
            "low_stock_threshold",
        )
        .first()
    )


def _was_low_stock(previous_state, instance):
    """
    Determine whether the previous persisted state was low stock.
    """

    if previous_state is None:
        return False

    if not previous_state["track_inventory"]:
        return False

    previous_threshold = previous_state["low_stock_threshold"]

    if previous_threshold is None:
        previous_threshold = instance.DEFAULT_LOW_STOCK_THRESHOLD

    return (
        previous_state["stock_quantity"] <= previous_threshold
    )


# ============================================================
# NOTIFICATION RECIPIENTS
# ============================================================

def _get_inventory_recipients(product):
    """
    Return the vendor owner and active Store Manager assigned
    to the product's store.

    Duplicate recipients are removed.
    """

    recipients = {}

    vendor_user = product.vendor.user

    if vendor_user and vendor_user.is_active:
        recipients[vendor_user.pk] = vendor_user

    assignment = (
        StoreManager.objects
        .select_related(
            "user",
            "store",
        )
        .filter(
            vendor=product.vendor,
            store=product.store,
            status=StoreManager.Status.ACTIVE,
            user__is_active=True, # type: ignore
            store__is_active=True,
        )
        .first()
    )

    if assignment and assignment.is_active:
        recipients[assignment.user_id] = assignment.user

    return list(recipients.values())


# ============================================================
# LOW-STOCK NOTIFICATIONS
# ============================================================

def _send_low_stock_notifications(
    *,
    product,
    inventory_item,
    is_variant=False,
):
    """
    Notify the vendor owner and active Store Manager when
    an inventory item enters its low-stock state.
    """

    store = product.store
    quantity = inventory_item.stock_quantity

    if is_variant:
        item_name = inventory_item.name

        title = "Low Stock: Product Variant"

        message = (
            f"The variant '{item_name}' of product "
            f"'{product.name}' at store '{store.name}' "
            f"has reached low stock. "
            f"Remaining quantity: {quantity}."
        )

    else:
        item_name = product.name

        title = "Low Stock: Product"

        message = (
            f"Product '{product.name}' at store "
            f"'{store.name}' has reached low stock. "
            f"Remaining quantity: {quantity}."
        )

    data = {
        "event": "LOW_STOCK",
        "store_id": str(store.pk),
        "store_name": store.name,
        "product_id": str(product.pk),
        "product_name": product.name,
        "inventory_type": (
            "variant" if is_variant else "product"
        ),
        "inventory_id": str(inventory_item.pk),
        "inventory_name": item_name,

        # Inventory values
        "quantity": quantity,
        "threshold": inventory_item.effective_low_stock_threshold,

        # Backward-compatible keys
        "stock_quantity": quantity,
        "low_stock_threshold": (
            inventory_item.effective_low_stock_threshold
        ),
    }

    for user in _get_inventory_recipients(product):

        NotificationService.notify(
            user=user,
            title=title,
            message=message,
            notification_type=(
                Notification.NotificationType.LOW_STOCK
            ),
            data=data,
            send_email=True,
            send_sms=False,
            send_push=True,
        )


def _process_low_stock_transition(
    *,
    instance,
    previous_state,
    is_variant=False,
):
    """
    Send notifications only when inventory enters low stock.

    Repeated saves while stock remains low do not generate
    duplicate notifications.

    When stock rises above the threshold, a later reduction
    can generate another notification.
    """

    if not instance.track_inventory:
        return

    if not instance.is_low_stock:
        return

    if _was_low_stock(previous_state, instance):
        return

    if is_variant:

        product = (
            Product.objects
            .select_related(
                "vendor__user",
                "store",
            )
            .get(pk=instance.product_id)
        )

    else:

        product = (
            Product.objects
            .select_related(
                "vendor__user",
                "store",
            )
            .get(pk=instance.pk)
        )

    if not product.store_id: # type: ignore
        return

    if not product.store.is_active:
        return

    _send_low_stock_notifications(
        product=product,
        inventory_item=instance,
        is_variant=is_variant,
    )




# ============================================================
# PRODUCT INVENTORY SIGNALS
# ============================================================

@receiver(pre_save, sender=Product)
def capture_product_inventory_state(sender, instance, **kwargs):
    """
    Capture previous inventory state only when inventory
    fields are included in the save operation.
    """

    update_fields = kwargs.get("update_fields")

    inventory_fields = {
        "stock_quantity",
        "track_inventory",
        "low_stock_threshold",
    }

    should_process = (
        update_fields is None
        or bool(inventory_fields.intersection(update_fields))
    )

    instance._process_low_stock_signal = should_process

    if not should_process:
        instance._previous_low_stock_state = None
        return

    instance._previous_low_stock_state = (
        _previous_inventory_state(instance, sender)
    )


@receiver(post_save, sender=Product)
def process_product_low_stock(sender, instance, **kwargs):
    """
    Process Product low-stock transitions only when
    inventory fields were saved.
    """

    if not getattr(instance, "_process_low_stock_signal", False):
        return

    previous_state = getattr(
        instance,
        "_previous_low_stock_state",
        None,
    )

    try:
        _process_low_stock_transition(
            instance=instance,
            previous_state=previous_state,
            is_variant=False,
        )
    finally:
        instance._process_low_stock_signal = False


# ============================================================
# PRODUCT VARIANT INVENTORY SIGNALS
# ============================================================

@receiver(pre_save, sender=ProductVariant)
def capture_variant_inventory_state(sender, instance, **kwargs):
    """
    Capture previous variant inventory state only when inventory
    fields are included in the save operation.
    """

    update_fields = kwargs.get("update_fields")

    inventory_fields = {
        "stock_quantity",
        "track_inventory",
        "low_stock_threshold",
    }

    should_process = (
        update_fields is None
        or bool(inventory_fields.intersection(update_fields))
    )

    instance._process_low_stock_signal = should_process

    if not should_process:
        instance._previous_low_stock_state = None
        return

    instance._previous_low_stock_state = (
        _previous_inventory_state(instance, sender)
    )


@receiver(post_save, sender=ProductVariant)
def process_variant_low_stock(sender, instance, **kwargs):
    """
    Process ProductVariant low-stock transitions only when
    inventory fields were saved.
    """

    if not getattr(instance, "_process_low_stock_signal", False):
        return

    previous_state = getattr(
        instance,
        "_previous_low_stock_state",
        None,
    )

    try:
        _process_low_stock_transition(
            instance=instance,
            previous_state=previous_state,
            is_variant=True,
        )
    finally:
        instance._process_low_stock_signal = False



# # ============================================================
# # PRODUCT INVENTORY SIGNALS
# # ============================================================

# @receiver(pre_save, sender=Product)
# def capture_product_inventory_state(sender, instance, **kwargs):
#     """
#     Capture the persisted Product inventory state before saving.
#     """

#     instance._previous_low_stock_state = (
#         _previous_inventory_state(instance, sender)
#     )


# @receiver(post_save, sender=Product)
# def process_product_low_stock(sender, instance, **kwargs):
#     """
#     Process Product low-stock transitions.
#     """

#     previous_state = getattr(
#         instance,
#         "_previous_low_stock_state",
#         None,
#     )

#     _process_low_stock_transition(
#         instance=instance,
#         previous_state=previous_state,
#         is_variant=False,
#     )


# # ============================================================
# # PRODUCT VARIANT INVENTORY SIGNALS
# # ============================================================

# @receiver(pre_save, sender=ProductVariant)
# def capture_variant_inventory_state(sender, instance, **kwargs):
#     """
#     Capture the persisted ProductVariant inventory state
#     before saving.
#     """

#     instance._previous_low_stock_state = (
#         _previous_inventory_state(instance, sender)
#     )


# @receiver(post_save, sender=ProductVariant)
# def process_variant_low_stock(sender, instance, **kwargs):
#     """
#     Process ProductVariant low-stock transitions.
#     """

#     previous_state = getattr(
#         instance,
#         "_previous_low_stock_state",
#         None,
#     )

#     _process_low_stock_transition(
#         instance=instance,
#         previous_state=previous_state,
#         is_variant=True,
#     )


# ============================================================
# PRODUCT CATEGORY OPTION CREATION
# ============================================================

@receiver(post_save, sender=Product)
def create_product_options_from_category(
    sender,
    instance,
    created,
    **kwargs,
):
    """
    Auto-create ProductOption records from CategoryOption
    templates when a product is created.

    Existing options are preserved.
    """

    if not created:
        return

    category = instance.category

    if not category:
        return

    category_options = CategoryOption.objects.filter(
        category=category,
        is_active=True,
    ).select_related("category")

    with transaction.atomic():

        for cat_option in category_options:

            option_exists = ProductOption.objects.filter(
                product=instance,
                name__iexact=cat_option.name, # type: ignore
            ).exists()

            if not option_exists:

                ProductOption.objects.create(
                    product=instance,
                    name=cat_option.name,  # type: ignore
                    slug=slugify(cat_option.name), # type: ignore
                    sort_order=cat_option.sort_order, # type: ignore
                    is_active=True, # type: ignore
                )
