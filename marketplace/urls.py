"""App URLs: which web address runs which view."""
from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import EmailLoginForm

urlpatterns = [
    path("", views.home, name="home"),
    path("vehicles/", views.browse, name="browse"),
    path("vehicles/<int:pk>/", views.vehicle_detail, name="vehicle"),

    path("register/", views.register, name="register"),
    path("login/", auth_views.LoginView.as_view(authentication_form=EmailLoginForm), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),

    path("trips/", views.trips, name="trips"),
    path("trips/<int:pk>/cancel/", views.trip_cancel, name="trip_cancel"),
    path("trips/<int:pk>/return/", views.trip_return, name="trip_return"),
    path("trips/<int:pk>/rate/", views.trip_rate, name="trip_rate"),

    path("owner/", views.owner_dashboard, name="owner"),
    path("owner/list/", views.vehicle_new, name="vehicle_new"),
    path("owner/vehicles/<int:pk>/remove/", views.vehicle_remove, name="vehicle_remove"),
    path("owner/bookings/<int:pk>/handover/", views.owner_handover, name="owner_handover"),
    path("owner/bookings/<int:pk>/satisfied/", views.owner_satisfied, name="owner_satisfied"),
    path("owner/bookings/<int:pk>/damage/", views.owner_damage, name="owner_damage"),

    path("manage/", views.manage, name="manage"),
]
