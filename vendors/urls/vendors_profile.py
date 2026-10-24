from django.urls import include, path
from rest_framework.routers import DefaultRouter

from vendors.views.vendons_profile import VendorProfileViewSet


app_name = "vendors"

router = DefaultRouter()
router.register(
    r"profiles",
    VendorProfileViewSet,
    basename="vendor-profile",
)

urlpatterns = [
    path("", include(router.urls)),
]
