from django.urls import path

from .views import (
    AdministrationDashboardView,
    AdminUserListView,
    AdminUserDetailView,
)


app_name = "administration"


urlpatterns = [
    # Dashboard
    path(
        "dashboard/",
        AdministrationDashboardView.as_view(),
        name="dashboard",
    ),

    # User management
    path(
        "users/",
        AdminUserListView.as_view(),
        name="users",
    ),
    path(
        "users/<uuid:user_id>/",
        AdminUserDetailView.as_view(),
        name="user-detail",
    ),
]