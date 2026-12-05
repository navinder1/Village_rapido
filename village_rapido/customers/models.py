import os
import uuid

from django.conf import settings
from django.db import models

from accounts.validators import latitude_validators, longitude_validators


def customer_photo_path(instance, filename):
    return f"profiles/customers/{uuid.uuid4().hex}{os.path.splitext(filename)[1].lower()}"


class CustomerProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="customer_profile")
    full_name = models.CharField(max_length=150)
    village = models.CharField(max_length=100)
    address = models.TextField(max_length=300)
    latitude = models.FloatField(null=True, blank=True, validators=latitude_validators)
    longitude = models.FloatField(null=True, blank=True, validators=longitude_validators)
    profile_image = models.ImageField(upload_to=customer_photo_path, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.full_name
