import os
import uuid

from django.conf import settings
from django.db import models

from accounts.validators import (
    latitude_validators,
    licence_validator,
    longitude_validators,
    phone_validator,
    vehicle_number_validator,
)

from .storage import get_private_storage


# Upload paths (module-level so migrations can serialise them). Random names stop URL guessing.
def _rand(folder, filename):
    return f"{folder}/{uuid.uuid4().hex}{os.path.splitext(filename)[1].lower()}"


def driver_photo_path(instance, filename):
    return _rand("profiles/drivers", filename)


def vehicle_photo_path(instance, filename):
    return _rand("vehicles", filename)


def licence_path(instance, filename):
    return _rand("documents/licence", filename)


def rc_path(instance, filename):
    return _rand("documents/rc", filename)


def insurance_path(instance, filename):
    return _rand("documents/insurance", filename)


class DriverQuerySet(models.QuerySet):
    def visible_to_customers(self):
        """The ONLY queryset customers may see: approved, online, enabled, unblocked, located."""
        return self.filter(
            verification_status=DriverProfile.Verification.APPROVED,
            availability_status=DriverProfile.Availability.ONLINE,
            is_enabled=True,
            user__is_active=True,
            latitude__isnull=False,
            longitude__isnull=False,
            vehicle__isnull=False,
        )


class DriverProfile(models.Model):
    class Availability(models.TextChoices):
        ONLINE = "ONLINE", "Online"
        OFFLINE = "OFFLINE", "Offline"

    class Verification(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="driver_profile")
    full_name = models.CharField(max_length=150)
    whatsapp_number = models.CharField(max_length=10, validators=[phone_validator])
    village = models.CharField(max_length=100, db_index=True)
    address = models.TextField(max_length=300)
    profile_image = models.ImageField(upload_to=driver_photo_path, blank=True)
    latitude = models.FloatField(null=True, blank=True, validators=latitude_validators)
    longitude = models.FloatField(null=True, blank=True, validators=longitude_validators)
    location_updated_at = models.DateTimeField(null=True, blank=True)
    availability_status = models.CharField(max_length=10, choices=Availability.choices, default=Availability.OFFLINE, db_index=True)
    verification_status = models.CharField(max_length=10, choices=Verification.choices, default=Verification.PENDING, db_index=True)
    rejection_reason = models.TextField(blank=True)
    is_enabled = models.BooleanField("active", default=True, help_text="Admin can deactivate a driver without blocking the login.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = DriverQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["latitude", "longitude"])]

    def __str__(self):
        return self.full_name

    @property
    def is_approved(self):
        return self.verification_status == self.Verification.APPROVED

    @property
    def is_online(self):
        return self.availability_status == self.Availability.ONLINE

    @property
    def whatsapp_link(self):
        digits = "".join(ch for ch in self.whatsapp_number if ch.isdigit())[-10:]
        return f"https://wa.me/{settings.DEFAULT_COUNTRY_CODE}{digits}"

    @property
    def current_document(self):
        return self.documents.order_by("-id").first()

    def require_reverification(self, note=""):
        """Material change (vehicle / licence / documents): back to PENDING and OFFLINE until admin re-approves."""
        self.verification_status = self.Verification.PENDING
        self.availability_status = self.Availability.OFFLINE
        self.rejection_reason = ""
        self.save(update_fields=["verification_status", "availability_status", "rejection_reason", "updated_at"])
        doc = self.current_document
        if doc and doc.verification_status != self.Verification.PENDING:
            doc.verification_status = self.Verification.PENDING
            doc.save(update_fields=["verification_status", "updated_at"])
        DriverVerification.objects.create(
            driver=self, admin=None, status=self.Verification.PENDING,
            remarks=note or "Re-verification requested after profile update.",
        )


class Vehicle(models.Model):
    class VehicleType(models.TextChoices):
        BIKE = "BIKE", "Bike"
        AUTO = "AUTO", "Auto"
        CAR = "CAR", "Car"

    driver = models.OneToOneField(DriverProfile, on_delete=models.CASCADE, related_name="vehicle")
    vehicle_type = models.CharField(max_length=10, choices=VehicleType.choices, default=VehicleType.BIKE)
    vehicle_company = models.CharField(max_length=60)
    vehicle_model = models.CharField(max_length=60)
    registration_number = models.CharField(max_length=20, unique=True, validators=[vehicle_number_validator])
    vehicle_photo = models.ImageField(upload_to=vehicle_photo_path)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.vehicle_company} {self.vehicle_model} ({self.registration_number})"


class DriverDocument(models.Model):
    driver = models.ForeignKey(DriverProfile, on_delete=models.CASCADE, related_name="documents")
    driving_licence_number = models.CharField(max_length=20, validators=[licence_validator])
    driving_licence_image = models.FileField(upload_to=licence_path, storage=get_private_storage)
    rc_document = models.FileField(upload_to=rc_path, storage=get_private_storage)
    insurance_document = models.FileField(upload_to=insurance_path, storage=get_private_storage, blank=True)
    verification_status = models.CharField(max_length=10, choices=DriverProfile.Verification.choices,
                                           default=DriverProfile.Verification.PENDING)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"Documents of {self.driver.full_name}"


class DriverVerification(models.Model):
    """Audit trail of every admin decision (and every re-verification request)."""

    driver = models.ForeignKey(DriverProfile, on_delete=models.CASCADE, related_name="verifications")
    admin = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="verifications_done")
    status = models.CharField(max_length=10, choices=DriverProfile.Verification.choices)
    remarks = models.TextField(blank=True)
    verified_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-verified_at", "-id"]

    def __str__(self):
        return f"{self.driver.full_name}: {self.status}"
