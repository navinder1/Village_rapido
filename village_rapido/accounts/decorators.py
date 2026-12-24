"""Role-based access decorators."""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from .models import User


def dashboard_url_for(user, active_role=None):
    """URL name of the dashboard that belongs to the user's role."""
    if user.is_superuser or user.is_staff or user.role == User.Role.ADMIN:
        return "adminpanel:dashboard"
    role = active_role if user.has_role(active_role) else user.role
    if role == User.Role.DRIVER:
        return "drivers:dashboard"
    return "customers:dashboard"


def _role_required(check, login_url_name):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path(), reverse(login_url_name))
            if not check(request.user):
                raise PermissionDenied  # renders templates/403.html
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


customer_required = _role_required(
    lambda u: u.has_role(User.Role.CUSTOMER) and not u.is_staff, "accounts:customer_login"
)
driver_required = _role_required(
    lambda u: u.has_role(User.Role.DRIVER) and not u.is_staff, "accounts:driver_login"
)
# Only Django superusers or authorised staff may use the admin panel.
admin_required = _role_required(lambda u: u.is_superuser or u.is_staff, "accounts:admin_login")
