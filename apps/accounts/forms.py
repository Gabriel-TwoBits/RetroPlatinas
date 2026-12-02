from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from apps.accounts.deletion import DELETED_USERNAME_PREFIX
from apps.accounts.models import BIO_MAX_LENGTH, User
from apps.accounts.throttling import login_locked
from apps.accounts.verification import unverified_login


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
        email = self.cleaned_data["email"]
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_("A user with that email already exists."))
        return email


class LoginForm(AuthenticationForm):
    """The site's login, which names the lockout instead of calling the password wrong."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "throttled": _("Too many failed sign-ins. Try again in a few minutes."),
        "unverified": _("Confirm your email to log in: open the link we sent you."),
    }

    def clean(self):
        username = self.cleaned_data.get("username")
        if username and login_locked(self.request, username):
            raise ValidationError(self.error_messages["throttled"], code="throttled")
        else:
            pass  # The password check decides.
        return super().clean()

    def get_invalid_login_error(self):
        if unverified_login(self.cleaned_data.get("username"), self.cleaned_data.get("password")):
            return ValidationError(self.error_messages["unverified"], code="unverified")
        else:
            return super().get_invalid_login_error()


class DeleteAccountForm(forms.Form):
    password = forms.CharField(
        label=_("Your password"), strip=False, widget=forms.PasswordInput(render_value=False)
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError(_("The password is not right."))
        else:
            return password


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
