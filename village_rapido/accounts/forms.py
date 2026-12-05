"""Shared form plumbing: Bootstrap styling, common registration fields, role-aware login forms."""
from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError

from .validators import phone_validator

User = get_user_model()


class BootstrapFormMixin:
    """Adds Bootstrap 5 classes to widgets and marks invalid fields with `is-invalid`."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                css = "form-check-input"
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                css = "form-select"
            else:
                css = "form-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {css}".strip()

    def full_clean(self):
        super().full_clean()
        if self.is_bound:
            for name in self._errors:
                if name in self.fields:
                    widget = self.fields[name].widget
                    widget.attrs["class"] = f"{widget.attrs.get('class', '')} is-invalid".strip()


class UserFieldsMixin(BootstrapFormMixin, forms.Form):
    """Fields common to customer and driver registration."""

    full_name = forms.CharField(max_length=150)
    username = forms.CharField(max_length=150, validators=[UnicodeUsernameValidator()],
                               help_text="Letters, digits and @/./+/-/_ only.")
    email = forms.EmailField()
    phone = forms.CharField(label="Mobile number", max_length=10, validators=[phone_validator],
                            widget=forms.TextInput(attrs={"inputmode": "numeric", "placeholder": "10-digit number"}))
    password1 = forms.CharField(label="Password", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Confirm password", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    village = forms.CharField(label="Village name", max_length=100)
    address = forms.CharField(label="Complete address", max_length=300, widget=forms.Textarea(attrs={"rows": 3}))

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("This username is already taken.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if User.objects.filter(phone=phone).exists():
            raise ValidationError("This mobile number is already registered.")
        return phone

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2:
            if p1 != p2:
                self.add_error("password2", "The two passwords do not match.")
            else:
                try:
                    password_validation.validate_password(
                        p1, user=User(username=cleaned.get("username", ""), email=cleaned.get("email", ""))
                    )
                except ValidationError as exc:
                    self.add_error("password1", exc)
        return cleaned


class RoleLoginForm(BootstrapFormMixin, AuthenticationForm):
    """Login with username or email; each portal only lets its own role in."""

    username = forms.CharField(label="Username or email", widget=forms.TextInput(attrs={"autofocus": True}))
    portal_label = "customer"
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Incorrect username/email or password. Please try again.",
        "inactive": "This account has been blocked. Please contact the administrator.",
        "wrong_portal": "These credentials do not belong to a %(portal)s account.",
    }

    def user_allowed(self, user):
        return user.role == User.Role.CUSTOMER and not user.is_staff

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)  # blocks inactive users
        if not self.user_allowed(user):
            raise ValidationError(self.error_messages["wrong_portal"], code="wrong_portal",
                                  params={"portal": self.portal_label})


class CustomerLoginForm(RoleLoginForm):
    portal_label = "customer"


class DriverLoginForm(RoleLoginForm):
    portal_label = "driver"

    def user_allowed(self, user):
        return user.role == User.Role.DRIVER and not user.is_staff


class AdminLoginForm(RoleLoginForm):
    portal_label = "admin"

    def user_allowed(self, user):
        return user.is_superuser or user.is_staff
