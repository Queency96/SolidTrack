
from django.urls import path

from vendors.views.dashboard import (
    VendorDashboardOverviewView,
)
from vendors.views.dashboard_inventory import (
    VendorDashboardInventoryView,
)


urlpatterns = [
    path(
        "overview/",
        VendorDashboardOverviewView.as_view(),
        name="vendor-dashboard-overview",
    ),
    path(
        "inventory/",
        VendorDashboardInventoryView.as_view(),
        name="vendor-dashboard-inventory",
    ),
]
