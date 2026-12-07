"""Imports a console's titles from a DAT as games without a set, so players can ask for one.
Idempotent: a title already on the site is left as it is.

The DAT (Logiqx XML) is downloaded by whoever runs this and is not kept in the repository:
Redump's for disc consoles (http://redump.org/datfile/psx/ for the PlayStation), No-Intro's
DAT-o-MATIC for cartridge ones (https://datomatic.no-intro.org/, the Super Nintendo).
"""

import re
import xml.etree.ElementTree as ElementTree
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.games.models import Console, Game

# Redump files demos, betas, applications and the like under other categories; a DAT without
# categories (No-Intro's) marks them with the tags below instead.
GAMES_CATEGORY = "Games"
# Redump's and No-Intro's tags: region, language, revision and disc or status in parentheses,
# dump notes and No-Intro's [BIOS] in brackets.
TAG = re.compile(r"\s*(\([^)]*\)|\[[^\]]*\])")
# A tag whose first word is one of these marks a dump that is not a retail game.
NOT_A_GAME_TAGS = frozenset(
    {"beta", "proto", "demo", "sample", "kiosk", "program", "pirate", "bios"}
)
TITLE_MAX_CHARS = Game._meta.get_field("title").max_length


def catalog_title(dat_name):
    """`dat_name` without its tags: "Crash Bandicoot (USA) (Rev 1)" is "Crash Bandicoot"."""
    return TAG.sub("", dat_name).strip()


def is_retail_game(dat_name, category):
    """Whether the DAT entry is a retail game: in the *Games* category when the DAT has
    categories, and never tagged as a beta, prototype, demo, BIOS or the like."""
    tag_words = {tag.strip("()[]").split(" ")[0].casefold() for tag in TAG.findall(dat_name)}
    if category is not None and category != GAMES_CATEGORY:
        return False
    else:
        return tag_words.isdisjoint(NOT_A_GAME_TAGS)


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
            name = game.get("name", "")
            title = catalog_title(name)
            if not is_retail_game(name, game.findtext("category")):
                pass  # A demo, beta, application, BIOS and the like.
            elif not title or len(title) > TITLE_MAX_CHARS:
                pass  # Nothing left once untagged, or longer than a game title holds.
            else:
                titles.setdefault(title.casefold(), title)
        return titles


def _console(short_name):
    try:
        return Console.objects.get(short_name__iexact=short_name)
    except Console.DoesNotExist as error:
        raise CommandError(
            f"No console {short_name!r}: use a short name from the `consoles` fixture (PS1, "
            "SNES…) after `loaddata consoles`."
        ) from error
    except Console.MultipleObjectsReturned as error:
        raise CommandError(f"More than one console is called {short_name!r}.") from error


class Command(BaseCommand):
    help = "Imports a console's titles from a Redump or No-Intro DAT as games without a set."

    def add_arguments(self, parser):
        parser.add_argument("console", help="The console's short name, such as PS1 or SNES.")
        parser.add_argument("dat", type=Path, help="The console's DAT (Logiqx XML).")

    def handle(self, *args, console, dat, **options):
        target = _console(console)
        titles = dat_titles(dat)
        known = {
            title.casefold()
            for title in Game.objects.core().filter(console=target).values_list("title", flat=True)
        }
        missing = [title for key, title in sorted(titles.items()) if key not in known]
        with transaction.atomic():
            Game.objects.bulk_create(Game(title=title, console=target) for title in missing)
        self.stdout.write(
            f"{len(titles)} titles in the DAT: {len(missing)} added, "
            f"{len(titles) - len(missing)} already on the site."
        )
