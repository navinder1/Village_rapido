from django.contrib.auth.models import AbstractUser
from django.db import models

from .validators import phone_validator


class User(AbstractUser):
    """Custom user with a role. Role is set by the registration flow only, never from profile forms."""

    class Role(models.TextChoices):
        CUSTOMER = "CUSTOMER", "Customer"
        DRIVER = "DRIVER", "Driver"
        ADMIN = "ADMIN", "Admin"

    email = models.EmailField("email address", unique=True)
    phone = models.CharField(
        "mobile number",
        max_length=10,
        unique=True,
        null=True,
        blank=True,
        validators=[phone_validator],
    )
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.CUSTOMER, db_index=True)
    customer_portal_enabled = models.BooleanField(default=False)
    driver_portal_enabled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    REQUIRED_FIELDS = ["email", "phone"]

    class Meta:
        ordering = ["-date_joined"]

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)

    @property
    def is_admin_user(self):
        return self.is_superuser or self.is_staff

    def has_role(self, role):
        if self.role == role:
            return True
        if role == self.Role.CUSTOMER:
            return self.customer_portal_enabled
        if role == self.Role.DRIVER:
            return self.driver_portal_enabled
        return False

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"
