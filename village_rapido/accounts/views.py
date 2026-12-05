from django.contrib import messages
from django.contrib.auth import login, logout
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from customers.forms import CustomerRegisterForm
from drivers.forms import DriverRegisterForm

from .decorators import dashboard_url_for
from .forms import AdminLoginForm, CustomerLoginForm, DriverLoginForm


def home(request):
    return render(request, "home.html")


def _login(request, form_class, template):
    if request.user.is_authenticated:
        return redirect(dashboard_url_for(request.user))
    form = form_class(request, data=request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        login(request, user)
        messages.success(request, f"Welcome back, {user.first_name or user.username}!")
        nxt = request.POST.get("next") or request.GET.get("next")
        if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}, request.is_secure()):
            return redirect(nxt)
        return redirect(dashboard_url_for(user))
    return render(request, template, {"form": form, "next": request.GET.get("next", "")})


def customer_login(request):
    return _login(request, CustomerLoginForm, "accounts/customer_login.html")


def driver_login(request):
    return _login(request, DriverLoginForm, "accounts/driver_login.html")


def admin_login(request):
    return _login(request, AdminLoginForm, "accounts/admin_login.html")


def customer_register(request):
    if request.user.is_authenticated:
        return redirect(dashboard_url_for(request.user))
    form = CustomerRegisterForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Registration successful! Please log in.")
        return redirect("accounts:customer_login")
    return render(request, "accounts/customer_register.html", {"form": form})


def driver_register(request):
    if request.user.is_authenticated:
        return redirect(dashboard_url_for(request.user))
    if request.method == "POST":
        form = DriverRegisterForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                "Registration submitted! Your documents are now pending admin verification. "
                "Log in to track your status.",
            )
            return redirect("accounts:driver_login")
    else:
        form = DriverRegisterForm()
    return render(request, "accounts/driver_register.html", {"form": form})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("home")
