"""Reusable validators: phone numbers, coordinates, vehicle numbers and uploaded files."""
import os
import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator

phone_validator = RegexValidator(
    r"^[6-9]\d{9}$", "Enter a valid 10-digit Indian mobile number (digits only, starting with 6-9)."
)
licence_validator = RegexValidator(
    r"^[A-Za-z0-9\- ]{8,20}$", "Enter a valid driving licence number (8-20 letters, digits, spaces or hyphens)."
)
vehicle_number_validator = RegexValidator(
    r"^[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{1,4}$", "Enter a valid registration number, e.g. TS09AB1234."
)
latitude_validators = [MinValueValidator(-90.0), MaxValueValidator(90.0)]
longitude_validators = [MinValueValidator(-180.0), MaxValueValidator(180.0)]

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
DOCUMENT_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}


def normalize_vehicle_number(value):
    return re.sub(r"[\s\-]", "", value or "").upper()


def _looks_like(file_obj, ext):
    """Check magic bytes so a renamed .exe/.html can't pass as an image/PDF."""
    pos = file_obj.tell() if hasattr(file_obj, "tell") else 0
    head = file_obj.read(12)
    file_obj.seek(pos)
    if ext == ".pdf":
        return head.startswith(b"%PDF")
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8")
    if ext == ".png":
        return head.startswith(b"\x89PNG")
    if ext == ".webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    return False


def _check(file_obj, allowed, max_mb, label):
    ext = os.path.splitext(file_obj.name)[1].lower()
    if ext not in allowed:
        raise ValidationError(f"Unsupported file type. Allowed: {', '.join(sorted(allowed))}.")
    if file_obj.size > max_mb * 1024 * 1024:
        raise ValidationError(f"{label} must be smaller than {max_mb} MB.")
    if not _looks_like(file_obj, ext):
        raise ValidationError("The file content does not match its extension.")


def validate_image_file(file_obj):
    _check(file_obj, IMAGE_EXTENSIONS, settings.MAX_IMAGE_SIZE_MB, "Image")


def validate_document_file(file_obj):
    _check(file_obj, DOCUMENT_EXTENSIONS, settings.MAX_DOCUMENT_SIZE_MB, "Document")
