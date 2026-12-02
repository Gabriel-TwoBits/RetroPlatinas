from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.translation import gettext
from django.views.decorators.http import require_http_methods

from apps.developers.forms import DeveloperApplicationForm
from apps.developers.models import DeveloperApplication
from apps.developers.review import apply, latest_application


def _may_apply(user, latest):
    """A developer has the role already, and one application at a time awaits review."""
    if user.is_developer:
        return False
    elif latest is not None and latest.status == DeveloperApplication.Status.PENDING:
        return False
    else:
        return True


@login_required
@require_http_methods(["GET", "POST"])
def developer_apply(request):
    latest = latest_application(request.user)
    may_apply = _may_apply(request.user, latest)
    form = DeveloperApplicationForm(request.POST or None)
    if request.method == "POST" and may_apply and form.is_valid():
        apply(request.user, form.cleaned_data["message"])
        messages.success(request, gettext("Your application was sent. Staff will review it."))
        return redirect("developer_apply")
    else:
        context = {"latest": latest, "may_apply": may_apply, "form": form}
        return render(request, "developers/apply.html", context)
