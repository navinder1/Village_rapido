from django.contrib import admin

from .models import DriverDocument, DriverProfile, DriverVerification, Vehicle

admin.site.register([DriverProfile, Vehicle, DriverDocument, DriverVerification])
