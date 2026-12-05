from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q


class EmailOrUsernameBackend(ModelBackend):
    """Log in with username OR email. Returns blocked users too so the login form can
    show a clear 'account blocked' message; get_user() still rejects inactive sessions."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        User = get_user_model()
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)
        if not username or not password:
            return None
        users = User.objects.filter(Q(username__iexact=username) | Q(email__iexact=username))
        if users.count() != 1:
            User().set_password(password)  # constant-ish timing
            return None
        user = users.first()
        return user if user.check_password(password) else None
