"""Authentication by email *or* the internal generated username.

The public sign-up form no longer asks for a username, so members need to be
able to sign in with the email they registered. Existing accounts and staff
accounts can still sign in with their username.
"""

from django.contrib.auth.backends import ModelBackend
from django.db.models import Q

from .models import User


class EmailOrUsernameBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)
        if not username or password is None:
            return None

        candidates = User.objects.filter(
            Q(username__iexact=username) | Q(email__iexact=username)
        ).order_by("pk")
        for user in candidates:
            if user.check_password(password) and self.user_can_authenticate(user):
                return user

        # Match ModelBackend's work factor so a missing identifier cannot be
        # distinguished from a wrong password by timing.
        User().set_password(password)
        return None
