"""
Shared helpers for integration tests.

Helpers must tolerate the fact that accounts.signals creates
profile rows (CustomerProfile, VendorProfile, RiderProfile)
the moment User is created. All profile helpers therefore use
get_or_create and update on the existing row rather than
calling create() a second time.
"""

import uuid

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone

from cart.models import Cart, CartItem
from customers.models import CustomerProfile
from deliveries.models import (
    DispatchConfiguration,
    PricingConfiguration,
)
from riders.models import (
    PlatformCommission,
    RiderLocation,
    RiderProfile,
    RiderStatistics,
)
from vendors.models import (
    Product,
    ProductCategory,
    VendorProfile,
    VendorStore,
)


User = get_user_model()


# ==========================================================
# Users
# ==========================================================

def create_customer(*, email=None, phone=None, password="Test1234!"):

    suffix = uuid.uuid4().hex[:10]

    email = email or f"customer-{suffix}@example.com"
    phone = phone or f"+2348{int(uuid.uuid4().int) % 100000000:08d}"

    user = User.objects.create_user(
        email=email,
        password=password,
        first_name="Test",
        last_name="Customer",
        phone_number=phone,
        role=User.Roles.CUSTOMER,
        is_email_verified=True,
        is_phone_verified=True,
    )

    CustomerProfile.objects.get_or_create(
        user=user,
        defaults={
            "referral_code": f"REF{user.id.hex[:8].upper()}",
        },
    )

    return user


def create_vendor_with_store(
    *,
    email=None,
    phone=None,
    company_name="Test Vendor",
    store_name="Test Store",
    store_state="Lagos",
):

    suffix = uuid.uuid4().hex[:10]

    email = email or f"vendor-{suffix}@example.com"
    phone = phone or f"+2349{int(uuid.uuid4().int) % 100000000:08d}"

    user = User.objects.create_user(
        email=email,
        password="Test1234!",
        first_name="Test",
        last_name="Vendor",
        phone_number=phone,
        role=User.Roles.VENDOR,
        is_email_verified=True,
        is_phone_verified=True,
    )

    vendor, created = VendorProfile.objects.get_or_create(
        user=user,
        defaults={
            "company_name": company_name,
            "verification_status": (
                VendorProfile.VerificationStatus.APPROVED
            ),
            "approved_at": timezone.now(),
            "approved_by": user,
        },
    )

    if not created:
        vendor.company_name = company_name
        vendor.verification_status = (
            VendorProfile.VerificationStatus.APPROVED
        )
        vendor.approved_at = timezone.now()
        vendor.approved_by = user
        vendor.save()

    store = VendorStore.objects.create(
        vendor=vendor,
        name=store_name,
        slug=f"{store_name.lower().replace(' ', '-')}-{suffix}",
        phone="+2348012340000",
        address_line_1="1 Test Street",
        city="Ikeja",
        state=store_state,
        state_code="LA",
        country="Nigeria",
        latitude=Decimal("6.5244000"),
        longitude=Decimal("3.3792000"),
        is_active=True,
        is_verified=True,
        accepting_orders=True,
        accepting_pickups=True,
    )

    return user, vendor, store


def create_rider(
    *,
    email=None,
    phone=None,
    latitude="6.6000000",
    longitude="3.3500000",
    vehicle_type="BIKE",
):

    suffix = uuid.uuid4().hex[:10]

    email = email or f"rider-{suffix}@example.com"
    phone = phone or f"+2347{int(uuid.uuid4().int) % 100000000:08d}"

    user = User.objects.create_user(
        email=email,
        password="Test1234!",
        first_name="Test",
        last_name="Rider",
        phone_number=phone,
        role=User.Roles.RIDER,
        is_email_verified=True,
        is_phone_verified=True,
    )

    profile, created = RiderProfile.objects.get_or_create(
        user=user,
        defaults={
            "vehicle_type": vehicle_type,
            "vehicle_plate_number": "TEST-001",
            "nin": "12345678901",
            "driver_license": "licenses/test.jpg",
            "verification_status": (
                RiderProfile.VerificationStatus.APPROVED
            ),
            "is_online": True,
            "is_available": True,
            "rating": Decimal("4.50"),
        },
    )

    if not created:
        profile.vehicle_type = vehicle_type
        profile.vehicle_plate_number = "TEST-001"
        profile.nin = "12345678901"
        profile.driver_license = "licenses/test.jpg"
        profile.verification_status = (
            RiderProfile.VerificationStatus.APPROVED
        )
        profile.is_online = True
        profile.is_available = True
        profile.rating = Decimal("4.50")
        profile.save()

    RiderLocation.objects.get_or_create(
        rider=user,
        defaults={
            "latitude": Decimal(latitude),
            "longitude": Decimal(longitude),
        },
    )

    # RiderStatistics has a `rider` FK, not a `user` FK.
    RiderStatistics.objects.get_or_create(rider=user)

    return user, profile


# ==========================================================
# Catalog
# ==========================================================

def create_category(*, name=None):

    suffix = uuid.uuid4().hex[:8]

    name = name or f"Category {suffix}"

    return ProductCategory.objects.create(
        name=name,
        slug=f"category-{suffix}",
        is_active=True,
    )


def create_product(
    *,
    vendor,
    store,
    category=None,
    name="Test Product",
    price=Decimal("5000.00"),
    stock_quantity=100,
    is_perishable=False,
):

    category = category or create_category()

    suffix = uuid.uuid4().hex[:8]

    return Product.objects.create(
        vendor=vendor,
        store=store,
        category=category,
        name=name,
        slug=f"{name.lower().replace(' ', '-')}-{suffix}",
        price=price,
        stock_quantity=stock_quantity,
        track_inventory=True,
        is_active=True,
        is_published=True,
        is_perishable=is_perishable,
    )


# ==========================================================
# Cart
# ==========================================================

def create_active_cart(*, customer):

    Cart.objects.filter(
        customer=customer,
        is_active=True,
    ).update(is_active=False)

    return Cart.objects.create(
        customer=customer,
        is_active=True,
    )


def add_item_to_cart(*, cart, product, quantity=1, variant=None):

    return CartItem.objects.create(
        cart=cart,
        product=product,
        variant=variant,
        quantity=quantity,
    )


# ==========================================================
# Configuration
# ==========================================================

def ensure_dispatch_configuration():

    config = (
        DispatchConfiguration.objects
        .filter(is_active=True)
        .first()
    )

    if config is not None:
        return config

    return DispatchConfiguration.objects.create(
        name="Test Config",
        dispatch_strategy="BALANCED",
        initial_search_radius_km=Decimal("5.00"),
        maximum_search_radius_km=Decimal("50.00"),
        search_radius_increment_km=Decimal("5.00"),
        rider_response_timeout_seconds=300,
        auto_redispatch=True,
        minimum_rider_rating=Decimal("0.00"),
        maximum_active_deliveries=5,
        is_active=True,
    )


def ensure_pricing_configuration():
    """
    Return an active PricingConfiguration.

    Creates one with sensible test defaults if none exists.
    """

    config = (
        PricingConfiguration.objects
        .filter(is_active=True)
        .first()
    )

    if config is not None:
        return config

    return PricingConfiguration.objects.create(
        name="Test Pricing",
        base_price=Decimal("1000.00"),
        price_per_km=Decimal("250.00"),
        service_fee=Decimal("300.00"),
        insurance_rate=Decimal("0.0100"),
        small_package_fee=Decimal("0.00"),
        medium_package_fee=Decimal("300.00"),
        large_package_fee=Decimal("700.00"),
        bike_multiplier=Decimal("1.00"),
        car_multiplier=Decimal("1.35"),
        van_multiplier=Decimal("1.80"),
        truck_multiplier=Decimal("2.50"),
        enable_surge=False,
        surge_multiplier=Decimal("1.50"),
        is_active=True,
    )


def ensure_platform_commission(*, percentage=Decimal("10.00")):

    config = PlatformCommission.objects.filter(
        is_active=True,
    ).first()

    if config is not None:
        return config

    return PlatformCommission.objects.create(
        name=f"Test Commission {percentage}%",
        percentage=percentage,
        is_active=True,
    )


# ==========================================================
# Wallet
# ==========================================================

def fund_wallet(*, user, amount, reference=None):

    from wallet.service.wallet_service import WalletService

    wallet = WalletService.get_or_create_wallet(user=user)

    reference = reference or f"TEST-TOPUP-{uuid.uuid4().hex[:10]}"

    return WalletService.credit(
        wallet=wallet,
        amount=amount,
        reference=reference,
        description="Test wallet top-up",
    )

    
def get_wallet_balance(*, user):

    from wallet.models import Wallet

    return (
        Wallet.objects
        .values_list("balance", flat=True)
        .get(user=user)
    )


# ==========================================================
# Address helper
# ==========================================================

def default_shipping_address(*, recipient_name="Test Customer"):

    return {
        "address_line_1": "1 Test Avenue",
        "address_line_2": "Apt 4B",
        "city": "Ikeja",
        "state": "Lagos",
        "country": "Nigeria",
        "postal_code": "100001",
        "landmark": "Near Test Park",
        "latitude": Decimal("6.6000000"),
        "longitude": Decimal("3.3500000"),
        "recipient_name": recipient_name,
        "phone_number": "+2348012345678",
    }