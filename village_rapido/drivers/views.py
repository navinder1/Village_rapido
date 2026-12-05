import mimetypes
import os

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import driver_required

from .forms import DocumentForm, DriverPersonalForm, LocationForm, VehicleForm
from .models import DriverDocument, DriverProfile


def _driver(request):
    return get_object_or_404(DriverProfile.objects.select_related("user", "vehicle"), user=request.user)


def _material_change(form, before, text_fields, file_fields):
    """True when a field that needs admin re-verification really changed."""
    for name in text_fields:
        if str(getattr(before, name)) != str(form.cleaned_data.get(name)):
            return True
    return any(name in form.changed_data for name in file_fields)


@driver_required
def dashboard(request):
    driver = _driver(request)
    return render(request, "driver/dashboard.html", {
        "driver": driver, "vehicle": driver.vehicle, "doc": driver.current_document,
        "history": driver.verifications.select_related("admin")[:5],
    })


@driver_required
def profile(request):
    driver = _driver(request)
    return render(request, "driver/profile.html", {"driver": driver, "vehicle": driver.vehicle})


@driver_required
def edit_profile(request):
    driver = _driver(request)
    if request.method == "POST":
        form = DriverPersonalForm(request.POST, request.FILES, driver=driver)
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile has been updated.")
            return redirect("drivers:profile")
    else:
        form = DriverPersonalForm(driver=driver)
    return render(request, "driver/edit_profile.html", {"form": form, "driver": driver})


@driver_required
def vehicle_details(request):
    driver = _driver(request)
    vehicle = driver.vehicle
    if request.method == "POST":
        before = type(vehicle).objects.get(pk=vehicle.pk)
        form = VehicleForm(request.POST, request.FILES, instance=vehicle)
        if form.is_valid():
            changed = _material_change(
                form, before, ["vehicle_type", "vehicle_company", "vehicle_model", "registration_number"], ["vehicle_photo"])
            form.save()
            if changed:
                driver.require_reverification("Vehicle information updated by driver.")
                messages.warning(request, "Vehicle updated. Your account is now PENDING admin re-verification and you are offline until it is approved.")
            else:
                messages.info(request, "No changes detected.")
            return redirect("drivers:vehicle_details")
    else:
        form = VehicleForm(instance=vehicle)
    return render(request, "driver/vehicle_details.html", {"form": form, "driver": driver, "vehicle": vehicle})


@driver_required
def documents(request):
    driver = _driver(request)
    doc = driver.current_document
    if doc is None:
        raise Http404("No documents found.")
    if request.method == "POST":
        before = DriverDocument.objects.get(pk=doc.pk)
        form = DocumentForm(request.POST, request.FILES, instance=doc)
        if form.is_valid():
            changed = _material_change(
                form, before, ["driving_licence_number"],
                ["driving_licence_image", "rc_document", "insurance_document"])
            form.save()
            if changed:
                driver.require_reverification("Licence / documents updated by driver.")
                messages.warning(request, "Documents updated. Your account is now PENDING admin re-verification and you are offline until it is approved.")
            else:
                messages.info(request, "No changes detected.")
            return redirect("drivers:documents")
    else:
        form = DocumentForm(instance=doc)
    return render(request, "driver/documents.html", {"form": form, "driver": driver, "doc": doc})


@driver_required
@require_POST
def toggle_availability(request):
    driver = _driver(request)
    if driver.is_online:
        driver.availability_status = DriverProfile.Availability.OFFLINE
        messages.info(request, "You are now OFFLINE. Customers cannot see you.")
    elif not driver.is_approved:
        messages.error(request, f"Only approved drivers can go online. Your status is {driver.get_verification_status_display()}.")
        return redirect("drivers:dashboard")
    elif not driver.is_enabled:
        messages.error(request, "Your driver account has been deactivated by the admin.")
        return redirect("drivers:dashboard")
    elif driver.latitude is None or driver.longitude is None:
        messages.error(request, "Please set your location before going online.")
        return redirect("drivers:dashboard")
    else:
        driver.availability_status = DriverProfile.Availability.ONLINE
        messages.success(request, "You are now ONLINE and visible to customers within 5 km.")
    driver.save(update_fields=["availability_status", "updated_at"])
    return redirect("drivers:dashboard")


@driver_required
@require_POST
def update_location(request):
    driver = _driver(request)
    form = LocationForm(request.POST)
    if form.is_valid():
        driver.latitude, driver.longitude = form.cleaned_data["latitude"], form.cleaned_data["longitude"]
        driver.location_updated_at = timezone.now()
        driver.save(update_fields=["latitude", "longitude", "location_updated_at", "updated_at"])
        messages.success(request, "Your location has been updated.")
    else:
        messages.error(request, "Invalid location. Allow GPS access or enter valid coordinates in Edit Profile.")
    return redirect("drivers:dashboard")


@login_required
def document_file(request, pk, kind):
    """Permission-checked download of private documents: only the owner driver or admin/staff."""
    doc = get_object_or_404(DriverDocument.objects.select_related("driver"), pk=pk)
    is_admin = request.user.is_superuser or request.user.is_staff
    if not (is_admin or doc.driver.user_id == request.user.id):
        raise PermissionDenied
    field = {"licence": doc.driving_licence_image, "rc": doc.rc_document, "insurance": doc.insurance_document}.get(kind)
    if not field:
        raise Http404("Document not found.")
    try:
        handle = field.open("rb")
    except FileNotFoundError:
        raise Http404("File missing on server.")
    response = FileResponse(handle, content_type=mimetypes.guess_type(field.name)[0] or "application/octet-stream")
    response["Content-Disposition"] = f'inline; filename="{os.path.basename(field.name)}"'
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response
