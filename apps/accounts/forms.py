import logging

from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    UserCreationForm,
)
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from apps.accounts.deletion import DELETED_USERNAME_PREFIX
from apps.accounts.models import BIO_MAX_LENGTH, User
from apps.accounts.throttling import email_allowed, login_locked, password_check_locked
from apps.accounts.verification import unverified_login
from apps.core.logs import security_event


class RegistrationForm(UserCreationForm):
    email = forms.EmailField(required=True)
    accept_terms = forms.BooleanField(
        required=True,
        label=_("I am 13 or older and accept the Terms of use and the Privacy policy."),
    )

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def clean_username(self):
        # None once Django has refused the name as taken.
        username = super().clean_username()
        if username and username.lower().startswith(DELETED_USERNAME_PREFIX):
            raise forms.ValidationError(_("This username is reserved."))
        else:
            return username

    def clean_email(self):
        """The form stays valid for an address that already has an account, so it cannot tell
        anyone which addresses do; `existing_user` is that account, which the view emails."""
        email = self.cleaned_data["email"]
        self.existing_user = User.objects.filter(email__iexact=email).first()
        return email

    def _get_validation_exclusions(self):
        # The address's uniqueness is clean_email's quiet check, not the model constraint's error.
        return super()._get_validation_exclusions() | {"email"}


class LoginForm(AuthenticationForm):
    """The site's login, which names the lockout instead of calling the password wrong."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "throttled": _("Too many failed sign-ins. Try again in a few minutes."),
        "unverified": _("Confirm your email to log in. Open the link we sent you."),
    }

    def clean(self):
        username = self.cleaned_data.get("username")
        if username and login_locked(self.request, username):
            security_event("login_locked", self.request, level=logging.WARNING, user=username)
            raise ValidationError(self.error_messages["throttled"], code="throttled")
        else:
            pass  # The password check decides.
        return super().clean()

    def get_invalid_login_error(self):
        if unverified_login(self.cleaned_data.get("username"), self.cleaned_data.get("password")):
            return ValidationError(self.error_messages["unverified"], code="unverified")
        else:
            return super().get_invalid_login_error()


THROTTLED_PASSWORD_MESSAGE = _("Too many wrong passwords. Try again in a few minutes.")
THROTTLED_EMAIL_MESSAGE = _("Too many emails were asked for. Try again in an hour.")


class DeleteAccountForm(forms.Form):
    password = forms.CharField(
        label=_("Your password"), strip=False, widget=forms.PasswordInput(render_value=False)
    )

    def __init__(self, user, *args, request=None, **kwargs):
        self.user = user
        self.request = request
        super().__init__(*args, **kwargs)

    def clean_password(self):
        password = self.cleaned_data["password"]
        locked, right = password_check_locked(self.request, self.user, password)
        if locked:
            raise forms.ValidationError(THROTTLED_PASSWORD_MESSAGE, code="throttled")
        elif not right:
            raise forms.ValidationError(_("The password is not right."))
        else:
            return password


class ThrottledPasswordChangeForm(PasswordChangeForm):
    """Django's password change, whose old-password check counts with the failed logins."""

    def __init__(self, user, *args, request=None, **kwargs):
        self.request = request
        super().__init__(user, *args, **kwargs)

    def clean_old_password(self):
        old_password = self.cleaned_data["old_password"]
        locked, right = password_check_locked(self.request, self.user, old_password)
        if locked:
            raise forms.ValidationError(THROTTLED_PASSWORD_MESSAGE, code="throttled")
        elif not right:
            raise forms.ValidationError(
                self.error_messages["password_incorrect"], code="password_incorrect"
            )
        else:
            return old_password


class LimitedPasswordResetForm(PasswordResetForm):
    """Django's password reset, which sends nothing past the email limits; the page answers the
    same either way, as it does for an unknown address."""

    def save(self, *args, request=None, **kwargs):
        email = self.cleaned_data["email"]
        if email_allowed(request, email):
            for user in self.get_users(email):
                security_event("password_reset_requested", request, user=user.get_username())
            super().save(*args, request=request, **kwargs)
        else:
            pass  # Over the limit: nothing is sent, and the page does not say so.


class ResendVerificationForm(forms.Form):
    email = forms.EmailField(label=_("Email"))


class MultilineCharField(forms.CharField):
    """Browsers submit textarea line breaks as CRLF but count them as one character against
    `maxlength`; normalising to LF keeps the server's length check in step with the browser."""

    def to_python(self, value):
        return super().to_python(value).replace("\r\n", "\n")


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("bio",)
        field_classes = {"bio": MultilineCharField}
        widgets = {"bio": forms.Textarea}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["bio"].help_text = _("Shown on your profile, up to %(limit)s characters.") % {
            "limit": BIO_MAX_LENGTH
        }
