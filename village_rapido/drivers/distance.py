"""Distance helpers: Haversine formula + nearby driver search (no maps, no paid APIs)."""
import math

from django.conf import settings

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance in kilometres between two (lat, lon) points given in degrees."""
    lat1, lon1, lat2, lon2 = (float(v) for v in (lat1, lon1, lat2, lon2))
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def bounding_box(lat, lon, radius_km):
    """Cheap lat/lon rectangle used to pre-filter rows in SQL before the exact Haversine check."""
    dlat = math.degrees(radius_km / EARTH_RADIUS_KM)
    cos_lat = max(math.cos(math.radians(lat)), 1e-6)
    dlon = math.degrees(radius_km / (EARTH_RADIUS_KM * cos_lat))
    return lat - dlat, lat + dlat, lon - dlon, lon + dlon


def find_nearby_drivers(lat, lon, radius_km=None):
    """Approved + ONLINE + enabled drivers within `radius_km` (default 5), nearest first.
    Each returned driver gets a `distance_km` attribute."""
    from .models import DriverProfile

    lat, lon = float(lat), float(lon)
    radius = radius_km if radius_km is not None else settings.NEARBY_RADIUS_KM
    min_lat, max_lat, min_lon, max_lon = bounding_box(lat, lon, radius)
    candidates = (
        DriverProfile.objects.visible_to_customers()
        .filter(latitude__range=(min_lat, max_lat), longitude__range=(min_lon, max_lon))
        .select_related("user", "vehicle")
    )
    results = []
    for driver in candidates:
        dist = haversine_km(lat, lon, driver.latitude, driver.longitude)
        if dist <= radius:
            driver.distance_km = round(dist, 2)
            results.append(driver)
    results.sort(key=lambda d: d.distance_km)
    return results
