from django.urls import path

from .views import (
    DashboardView, LoadPalletView, LoginView, LogoutView, MeView, PalletDetailView,
    ShuttleView, UnloadPalletView, UserAdminView, WarehouseView,
)

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/me/", MeView.as_view(), name="me"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("warehouse/", WarehouseView.as_view(), name="warehouse"),
    path("pallets/load/", LoadPalletView.as_view(), name="load-pallet"),
    path("pallets/<str:code>/", PalletDetailView.as_view(), name="pallet-detail"),
    path("pallets/<str:code>/unload/", UnloadPalletView.as_view(), name="unload-pallet"),
    path("shuttle/", ShuttleView.as_view(), name="shuttle"),
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("admin/users/", UserAdminView.as_view(), name="users"),
    path("admin/users/<int:user_id>/", UserAdminView.as_view(), name="user-detail"),
]
