from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.forms import BootstrapFormMixin, UserFieldsMixin
from accounts.validators import (
    latitude_validators, longitude_validators, phone_validator, validate_image_file,
)

from .models import CustomerProfile

User = get_user_model()


class CustomerRegisterForm(UserFieldsMixin):
    @transaction.atomic
    def save(self):
        d = self.cleaned_data
        user = User.objects.create_user(
            username=d["username"], email=d["email"], password=d["password1"],
            phone=d["phone"], role=User.Role.CUSTOMER, first_name=d["full_name"][:150],
        )
        CustomerProfile.objects.create(user=user, full_name=d["full_name"], village=d["village"], address=d["address"])
        return user


class CustomerProfileForm(BootstrapFormMixin, forms.Form):
    """Role is deliberately NOT a field here, so it can never be changed through profile updates."""

    full_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    phone = forms.CharField(label="Mobile number", max_length=10, validators=[phone_validator])
    village = forms.CharField(max_length=100)
    address = forms.CharField(max_length=300, widget=forms.Textarea(attrs={"rows": 3}))
    profile_image = forms.ImageField(required=False, widget=forms.FileInput(attrs={"accept": "image/*"}),
                                     validators=[validate_image_file])

    def __init__(self, *args, profile, **kwargs):
        self.profile = profile
        user = profile.user
        kwargs.setdefault("initial", {
            "full_name": profile.full_name, "email": user.email, "phone": user.phone,
            "village": profile.village, "address": profile.address,
        })
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.exclude(pk=self.profile.user_id).filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if User.objects.exclude(pk=self.profile.user_id).filter(phone=phone).exists():
            raise ValidationError("This mobile number is already registered.")
        return phone

    @transaction.atomic
    def save(self):
        d, p, u = self.cleaned_data, self.profile, self.profile.user
        u.email, u.phone, u.first_name = d["email"], d["phone"], d["full_name"][:150]
        u.save(update_fields=["email", "phone", "first_name", "updated_at"])
        p.full_name, p.village, p.address = d["full_name"], d["village"], d["address"]
        if d.get("profile_image"):
            p.profile_image = d["profile_image"]
        p.save()
        return p


class LocationSearchForm(BootstrapFormMixin, forms.Form):
    """Coordinates from browser GPS, or typed manually when GPS is unavailable."""

    village = forms.CharField(label="Village / location name", max_length=100, required=False)
    latitude = forms.FloatField(validators=latitude_validators, widget=forms.NumberInput(attrs={"step": "any", "placeholder": "e.g. 17.385044"}))
    longitude = forms.FloatField(validators=longitude_validators, widget=forms.NumberInput(attrs={"step": "any", "placeholder": "e.g. 78.486671"}))
