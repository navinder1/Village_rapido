"""Shared form plumbing: Bootstrap styling, common registration fields, role-aware login forms."""
from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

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
    """Fields used to complete a customer or driver profile."""

    full_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    phone = forms.CharField(label="Mobile number", max_length=10, validators=[phone_validator],
                            widget=forms.TextInput(attrs={"inputmode": "numeric", "placeholder": "10-digit number"}))
    village = forms.CharField(label="Village name", max_length=100)
    address = forms.CharField(label="Complete address", max_length=300, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, verified_email=None, existing_user=None, **kwargs):
        self.existing_user = existing_user
        if existing_user and not verified_email:
            verified_email = existing_user.email
        self.verified_email = verified_email
        initial = kwargs.setdefault("initial", {})
        if existing_user:
            initial.setdefault("full_name", existing_user.first_name)
            initial.setdefault("phone", existing_user.phone)
        if verified_email:
            initial["email"] = verified_email
        super().__init__(*args, **kwargs)
        if verified_email:
            self.fields["email"].disabled = True

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if self.verified_email and email != self.verified_email:
            raise ValidationError("Use the email address verified with your OTP.")
        existing_emails = User.objects.filter(email__iexact=email)
        if self.existing_user:
            existing_emails = existing_emails.exclude(pk=self.existing_user.pk)
        if existing_emails.exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        existing_phones = User.objects.filter(phone=phone)
        if self.existing_user:
            existing_phones = existing_phones.exclude(pk=self.existing_user.pk)
        if existing_phones.exists():
            raise ValidationError("This mobile number is already registered.")
        return phone


class EmailOTPRequestForm(BootstrapFormMixin, forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True})
    )
    role = forms.ChoiceField(label="Register as", required=False)

    def __init__(self, *args, allow_role_selection=False, **kwargs):
        super().__init__(*args, **kwargs)
        if allow_role_selection:
            self.fields["role"].choices = (
                (User.Role.CUSTOMER, "Customer"),
                (User.Role.DRIVER, "Driver"),
            )
        else:
            self.fields.pop("role")

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class EmailOTPVerifyForm(BootstrapFormMixin, forms.Form):
    otp = forms.CharField(
        label="6-digit verification code",
        min_length=6,
        max_length=6,
        validators=[RegexValidator(r"^\d{6}$", "Enter the 6-digit code from your email.")],
        widget=forms.TextInput(attrs={
            "inputmode": "numeric",
            "autocomplete": "one-time-code",
            "autofocus": True,
            "placeholder": "000000",
        }),
    )
