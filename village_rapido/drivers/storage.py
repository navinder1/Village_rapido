from django.conf import settings
from django.core.files.storage import FileSystemStorage


def get_private_storage():
    """Storage for sensitive documents. Lives outside MEDIA_ROOT and is never mapped to a URL."""
    return FileSystemStorage(location=str(settings.PRIVATE_MEDIA_ROOT), base_url="/private-not-served/")
