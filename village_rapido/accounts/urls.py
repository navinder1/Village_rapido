from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("customer/register/", views.customer_register, name="customer_register"),
    path("customer/login/", views.customer_login, name="customer_login"),
    path("driver/register/", views.driver_register, name="driver_register"),
    path("driver/login/", views.driver_login, name="driver_login"),
    path("admin/login/", views.admin_login, name="admin_login"),
    path("logout/", views.logout_view, name="logout"),
]
