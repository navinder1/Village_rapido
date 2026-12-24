from django.urls import reverse

from .decorators import dashboard_url_for


def dashboard_link(request):
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return {
            "dashboard_url": reverse(
                dashboard_url_for(user, request.session.get("active_portal_role"))
            )
        }
    return {}
