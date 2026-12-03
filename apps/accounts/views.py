from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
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
    DeleteAccountForm,
    ProfileForm,
    RegistrationForm,
    ResendVerificationForm,
)
from apps.accounts.friends import follow_context, friends_context
from apps.accounts.models import Friendship
from apps.accounts.profile import VALID_TABS, profile_context
from apps.accounts.ranking import BOARD_CACHE_MINUTES, MODE_HARDCORE, VALID_MODES, board_html
from apps.accounts.verification import (
    email_verification_token,
    send_verification_email,
    user_from_uid,
)
from apps.core import htmx

User = get_user_model()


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
    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.email_verified = False
            user.language = _site_language(get_language())
            user.save()
            send_verification_email(request, user)
            return redirect("verify_email_sent")
    else:
        form = RegistrationForm()
    return render(request, "accounts/register.html", {"form": form})


@require_safe
def verify_email_sent(request):
    return render(request, "accounts/verify-email-sent.html")


@require_safe
def verify_email(request, uidb64, token):
    user = user_from_uid(uidb64)
    if user is not None and email_verification_token.check_token(user, token):
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        login(request, user)
        messages.success(request, gettext("Email confirmed. Welcome to RetroPlatinas!"))
        return redirect("/")
    else:
        return render(request, "accounts/verify-email-invalid.html")


@require_http_methods(["GET", "POST"])
def resend_verification(request):
    form = ResendVerificationForm(request.POST or None)
    if form.is_valid():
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
    form = DeleteAccountForm(profile_user, request.POST or None)
    if request.user.pk != profile_user.pk:
        raise PermissionDenied("Only the owner deletes an account.")
    elif form.is_valid():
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
