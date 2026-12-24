from django.conf import settings
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import customer_required
from drivers.distance import find_nearby_drivers, haversine_km
from drivers.models import DriverProfile

from .forms import CustomerProfileForm, LocationSearchForm
from .models import CustomerProfile


def _profile(request):
    profile, _ = CustomerProfile.objects.get_or_create(
        user=request.user,
        defaults={"full_name": request.user.get_full_name(), "village": "", "address": ""},
    )
    return profile


def _search_context(request, profile):
    """Run the 5 km search when coordinates are supplied in the query string."""
    ctx = {"searched": False, "drivers": [], "radius": settings.NEARBY_RADIUS_KM,
           "location_form": LocationSearchForm(), "profile": profile}
    if "latitude" in request.GET or "longitude" in request.GET:
        form = LocationSearchForm(request.GET)
        ctx["location_form"] = form
        if form.is_valid():
            lat, lon = form.cleaned_data["latitude"], form.cleaned_data["longitude"]
            ctx.update(searched=True, lat=lat, lon=lon, place=form.cleaned_data["village"],
                       drivers=find_nearby_drivers(lat, lon))
            profile.latitude, profile.longitude = lat, lon
            profile.save(update_fields=["latitude", "longitude", "updated_at"])
    ctx["auto_ok"] = not ctx["searched"] and not request.GET
    return ctx


@customer_required
def dashboard(request):
    return render(request, "customer/dashboard.html", _search_context(request, _profile(request)))


@customer_required
def nearby_drivers(request):
    return render(request, "customer/nearby_drivers.html", _search_context(request, _profile(request)))


@customer_required
def driver_details(request, pk):
    # Only approved + online + enabled drivers can ever be opened by a customer.
    driver = get_object_or_404(DriverProfile.objects.visible_to_customers().select_related("user", "vehicle"), pk=pk)
    ctx = {"driver": driver}
    try:
        lat, lon = float(request.GET["latitude"]), float(request.GET["longitude"])
        ctx.update(lat=lat, lon=lon, distance=round(haversine_km(lat, lon, driver.latitude, driver.longitude), 2))
    except (KeyError, ValueError):
        pass
    return render(request, "customer/driver_details.html", ctx)


@customer_required
def profile(request):
    prof = _profile(request)
    profile_complete = bool(
        request.user.phone
        and prof.full_name.strip()
        and prof.village.strip()
        and prof.address.strip()
    )
    if request.method == "POST":
        form = CustomerProfileForm(request.POST, request.FILES, profile=prof)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile saved.")
            if not profile_complete:
                return redirect("home")
            return redirect("customers:profile")
    else:
        form = CustomerProfileForm(profile=prof)
    return render(request, "customer/profile.html", {
        "form": form,
        "profile": prof,
        "profile_complete": profile_complete,
    })
