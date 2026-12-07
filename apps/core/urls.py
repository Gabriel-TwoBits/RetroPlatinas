from django.urls import path

from apps.core import views
from apps.core.docs import GETTING_STARTED

urlpatterns = [
    path("", views.home, name="home"),
    path("health/", views.health, name="health"),
    path("feed/", views.feed, name="feed"),
    path("feed/list/", views.feed_list, name="feed_list"),
    path("privacy/", views.privacy, name="privacy"),
    path("terms/", views.terms, name="terms"),
    path("docs/", views.docs_index, name="docs"),
    # Named on its own: the home, the feed and the profile link the guide.
    path(
        f"docs/{GETTING_STARTED}/",
        views.docs_page,
        {"slug": GETTING_STARTED},
        name="getting_started",
    ),
    path(
        "docs/duckstation-setup.<str:kind>",
        views.duckstation_setup,
        name="duckstation_setup",
    ),
    path(
        "docs/retroarch-setup.<str:kind>",
        views.retroarch_setup,
        name="retroarch_setup",
    ),
    path("docs/<slug:slug>/", views.docs_page, name="docs_page"),
]
