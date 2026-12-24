from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("customer/register/", views.customer_register, name="customer_register"),
    path("customer/login/", views.customer_login, name="customer_login"),
    path("customer/verify-otp/", views.customer_verify_otp, name="customer_verify_otp"),
    path("driver/register/", views.driver_register, name="driver_register"),
    path("driver/login/", views.driver_login, name="driver_login"),
    path("driver/verify-otp/", views.driver_verify_otp, name="driver_verify_otp"),
    path("admin/login/", views.admin_login, name="admin_login"),
    path("admin/verify-otp/", views.admin_verify_otp, name="admin_verify_otp"),
    path("logout/", views.logout_view, name="logout"),
]
