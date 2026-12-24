from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required
from drivers.models import DriverDocument, DriverProfile, DriverVerification

User = get_user_model()
V = DriverProfile.Verification
A = DriverProfile.Availability


def _paginate(request, qs, per_page=10):
    page = Paginator(qs, per_page).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    qs_string = params.urlencode()
    return page, (qs_string + "&") if qs_string else ""


def _driver_qs():
    return DriverProfile.objects.select_related("user", "vehicle")


def _filter_drivers(request, qs):
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if q:
        qs = qs.filter(
            Q(full_name__icontains=q) | Q(user__phone__icontains=q) | Q(whatsapp_number__icontains=q)
            | Q(village__icontains=q) | Q(user__username__icontains=q)
        )
    if status in V.values:
        qs = qs.filter(verification_status=status)
    return qs, q, status


@admin_required
def dashboard(request):
    d = DriverProfile.objects
    stats = {
        "total_customers": User.objects.filter(
            Q(role=User.Role.CUSTOMER) | Q(customer_portal_enabled=True)
        ).count(),
        "total_drivers": d.count(),
        "approved": d.filter(verification_status=V.APPROVED).count(),
        "pending": d.filter(verification_status=V.PENDING).count(),
        "rejected": d.filter(verification_status=V.REJECTED).count(),
        "online": d.filter(availability_status=A.ONLINE).count(),
        "offline": d.filter(availability_status=A.OFFLINE).count(),
    }
    return render(request, "admin/dashboard.html", {
        "stats": stats, "recent_pending": _driver_qs().filter(verification_status=V.PENDING).order_by("updated_at")[:6],
    })


@admin_required
def drivers(request):
    qs, q, status = _filter_drivers(request, _driver_qs())
    page, qs_string = _paginate(request, qs)
    return render(request, "admin/drivers.html", {
        "page": page, "qs": qs_string, "q": q, "status": status, "statuses": V.choices,
    })


@admin_required
def pending_drivers(request):
    qs, q, _ = _filter_drivers(request, _driver_qs().filter(verification_status=V.PENDING))
    page, qs_string = _paginate(request, qs)
    return render(request, "admin/pending_drivers.html", {"page": page, "qs": qs_string, "q": q})


@admin_required
def driver_details(request, pk):
    driver = get_object_or_404(_driver_qs(), pk=pk)
    return render(request, "admin/driver_details.html", {
        "driver": driver, "vehicle": getattr(driver, "vehicle", None), "doc": driver.current_document,
        "history": driver.verifications.select_related("admin")[:20],
    })


def _log(driver, admin_user, status, remarks):
    DriverVerification.objects.create(driver=driver, admin=admin_user, status=status, remarks=remarks)


@admin_required
@require_POST
def driver_action(request, pk):
    driver = get_object_or_404(_driver_qs(), pk=pk)
    action = request.POST.get("action", "")
    remarks = request.POST.get("remarks", "").strip()
    doc = driver.current_document

    if action == "approve":
        driver.verification_status, driver.rejection_reason = V.APPROVED, ""
        driver.save(update_fields=["verification_status", "rejection_reason", "updated_at"])
        if doc:
            doc.verification_status = V.APPROVED
            doc.save(update_fields=["verification_status", "updated_at"])
        _log(driver, request.user, V.APPROVED, remarks or "Approved.")
        messages.success(request, f"{driver.full_name} has been approved and can now go online.")
    elif action == "reject":
        if not remarks:
            messages.error(request, "A rejection reason is required.")
            return redirect("adminpanel:driver_details", pk=pk)
        driver.verification_status, driver.rejection_reason = V.REJECTED, remarks
        driver.availability_status = A.OFFLINE
        driver.save(update_fields=["verification_status", "rejection_reason", "availability_status", "updated_at"])
        if doc:
            doc.verification_status = V.REJECTED
            doc.save(update_fields=["verification_status", "updated_at"])
        _log(driver, request.user, V.REJECTED, remarks)
        messages.warning(request, f"{driver.full_name} has been rejected.")
    elif action in ("activate", "deactivate"):
        driver.is_enabled = action == "activate"
        if not driver.is_enabled:
            driver.availability_status = A.OFFLINE
        driver.save(update_fields=["is_enabled", "availability_status", "updated_at"])
        messages.success(request, f"Driver {'activated' if driver.is_enabled else 'deactivated'}.")
    elif action in ("block", "unblock"):
        driver.user.is_active = action == "unblock"
        driver.user.save(update_fields=["is_active", "updated_at"])
        if action == "block":
            driver.availability_status = A.OFFLINE
            driver.save(update_fields=["availability_status", "updated_at"])
        messages.success(request, f"Driver account {'unblocked' if driver.user.is_active else 'blocked'}.")
    else:
        messages.error(request, "Unknown action.")
    return redirect("adminpanel:driver_details", pk=pk)


@admin_required
def customers(request):
    qs = User.objects.filter(
        Q(role=User.Role.CUSTOMER) | Q(customer_portal_enabled=True)
    ).select_related("customer_profile")
    q = request.GET.get("q", "").strip()
    state = request.GET.get("state", "")
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(username__icontains=q) | Q(email__icontains=q)
                       | Q(phone__icontains=q) | Q(customer_profile__village__icontains=q))
    if state in ("active", "blocked"):
        qs = qs.filter(is_active=(state == "active"))
    page, qs_string = _paginate(request, qs)
    return render(request, "admin/customers.html", {"page": page, "qs": qs_string, "q": q, "state": state})


@admin_required
@require_POST
def customer_toggle_block(request, pk):
    customer = get_object_or_404(
        User.objects.filter(Q(role=User.Role.CUSTOMER) | Q(customer_portal_enabled=True)),
        pk=pk,
    )
    customer.is_active = not customer.is_active
    customer.save(update_fields=["is_active", "updated_at"])
    messages.success(request, f"Customer {customer.username} {'unblocked' if customer.is_active else 'blocked'}.")
    return redirect(request.POST.get("next_url") if request.POST.get("next_url", "").startswith("/manage/") else "adminpanel:customers")
