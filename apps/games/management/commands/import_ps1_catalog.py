"""Imports the PlayStation titles of a Redump DAT as games without a set, so players can ask
for one. Idempotent: a title already on the site is left as it is.

The DAT (Logiqx XML) is downloaded from http://redump.org/datfile/psx/ by whoever runs this;
it is not kept in the repository.
"""

import re
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.games.models import Console, Game

# RetroAchievements' console id, as in the `consoles` fixture.
PLAYSTATION_RA_ID = 12
# Redump files demos, betas, applications and the like under other categories.
GAMES_CATEGORY = "Games"
# Redump's tags: region, language, revision, disc and edition in parentheses, dump notes in
# brackets.
TAG = re.compile(r"\s*(\([^)]*\)|\[[^\]]*\])")
TITLE_MAX_CHARS = Game._meta.get_field("title").max_length


def catalog_title(dat_name):
    """`dat_name` without its tags: "Crash Bandicoot (USA) (Rev 1)" is "Crash Bandicoot"."""
    return TAG.sub("", dat_name).strip()


def dat_titles(path):
    """The distinct titles of the DAT's games, by case-insensitive title; raises `CommandError`
    on a file that is not a Logiqx DAT."""
    try:
        root = ElementTree.parse(path).getroot()
    except (OSError, ElementTree.ParseError) as error:
        raise CommandError(f"Cannot read the DAT {path}: {error}") from error
    if root.tag != "datafile":
        raise CommandError(f"{path} is not a Logiqx DAT: its root is <{root.tag}>")
    else:
        titles = {}
        for game in root.iter("game"):
            title = catalog_title(game.get("name", ""))
            if game.findtext("category") != GAMES_CATEGORY:
                pass  # Not a retail game.
            elif not title or len(title) > TITLE_MAX_CHARS:
                pass  # Nothing left once untagged, or longer than a game title holds.
            else:
                titles.setdefault(title.casefold(), title)
        return titles


class Command(BaseCommand):
    help = "Imports the PlayStation titles of a Redump DAT as games without a set."

    def add_arguments(self, parser):
        parser.add_argument("dat", type=Path, help="Redump's PlayStation DAT (Logiqx XML).")

    def handle(self, *args, dat, **options):
        try:
            playstation = Console.objects.get(ra_id=PLAYSTATION_RA_ID)
        except Console.DoesNotExist as error:
            raise CommandError("No PlayStation console: run `loaddata consoles` first.") from error
        titles = dat_titles(dat)
        known = {
            title.casefold()
            for title in Game.objects.core()
            .filter(console=playstation)
            .values_list("title", flat=True)
        }
        missing = [title for key, title in sorted(titles.items()) if key not in known]
        with transaction.atomic():
            Game.objects.bulk_create(Game(title=title, console=playstation) for title in missing)
        self.stdout.write(
            f"{len(titles)} titles in the DAT: {len(missing)} added, "
            f"{len(titles) - len(missing)} already on the site."
        )
