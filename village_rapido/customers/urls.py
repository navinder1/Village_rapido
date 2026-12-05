from django.urls import path

from . import views

app_name = "customers"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("nearby/", views.nearby_drivers, name="nearby_drivers"),
    path("drivers/<int:pk>/", views.driver_details, name="driver_details"),
    path("profile/", views.profile, name="profile"),
]
