"""The documentation pages under /docs/, in navigation order."""

from collections.abc import Callable
from dataclasses import dataclass, field

from django.utils.translation import gettext_lazy as _

from apps.achievements.models import Achievement
from apps.core.setup_scripts import server_url
from apps.games.models import GameHash

GETTING_STARTED = "getting-started"


def _no_extra_context(request):
    return {}


def _getting_started_context(request):
    return {"server_url": server_url(request)}


def _statuses_context(request):
    # Unsaved achievements, one per status, so the page shows the site's own status chips.
    samples = {status: Achievement(status=status) for status, _label in Achievement.STATUS_CHOICES}
    return {"status_samples": samples}


def _faq_context(request):
    discs = GameHash.objects.select_related("game__console").order_by("game__title", "label")
    return {"supported_discs": discs}


@dataclass(frozen=True)
class DocPage:
    slug: str
    title: str
    summary: str
    extra_context: Callable[..., dict] = field(default=_no_extra_context)

    @property
    def template(self):
        return f"docs/{self.slug}.html"


DOC_PAGES = (
    DocPage(
        "why-retroplatinas",
        _("Why RetroPlatinas exists"),
        _("Not to replace RetroAchievements, but to try a different way of designing sets."),
    ),
    DocPage(
        GETTING_STARTED,
        _("How to start playing"),
        _("Create an account, point DuckStation at this site, log in and play the core set."),
        _getting_started_context,
    ),
    DocPage(
        "creating-achievements",
        _("Creating achievements"),
        _(
            "Choose the set an achievement belongs in, write its condition, test it unofficial "
            "and make it official."
        ),
    ),
    DocPage(
        "statuses-and-contributing",
        _("Statuses, sets and contributing"),
        _(
            "What official and unofficial mean, how a core set and its subsets fit together, "
            "and how code notes help."
        ),
        _statuses_context,
    ),
    DocPage(
        "leaderboards-and-rich-presence",
        _("Leaderboards and rich presence"),
        _("How scores and times are ranked, and what the playing-now line shows."),
    ),
    DocPage(
        "faq",
        _("Frequently asked questions"),
        _(
            "Supported discs, subsets and the platinum, achievements that did not unlock, "
            "hardcore and softcore."
        ),
        _faq_context,
    ),
)
DOC_PAGES_BY_SLUG = {page.slug: page for page in DOC_PAGES}
