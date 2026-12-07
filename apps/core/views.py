from datetime import date
from http import HTTPStatus

from django.conf import settings
from django.core.cache import cache
from django.db import DatabaseError, connection
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import render
from django.utils.translation import gettext
from django.views.decorators.http import require_safe
from redis import RedisError

from . import duckstation, retroarch
from .docs import DOC_PAGES, DOC_PAGES_BY_SLUG
from .feed import (
    FEED_UNLOCKS_SHOWN,
    FILTER_ALL,
    FILTER_FRIENDS,
    FILTERS,
    POLL_SECONDS,
    VALID_FILTERS,
    feed_rows,
)
from .home import home_context
from .htmx import login_redirect

# The dates the privacy policy and the terms of use last changed in substance.
PRIVACY_UPDATED = date(2026, 12, 7)
TERMS_UPDATED = date(2026, 12, 2)

HEALTH_PROBE_KEY = "core:health-probe"


@require_safe
def health(request):
    """For the container's health check: up only while the database and the cache answer."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        cache.get(HEALTH_PROBE_KEY)
    except (DatabaseError, RedisError):
        return HttpResponse(
            "unavailable", content_type="text/plain", status=HTTPStatus.SERVICE_UNAVAILABLE
        )
    else:
        return HttpResponse("ok", content_type="text/plain")


@require_safe
def privacy(request):
    context = {
        "page_title": gettext("Privacy policy"),
        "contact_email": settings.PRIVACY_CONTACT_EMAIL,
        "updated": PRIVACY_UPDATED,
    }
    return render(request, "legal/privacy.html", context)


@require_safe
def terms(request):
    context = {
        "page_title": gettext("Terms of use"),
        "contact_email": settings.PRIVACY_CONTACT_EMAIL,
        "updated": TERMS_UPDATED,
    }
    return render(request, "legal/terms.html", context)


def home(request):
    return render(request, "home.html", home_context())


def _render_feed(request, template):
    """The feed or its list fragment under the `filter` parameter; the friends feed needs a
    session."""
    feed_filter = request.GET.get("filter", FILTER_ALL)
    if feed_filter not in VALID_FILTERS:
        return HttpResponseBadRequest(gettext("Unknown feed filter"))
    elif feed_filter == FILTER_FRIENDS and not request.user.is_authenticated:
        return login_redirect(request)
    else:
        context = {
            "rows": feed_rows(feed_filter, request.user),
            "feed_filter": feed_filter,
            "filters": FILTERS,
            "shown": FEED_UNLOCKS_SHOWN,
            "poll_seconds": POLL_SECONDS,
        }
        return render(request, template, context)


@require_safe
def feed(request):
    return _render_feed(request, "feed/feed.html")


@require_safe
def feed_list(request):
    return _render_feed(request, "feed/partials/feed-list.html")


@require_safe
def docs_index(request):
    return render(request, "docs/index.html", {"doc_pages": DOC_PAGES})


@require_safe
def duckstation_setup(request, kind):
    return duckstation.setup_script_response(request, kind)


@require_safe
def retroarch_setup(request, kind):
    return retroarch.setup_script_response(request, kind)


@require_safe
def docs_page(request, slug):
    page = DOC_PAGES_BY_SLUG.get(slug)
    if page is None:
        raise Http404("Unknown documentation page")
    else:
        context = {"doc_pages": DOC_PAGES, "doc_page": page, **page.extra_context(request)}
        return render(request, page.template, context)
