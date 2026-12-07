import logging

from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import PermissionDenied

from apps.accounts.throttling import clear_login_failures, login_locked, record_login_failure
from apps.core.logs import security_event


class ThrottledModelBackend(ModelBackend):
    """The password check of every login (site, admin, emulator), refused for a username and
    address past LOGIN_FAILURE_LIMIT failed attempts until the window closes."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None or password is None:
            return super().authenticate(request, username, password, **kwargs)
        elif login_locked(request, username):
            security_event("login_locked", request, level=logging.WARNING, user=username)
            # Raised, not returned: `authenticate` then tries no other backend.
            raise PermissionDenied
        else:
            pass  # A login the throttle lets through.
        user = super().authenticate(request, username, password, **kwargs)
        if user is None:
            record_login_failure(request, username)
            security_event("login_failed", request, level=logging.WARNING, user=username)
        else:
            clear_login_failures(request, username)
            security_event("login_succeeded", request, user=user.get_username())
        return user

    def user_can_authenticate(self, user):
        """Refuses an account signed up on the site until its email is confirmed."""
        return super().user_can_authenticate(user) and user.email_verified
