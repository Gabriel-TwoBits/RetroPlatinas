"""Email confirmation of the accounts signed up on the site."""

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

User = get_user_model()


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    key_salt = "apps.accounts.verification.EmailVerificationTokenGenerator"

    def _make_hash_value(self, user, timestamp):
        # Confirming changes the hash, so a link works once.
        return f"{super()._make_hash_value(user, timestamp)}{user.email_verified}"


email_verification_token = EmailVerificationTokenGenerator()


def send_verification_email(request, user):
    context = {
        "user": user,
        "protocol": request.scheme,
        "domain": request.get_host(),
        "uid": urlsafe_base64_encode(force_bytes(user.pk)),
        "token": email_verification_token.make_token(user),
    }
    # An email subject is one line.
    subject = "".join(render_to_string("accounts/verify-email-subject.txt", context).splitlines())
    body = render_to_string("accounts/verify-email-email.txt", context)
    send_mail(subject, body, None, [user.email])


def user_from_uid(uidb64):
    """The user an emailed link names, or None for a malformed or unknown id."""
    try:
        return User._default_manager.get(pk=urlsafe_base64_decode(uidb64).decode())
    except (TypeError, ValueError, OverflowError, User.DoesNotExist, ValidationError):
        return None


def unverified_login(username, password):
    """Whether `username` and `password` are right but the account still awaits its email."""
    if not username or not password:
        return False
    else:
        user = User._default_manager.filter(
            username=username, email_verified=False, is_active=True
        ).first()
        return user is not None and user.check_password(password)
