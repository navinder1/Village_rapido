from django.urls import path

from . import views

app_name = "adminpanel"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("drivers/", views.drivers, name="drivers"),
    path("drivers/pending/", views.pending_drivers, name="pending_drivers"),
    path("drivers/<int:pk>/", views.driver_details, name="driver_details"),
    path("drivers/<int:pk>/action/", views.driver_action, name="driver_action"),
    path("customers/", views.customers, name="customers"),
    path("customers/<int:pk>/toggle-block/", views.customer_toggle_block, name="customer_toggle_block"),
]
