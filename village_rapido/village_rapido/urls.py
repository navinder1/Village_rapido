from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from accounts.views import home

urlpatterns = [
    path("django-admin/", admin.site.urls),  # built-in Django admin (superuser tooling)
    path("", home, name="home"),
    path("accounts/", include("accounts.urls")),
    path("customer/", include("customers.urls")),
    path("driver/", include("drivers.urls")),
    path("manage/", include("adminpanel.urls")),
]

if settings.DEBUG:
    # Public media only (profile + vehicle photos). Documents live in PRIVATE_MEDIA_ROOT and are never exposed here.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
