from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.forms import BootstrapFormMixin, UserFieldsMixin
from accounts.validators import (
    latitude_validators, licence_validator, longitude_validators, normalize_vehicle_number,
    phone_validator, validate_document_file, validate_image_file, vehicle_number_validator,
)

from .models import DriverDocument, DriverProfile, DriverVerification, Vehicle

User = get_user_model()

IMG = {"accept": "image/png,image/jpeg,image/webp"}
DOC = {"accept": "application/pdf,image/png,image/jpeg"}


def _vehicle_number(value, exclude_pk=None):
    value = normalize_vehicle_number(value)
    vehicle_number_validator(value)
    qs = Vehicle.objects.filter(registration_number=value)
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    if qs.exists():
        raise ValidationError("A vehicle with this registration number is already registered.")
    return value


class DriverRegisterForm(UserFieldsMixin):
    whatsapp_number = forms.CharField(max_length=10, validators=[phone_validator], help_text="10-digit WhatsApp number")
    profile_image = forms.ImageField(widget=forms.FileInput(attrs=IMG), validators=[validate_image_file],
                                     help_text="JPG/PNG/WEBP, max 2 MB")
    # Vehicle
    vehicle_type = forms.ChoiceField(choices=Vehicle.VehicleType.choices)
    vehicle_company = forms.CharField(max_length=60)
    vehicle_model = forms.CharField(max_length=60)
    registration_number = forms.CharField(label="Vehicle registration number", max_length=20,
                                          widget=forms.TextInput(attrs={"placeholder": "TS09AB1234"}))
    vehicle_photo = forms.ImageField(widget=forms.FileInput(attrs=IMG), validators=[validate_image_file])
    # Documents
    driving_licence_number = forms.CharField(max_length=20, validators=[licence_validator])
    driving_licence_image = forms.FileField(widget=forms.FileInput(attrs=DOC), validators=[validate_document_file],
                                            help_text="PDF/JPG/PNG, max 5 MB")
    rc_document = forms.FileField(label="Vehicle RC document", widget=forms.FileInput(attrs=DOC),
                                  validators=[validate_document_file])
    insurance_document = forms.FileField(required=False, label="Insurance document (optional)",
                                         widget=forms.FileInput(attrs=DOC), validators=[validate_document_file])
    # Location
    latitude = forms.FloatField(validators=latitude_validators, widget=forms.NumberInput(attrs={"step": "any"}))
    longitude = forms.FloatField(validators=longitude_validators, widget=forms.NumberInput(attrs={"step": "any"}))

    def clean_registration_number(self):
        driver = getattr(self.existing_user, "driver_profile", None) if self.existing_user else None
        vehicle = getattr(driver, "vehicle", None) if driver else None
        return _vehicle_number(
            self.cleaned_data["registration_number"],
            exclude_pk=vehicle.pk if vehicle else None,
        )

    def clean_driving_licence_number(self):
        number = self.cleaned_data["driving_licence_number"].strip().upper()
        existing_documents = DriverDocument.objects.filter(driving_licence_number__iexact=number)
        if self.existing_user:
            existing_documents = existing_documents.exclude(driver__user_id=self.existing_user.pk)
        if existing_documents.exists():
            raise ValidationError("This driving licence number is already registered.")
        return number

    @transaction.atomic
    def save(self):
        d = self.cleaned_data
        user = self.existing_user
        if not user or not user.has_role(User.Role.DRIVER) or user.is_staff:
            raise ValueError("Driver profile completion requires an authenticated driver account.")
        user.email = d["email"]
        user.phone = d["phone"]
        user.first_name = d["full_name"][:150]
        user.save(update_fields=["email", "phone", "first_name", "updated_at"])

        driver = getattr(user, "driver_profile", None)
        if driver:
            driver.full_name = d["full_name"]
            driver.whatsapp_number = d["whatsapp_number"]
            driver.village = d["village"]
            driver.address = d["address"]
            driver.profile_image = d["profile_image"]
            driver.latitude = d["latitude"]
            driver.longitude = d["longitude"]
            driver.location_updated_at = timezone.now()
            driver.availability_status = DriverProfile.Availability.OFFLINE
            driver.verification_status = DriverProfile.Verification.PENDING
            driver.rejection_reason = ""
            driver.save()
        else:
            driver = DriverProfile.objects.create(
                user=user, full_name=d["full_name"], whatsapp_number=d["whatsapp_number"], village=d["village"],
                address=d["address"], profile_image=d["profile_image"], latitude=d["latitude"],
                longitude=d["longitude"], location_updated_at=timezone.now(),
                availability_status=DriverProfile.Availability.OFFLINE,
                verification_status=DriverProfile.Verification.PENDING,
            )

        vehicle = getattr(driver, "vehicle", None)
        if vehicle:
            vehicle.vehicle_type = d["vehicle_type"]
            vehicle.vehicle_company = d["vehicle_company"]
            vehicle.vehicle_model = d["vehicle_model"]
            vehicle.registration_number = d["registration_number"]
            vehicle.vehicle_photo = d["vehicle_photo"]
            vehicle.save()
        else:
            Vehicle.objects.create(
                driver=driver, vehicle_type=d["vehicle_type"], vehicle_company=d["vehicle_company"],
                vehicle_model=d["vehicle_model"], registration_number=d["registration_number"],
                vehicle_photo=d["vehicle_photo"],
            )

        document = driver.current_document
        if document:
            document.driving_licence_number = d["driving_licence_number"]
            document.driving_licence_image = d["driving_licence_image"]
            document.rc_document = d["rc_document"]
            document.insurance_document = d.get("insurance_document") or ""
            document.verification_status = DriverProfile.Verification.PENDING
            document.save()
        else:
            DriverDocument.objects.create(
                driver=driver, driving_licence_number=d["driving_licence_number"],
                driving_licence_image=d["driving_licence_image"], rc_document=d["rc_document"],
                insurance_document=d.get("insurance_document") or "",
            )
        DriverVerification.objects.create(driver=driver, admin=None, status=DriverProfile.Verification.PENDING,
                                          remarks="Registration submitted.")
        return user


class DriverPersonalForm(BootstrapFormMixin, forms.Form):
    """Personal + contact + location. These changes do NOT trigger re-verification."""

    full_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    phone = forms.CharField(label="Mobile number", max_length=10, validators=[phone_validator])
    whatsapp_number = forms.CharField(max_length=10, validators=[phone_validator])
    village = forms.CharField(max_length=100)
    address = forms.CharField(max_length=300, widget=forms.Textarea(attrs={"rows": 3}))
    profile_image = forms.ImageField(required=False, widget=forms.FileInput(attrs=IMG), validators=[validate_image_file],
                                     help_text="Leave empty to keep the current photo")
    latitude = forms.FloatField(validators=latitude_validators, widget=forms.NumberInput(attrs={"step": "any"}))
    longitude = forms.FloatField(validators=longitude_validators, widget=forms.NumberInput(attrs={"step": "any"}))

    def __init__(self, *args, driver, **kwargs):
        self.driver = driver
        kwargs.setdefault("initial", {
            "full_name": driver.full_name, "email": driver.user.email, "phone": driver.user.phone,
            "whatsapp_number": driver.whatsapp_number, "village": driver.village, "address": driver.address,
            "latitude": driver.latitude, "longitude": driver.longitude,
        })
        super().__init__(*args, **kwargs)
        self.fields["email"].disabled = True

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.exclude(pk=self.driver.user_id).filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if User.objects.exclude(pk=self.driver.user_id).filter(phone=phone).exists():
            raise ValidationError("This mobile number is already registered.")
        return phone

    @transaction.atomic
    def save(self):
        d, drv = self.cleaned_data, self.driver
        user = drv.user
        user.email, user.phone, user.first_name = d["email"], d["phone"], d["full_name"][:150]
        user.save(update_fields=["email", "phone", "first_name", "updated_at"])
        if (d["latitude"], d["longitude"]) != (drv.latitude, drv.longitude):
            drv.location_updated_at = timezone.now()
        drv.full_name, drv.whatsapp_number = d["full_name"], d["whatsapp_number"]
        drv.village, drv.address = d["village"], d["address"]
        drv.latitude, drv.longitude = d["latitude"], d["longitude"]
        if d.get("profile_image"):
            drv.profile_image = d["profile_image"]
        drv.save()
        return drv


class LocationForm(forms.Form):
    latitude = forms.FloatField(min_value=-90, max_value=90)
    longitude = forms.FloatField(min_value=-180, max_value=180)


class VehicleForm(BootstrapFormMixin, forms.ModelForm):
    registration_number = forms.CharField(max_length=20)
    vehicle_photo = forms.ImageField(required=False, widget=forms.FileInput(attrs=IMG), validators=[validate_image_file],
                                     help_text="Leave empty to keep the current photo")

    class Meta:
        model = Vehicle
        fields = ["vehicle_type", "vehicle_company", "vehicle_model", "registration_number", "vehicle_photo"]

    def clean_registration_number(self):
        return _vehicle_number(self.cleaned_data["registration_number"], exclude_pk=self.instance.pk)


class DocumentForm(BootstrapFormMixin, forms.ModelForm):
    driving_licence_image = forms.FileField(required=False, label="Driving licence (PDF/image)",
                                            widget=forms.FileInput(attrs=DOC), validators=[validate_document_file])
    rc_document = forms.FileField(required=False, label="Vehicle RC document", widget=forms.FileInput(attrs=DOC),
                                  validators=[validate_document_file])
    insurance_document = forms.FileField(required=False, label="Insurance document (optional)",
                                         widget=forms.FileInput(attrs=DOC), validators=[validate_document_file])

    class Meta:
        model = DriverDocument
        fields = ["driving_licence_number", "driving_licence_image", "rc_document", "insurance_document"]

    def clean_driving_licence_number(self):
        number = self.cleaned_data["driving_licence_number"].strip().upper()
        qs = DriverDocument.objects.filter(driving_licence_number__iexact=number).exclude(driver=self.instance.driver)
        if qs.exists():
            raise ValidationError("This driving licence number is already registered to another driver.")
        return number
