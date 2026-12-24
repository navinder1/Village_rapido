import logging
import math
import secrets
import smtplib
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.core.mail import send_mail
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from drivers.forms import DriverRegisterForm

from .decorators import dashboard_url_for
from .forms import EmailOTPRequestForm, EmailOTPVerifyForm

User = get_user_model()
logger = logging.getLogger(__name__)

OTP_SESSION_KEY = "email_otp_state"
OTP_LAST_SENT_KEY = "email_otp_last_sent_at"
OTP_TTL_SECONDS = 5 * 60
OTP_COOLDOWN_SECONDS = 60
OTP_MAX_ATTEMPTS = 5

PORTALS = {
    User.Role.CUSTOMER: {
        "label": "customer",
        "login": "accounts:customer_login",
        "register": "accounts:customer_register",
        "verify": "accounts:customer_verify_otp",
    },
    User.Role.DRIVER: {
        "label": "driver",
        "login": "accounts:driver_login",
        "register": "accounts:driver_register",
        "verify": "accounts:driver_verify_otp",
    },
    User.Role.ADMIN: {
        "label": "admin",
        "login": "accounts:admin_login",
        "verify": "accounts:admin_verify_otp",
    },
}


def home(request):
    context = {}
    user = request.user
    if user.is_authenticated and not (user.is_staff or user.is_superuser):
        active_role = request.session.get("active_portal_role")
        if not user.has_role(active_role):
            active_role = user.role
        if active_role == User.Role.CUSTOMER:
            profile = getattr(user, "customer_profile", None)
            complete = bool(
                profile
                and user.phone
                and profile.full_name.strip()
                and profile.village.strip()
                and profile.address.strip()
            )
            context.update(
                profile_action_url=reverse("customers:profile"),
                profile_action_label="Update Profile" if complete else "Add Profile",
                profile_complete=complete,
            )
        elif active_role == User.Role.DRIVER:
            driver = getattr(user, "driver_profile", None)
            driver_profile_complete = _driver_profile_complete(driver)
            complete = driver_profile_complete and bool(user.phone)
            context.update(
                profile_action_url=(
                    reverse("drivers:edit_profile")
                    if driver_profile_complete
                    else reverse("accounts:driver_register")
                ),
                profile_action_label="Update Profile" if complete else "Add Profile",
                profile_complete=complete,
            )
    return render(request, "home.html", context)


def _driver_profile_complete(driver):
    if not driver:
        return False
    vehicle = getattr(driver, "vehicle", None)
    document = driver.current_document
    return bool(
        driver.full_name.strip()
        and driver.village.strip()
        and driver.address.strip()
        and driver.profile_image
        and driver.latitude is not None
        and driver.longitude is not None
        and vehicle
        and vehicle.registration_number
        and vehicle.vehicle_photo
        and document
        and document.driving_licence_number
        and document.driving_licence_image
        and document.rc_document
    )


def _otp_destination(user, role):
    if role == User.Role.CUSTOMER:
        return "customers:dashboard"
    if role == User.Role.DRIVER:
        driver = getattr(user, "driver_profile", None)
        return "drivers:dashboard" if driver else "accounts:driver_register"
    return dashboard_url_for(user)


def _otp_digest(role, email, otp):
    value = f"{role}:{email}:{otp}"
    return salted_hmac("accounts.email_otp", value, secret=settings.SECRET_KEY).hexdigest()


def _cooldown_remaining(request, email):
    cooldowns = request.session.get(OTP_LAST_SENT_KEY, {})
    last_sent_at = cooldowns.get(email)
    if last_sent_at is None:
        return 0
    try:
        elapsed = time.time() - float(last_sent_at)
    except (TypeError, ValueError):
        request.session.pop(OTP_LAST_SENT_KEY, None)
        return 0
    return max(0, math.ceil(OTP_COOLDOWN_SECONDS - elapsed))


def _portal_context(role, purpose):
    portal = PORTALS[role]
    return {
        "role": role,
        "role_label": portal["label"],
        "purpose": purpose,
        "verify_url": reverse(portal["verify"]),
        "login_url": reverse(portal["login"]),
        "register_url": reverse(portal["register"]) if "register" in portal else "",
    }


def _render_otp_request(request, role, purpose, form, cooldown=0):
    context = _portal_context(role, purpose)
    context.update(form=form, cooldown=cooldown)
    return render(request, "accounts/send_otp.html", context)


def _render_otp_verification(request, role, state, form=None, expired=False, cooldown=0):
    context = _portal_context(role, state["purpose"])
    context.update(
        email=state["email"],
        form=form or EmailOTPVerifyForm(),
        expired=expired,
        cooldown=cooldown,
        attempts_remaining=max(0, OTP_MAX_ATTEMPTS - state["attempts"]),
    )
    return render(request, "accounts/verify_otp.html", context)


def _safe_next(request):
    candidate = request.POST.get("next") or request.GET.get("next", "")
    if candidate and url_has_allowed_host_and_scheme(
        candidate, {request.get_host()}, request.is_secure()
    ):
        return candidate
    return ""


def _issue_otp(request, role, purpose, email, next_url=""):
    if (
        settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend"
        and not settings.EMAIL_HOST
    ):
        messages.error(request, "Email delivery is not configured. Set the SMTP environment variables and try again.")
        return False, 0

    cooldown = _cooldown_remaining(request, email)
    if cooldown:
        messages.error(request, f"Please wait {cooldown} seconds before requesting another code.")
        return False, cooldown

    now = time.time()
    otp = f"{secrets.randbelow(1_000_000):06d}"
    cooldowns = request.session.get(OTP_LAST_SENT_KEY, {})
    cooldowns[email] = now
    if len(cooldowns) > 10:
        oldest_email = min(cooldowns, key=cooldowns.get)
        del cooldowns[oldest_email]
    request.session[OTP_LAST_SENT_KEY] = cooldowns
    request.session[OTP_SESSION_KEY] = {
        "role": role,
        "purpose": purpose,
        "email": email,
        "otp_digest": _otp_digest(role, email, otp),
        "expires_at": now + OTP_TTL_SECONDS,
        "attempts": 0,
        "next": next_url,
    }

    if role == User.Role.ADMIN:
        user = User.objects.filter(email__iexact=email).first()
        authorized = user and user.is_active and (user.is_staff or user.is_superuser)
        if not authorized:
            messages.info(
                request,
                "If this address belongs to an active administrator, a code has been sent. It expires in 5 minutes.",
            )
            return True, 0

    try:
        sent = send_mail(
            subject="Your Village Rapido verification code",
            message=(
                f"Your verification code is {otp}.\n\n"
                "This code expires in 5 minutes. If you did not request it, you can ignore this email."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )
    except (OSError, smtplib.SMTPException, ValueError):
        logger.exception("Failed to send an email verification code.")
        request.session.pop(OTP_SESSION_KEY, None)
        messages.error(request, "We couldn't send the verification email. Check the email service settings and try again.")
        return False, 0

    if sent != 1:
        request.session.pop(OTP_SESSION_KEY, None)
        messages.error(request, "The verification email was not sent. Please try again later.")
        return False, 0

    if role == User.Role.ADMIN:
        messages.info(
            request,
            "If this address belongs to an active administrator, a code has been sent. It expires in 5 minutes.",
        )
    else:
        messages.success(request, "A verification code has been sent. It expires in 5 minutes.")
    return True, 0


def _request_otp(request, role, purpose):
    if request.user.is_authenticated:
        return redirect(
            dashboard_url_for(
                request.user, request.session.get("active_portal_role")
            )
        )

    form = EmailOTPRequestForm(
        request.POST if request.method == "POST" else None,
        initial={"email": request.GET.get("email", ""), "role": role},
        allow_role_selection=purpose == "register",
    )
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        selected_role = form.cleaned_data.get("role") or role
        success, cooldown = _issue_otp(
            request, selected_role, purpose, email, _safe_next(request)
        )
        if success:
            return redirect(PORTALS[selected_role]["verify"])
        return _render_otp_request(request, role, purpose, form, cooldown)
    email = form["email"].value() or ""
    return _render_otp_request(request, role, purpose, form, _cooldown_remaining(request, email))


def customer_login(request):
    return _request_otp(request, User.Role.CUSTOMER, "login")


def driver_login(request):
    return _request_otp(request, User.Role.DRIVER, "login")


def admin_login(request):
    return _request_otp(request, User.Role.ADMIN, "login")


def customer_register(request):
    if request.user.is_authenticated:
        return redirect(
            dashboard_url_for(
                request.user, request.session.get("active_portal_role")
            )
        )
    return _request_otp(request, User.Role.CUSTOMER, "register")


def _register_driver(request, email, existing_user=None):
    if request.method == "POST":
        form = DriverRegisterForm(
            request.POST,
            request.FILES,
            verified_email=email,
            existing_user=existing_user,
        )
        if form.is_valid():
            user = form.save()
            login(request, user, backend=settings.AUTHENTICATION_BACKENDS[0])
            messages.success(
                request,
                "Registration submitted! Your documents are pending admin verification. "
                "You are now logged in to track your status.",
            )
            return redirect("home")
    else:
        form = DriverRegisterForm(verified_email=email, existing_user=existing_user)
    return render(
        request,
        "accounts/driver_register.html",
        {"form": form, "profile_recovery": existing_user is not None},
    )


def driver_register(request):
    if request.user.is_authenticated:
        if (
            not request.user.has_role(User.Role.DRIVER)
            or request.user.is_staff
            or request.user.is_superuser
        ):
            return redirect(
                dashboard_url_for(
                    request.user, request.session.get("active_portal_role")
                )
            )
        driver = getattr(request.user, "driver_profile", None)
        if _driver_profile_complete(driver):
            return redirect("home" if request.user.phone else "drivers:edit_profile")
        return _register_driver(request, request.user.email, existing_user=request.user)
    return _request_otp(request, User.Role.DRIVER, "register")


def _complete_otp_login(request, state):
    role = state["role"]
    email = state["email"]
    next_url = state.get("next", "")
    request.session.pop(OTP_SESSION_KEY, None)
    user = User.objects.filter(email__iexact=email).first()

    if user:
        if not user.is_active:
            messages.error(request, "This account has been blocked. Please contact the administrator.")
            return redirect(PORTALS[role]["login"])
        if role == User.Role.ADMIN:
            allowed = user.is_staff or user.is_superuser
        else:
            allowed = user.has_role(role) and not user.is_staff
            if (
                not allowed
                and role in (User.Role.CUSTOMER, User.Role.DRIVER)
                and not (user.is_staff or user.is_superuser)
                and user.role != User.Role.ADMIN
            ):
                field = (
                    "customer_portal_enabled"
                    if role == User.Role.CUSTOMER
                    else "driver_portal_enabled"
                )
                setattr(user, field, True)
                user.save(update_fields=[field, "updated_at"])
                allowed = True
        if not allowed:
            messages.error(request, f"This email is not registered for the {PORTALS[role]['label']} portal.")
            return redirect(PORTALS[role]["login"])

        login(request, user, backend=settings.AUTHENTICATION_BACKENDS[0])
        request.session["active_portal_role"] = role
        messages.success(request, f"Welcome back, {user.first_name or user.username}!")
        if role != User.Role.ADMIN:
            return redirect(_otp_destination(user, role))
        if next_url and url_has_allowed_host_and_scheme(
            next_url, {request.get_host()}, request.is_secure()
        ):
            return redirect(next_url)
        return redirect(dashboard_url_for(user))

    if role == User.Role.ADMIN:
        messages.error(request, "The verification code was invalid or expired.")
        return redirect(PORTALS[role]["login"])

    username = f"otp_{secrets.token_hex(8)}"
    while User.objects.filter(username=username).exists():
        username = f"otp_{secrets.token_hex(8)}"
    user = User.objects.create_user(
        username=username,
        email=email,
        password=None,
        phone=None,
        role=role,
        first_name="",
    )
    login(request, user, backend=settings.AUTHENTICATION_BACKENDS[0])
    request.session["active_portal_role"] = role
    messages.success(request, "Email verified. Add your profile to finish setting up your account.")
    return redirect(_otp_destination(user, role))


def _verify_otp(request, role):
    state = request.session.get(OTP_SESSION_KEY)
    if not state or state.get("role") != role:
        messages.error(request, "Request a verification code before continuing.")
        return redirect(PORTALS[role]["login"])

    if request.method == "POST" and request.POST.get("action") == "resend":
        success, cooldown = _issue_otp(
            request, role, state["purpose"], state["email"], state.get("next", "")
        )
        if success:
            return redirect(PORTALS[role]["verify"])
        current_state = request.session.get(OTP_SESSION_KEY)
        if current_state:
            return _render_otp_verification(request, role, current_state, cooldown=cooldown)
        return redirect(PORTALS[role]["login"])

    form = EmailOTPVerifyForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        if time.time() >= state["expires_at"]:
            messages.error(request, "That code has expired. Request a new one to continue.")
            return _render_otp_verification(request, role, state, form, expired=True)

        if state["attempts"] >= OTP_MAX_ATTEMPTS:
            request.session.pop(OTP_SESSION_KEY, None)
            messages.error(request, "Too many incorrect attempts. Request a new verification code.")
            return redirect(PORTALS[role]["login"])

        expected_digest = _otp_digest(role, state["email"], form.cleaned_data["otp"])
        if not constant_time_compare(expected_digest, state["otp_digest"]):
            state["attempts"] += 1
            request.session[OTP_SESSION_KEY] = state
            if state["attempts"] >= OTP_MAX_ATTEMPTS:
                request.session.pop(OTP_SESSION_KEY, None)
                messages.error(request, "Too many incorrect attempts. Request a new verification code.")
                return redirect(PORTALS[role]["login"])
            messages.error(
                request,
                f"Incorrect verification code. {OTP_MAX_ATTEMPTS - state['attempts']} attempts remain.",
            )
            return _render_otp_verification(request, role, state, form)

        return _complete_otp_login(request, state)

    return _render_otp_verification(request, role, state, form, expired=time.time() >= state["expires_at"],
                                    cooldown=_cooldown_remaining(request, state["email"]))


def customer_verify_otp(request):
    return _verify_otp(request, User.Role.CUSTOMER)


def driver_verify_otp(request):
    return _verify_otp(request, User.Role.DRIVER)


def admin_verify_otp(request):
    return _verify_otp(request, User.Role.ADMIN)


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("home")
