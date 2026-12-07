from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import InvalidPage
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import get_language, gettext
from django.views import i18n
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.accounts.deletion import anonymize
from apps.accounts.forms import (
    THROTTLED_EMAIL_MESSAGE,
    DeleteAccountForm,
    ProfileForm,
    RegistrationForm,
    ResendVerificationForm,
    ThrottledPasswordChangeForm,
)
from apps.accounts.friends import follow_context, friends_context
from apps.accounts.models import Friendship
from apps.accounts.profile import VALID_TABS, profile_context
from apps.accounts.progress_reset import ResetProgressForm
from apps.accounts.ranking import BOARD_CACHE_MINUTES, MODE_HARDCORE, VALID_MODES, board_html
from apps.accounts.throttling import email_allowed
from apps.accounts.verification import (
    email_verification_token,
    send_account_exists_email,
    send_verification_email,
    user_from_uid,
)
from apps.core import htmx
from apps.core.logs import security_event

User = get_user_model()


class PasswordChangeView(auth_views.PasswordChangeView):
    form_class = ThrottledPasswordChangeForm

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "request": self.request}

    def form_valid(self, form):
        security_event("password_changed", self.request, user=form.user.get_username())
        return super().form_valid(form)


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    def form_valid(self, form):
        security_event("password_reset_completed", self.request, user=form.user.get_username())
        return super().form_valid(form)


def _site_language(code):
    """`code` when the site offers that language, else the site's default."""
    if code in dict(settings.LANGUAGES):
        return code
    else:
        return settings.LANGUAGE_CODE


@require_POST
def set_language(request):
    """Django's language switch; a signed-in user's choice is also kept on the account, the
    language the emulator receives achievement text in."""
    response = i18n.set_language(request)
    language = request.POST.get(i18n.LANGUAGE_QUERY_PARAMETER)
    if request.user.is_authenticated and language in dict(settings.LANGUAGES):
        request.user.language = language
        request.user.save(update_fields=["language"])
    else:
        pass  # Signed out, or a language the site does not offer, which Django ignores too.
    return response


def register(request):
    form = RegistrationForm(request.POST or None)
    if not form.is_valid():
        return render(request, "accounts/register.html", {"form": form})
    elif not email_allowed(request, form.cleaned_data["email"]):
        form.add_error(None, THROTTLED_EMAIL_MESSAGE)
        return render(request, "accounts/register.html", {"form": form})
    elif form.existing_user is not None:
        # The same answer as a new sign-up; the address's owner learns about it by email.
        security_event("registration_email_taken", request, user=form.existing_user.get_username())
        send_account_exists_email(request, form.existing_user)
        return redirect("verify_email_sent")
    else:
        user = form.save(commit=False)
        user.email_verified = False
        user.language = _site_language(get_language())
        user.save()
        security_event("account_registered", request, user=user.get_username())
        send_verification_email(request, user)
        return redirect("verify_email_sent")


@require_safe
def verify_email_sent(request):
    return render(request, "accounts/verify-email-sent.html")


@require_safe
def verify_email(request, uidb64, token):
    user = user_from_uid(uidb64)
    if user is not None and email_verification_token.check_token(user, token):
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        security_event("email_verified", request, user=user.get_username())
        # No login here: a link someone else sends would sign the reader into their account.
        messages.success(request, gettext("Email confirmed. Log in to start."))
        return redirect("login")
    else:
        return render(request, "accounts/verify-email-invalid.html")


@require_http_methods(["GET", "POST"])
def resend_verification(request):
    form = ResendVerificationForm(request.POST or None)
    if form.is_valid() and not email_allowed(request, form.cleaned_data["email"]):
        form.add_error(None, THROTTLED_EMAIL_MESSAGE)
        return render(request, "accounts/verify-email-resend.html", {"form": form})
    elif form.is_valid():
        user = User.objects.filter(
            email__iexact=form.cleaned_data["email"], email_verified=False, is_active=True
        ).first()
        if user is not None:
            send_verification_email(request, user)
        else:
            pass  # The same answer either way: the page must not tell which emails have accounts.
        return redirect("verify_email_sent")
    else:
        return render(request, "accounts/verify-email-resend.html", {"form": form})


def user_detail(request, username):
    profile_user = get_object_or_404(User, username=username)
    context = {
        **profile_context(profile_user, request.user),
        **follow_context(profile_user, request.user),
    }
    return render(request, "accounts/profile.html", context)


def user_panel(request, username, tab):
    if tab not in VALID_TABS:
        raise Http404("Unknown profile tab")
    profile_user = get_object_or_404(User, username=username)
    context = profile_context(profile_user, request.user)
    return render(request, f"accounts/partials/panel-{tab}.html", context)


@require_safe
def user_friends(request, username):
    profile_user = get_object_or_404(User, username=username)
    return render(request, "accounts/friends.html", friends_context(profile_user))


def _follow_answer(request, profile_user):
    """HTMX swaps in the re-rendered follow control; a plain form post returns to the profile."""
    if htmx.is_htmx(request):
        return render(
            request,
            "accounts/partials/follow-control.html",
            follow_context(profile_user, request.user),
        )
    else:
        return redirect("user_detail", username=profile_user.username)


@htmx.login_required()
@require_POST
def follow(request, username):
    friend = get_object_or_404(User, username=username, is_active=True)
    if friend.pk == request.user.pk:
        return HttpResponseBadRequest(gettext("You cannot follow yourself."))
    else:
        Friendship.objects.get_or_create(user=request.user, friend=friend)
        return _follow_answer(request, friend)


@htmx.login_required()
@require_POST
def unfollow(request, username):
    friend = get_object_or_404(User, username=username)
    Friendship.objects.filter(user=request.user, friend=friend).delete()
    return _follow_answer(request, friend)


@login_required
@require_http_methods(["GET", "POST"])
def edit_profile(request, username):
    profile_user = get_object_or_404(User, username=username)
    if request.user.pk != profile_user.pk:
        raise PermissionDenied("Only the owner edits a profile.")
    if request.method == "POST":
        form = ProfileForm(request.POST, instance=profile_user)
        if form.is_valid():
            # Only the bio: a full save would write back stale points and API token.
            form.save(commit=False).save(update_fields=["bio"])
            return redirect("user_detail", username=profile_user.username)
    else:
        form = ProfileForm(instance=profile_user)
    return render(
        request, "accounts/profile-edit.html", {"form": form, "profile_user": profile_user}
    )


@login_required
@require_http_methods(["GET", "POST"])
def delete_account(request, username):
    profile_user = get_object_or_404(User, username=username)
    form = DeleteAccountForm(profile_user, request.POST or None, request=request)
    if request.user.pk != profile_user.pk:
        raise PermissionDenied("Only the owner deletes an account.")
    elif form.is_valid():
        # Logged first: anonymizing renames the account.
        security_event("account_deleted", request, user=profile_user.get_username())
        anonymize(profile_user)
        logout(request)
        messages.success(request, gettext("Your account was deleted."))
        return redirect("/")
    else:
        return render(
            request,
            "accounts/delete-account.html",
            {"form": form, "profile_user": profile_user},
        )


def _owner(request, username):
    profile_user = get_object_or_404(User, username=username)
    if request.user.pk != profile_user.pk:
        raise PermissionDenied("Only the owner resets their progress.")
    else:
        return profile_user


@login_required
@require_safe
def reset_progress(request, username):
    """Picks what to reset: a set, then one of its achievements or all of them. HTMX swaps the
    second select in when the set changes."""
    profile_user = _owner(request, username)
    form = ResetProgressForm(profile_user, request.GET or None)
    return render(
        request,
        "accounts/reset-progress.html",
        {"profile_user": profile_user, "form": form, "chosen_set": form.chosen_set()},
    )


@login_required
@require_http_methods(["GET", "POST"])
def reset_progress_confirm(request, username):
    """Asks before a reset (GET) and makes it (POST); a target the player has no unlock of 404s."""
    profile_user = _owner(request, username)
    data = request.POST if request.method == "POST" else request.GET
    form = ResetProgressForm(profile_user, data)
    if not form.is_valid():
        raise Http404("Nothing of yours to reset")
    elif request.method == "POST":
        achievement = form.cleaned_data["achievement"]
        security_event(
            "progress_reset",
            request,
            user=profile_user.get_username(),
            game=form.cleaned_data["game"].pk,
            achievement=achievement.pk if achievement is not None else None,
        )
        form.reset()
        messages.success(request, gettext("Your progress was reset."))
        return redirect("reset_progress", username=profile_user.username)
    else:
        return render(
            request,
            "accounts/reset-progress-confirm.html",
            {
                "profile_user": profile_user,
                "game": form.cleaned_data["game"],
                "achievement": form.cleaned_data["achievement"],
                "achievement_count": form.achievement_count(),
            },
        )


def _ranking_page_number(request):
    try:
        return int(request.GET.get("page", 1))
    except ValueError as error:
        raise Http404("Unknown ranking page") from error


@require_safe
def ranking(request):
    mode = request.GET.get("mode", MODE_HARDCORE)
    if mode not in VALID_MODES:
        return HttpResponseBadRequest(gettext("Unknown ranking mode"))
    else:
        try:
            board = board_html(mode, _ranking_page_number(request))
        except InvalidPage as error:
            raise Http404("Unknown ranking page") from error
        return render(
            request,
            "accounts/ranking.html",
            {"board": board, "refresh_minutes": BOARD_CACHE_MINUTES},
        )
