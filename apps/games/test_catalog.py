from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.games.management.commands.import_catalog import catalog_title, is_retail_game
from apps.games.models import SET_TYPE_BONUS, Console, Game

DAT = """<?xml version="1.0"?>
<!DOCTYPE datafile PUBLIC "-//Logiqx//DTD ROM Management Datafile//EN"
  "http://www.logiqx.com/Dats/datafile.dtd">
<datafile>
  <header><name>Sony - PlayStation</name></header>
  <game name="Crash Bandicoot (USA)"><category>Games</category></game>
  <game name="Crash Bandicoot (Europe, Australia)"><category>Games</category></game>
  <game name="Final Fantasy VII (USA) (Disc 1)"><category>Games</category></game>
  <game name="Final Fantasy VII (USA) (Disc 2)"><category>Games</category></game>
  <game name="Spyro the Dragon (USA) (Demo)"><category>Demos</category></game>
  <game name="Ape Escape (Japan) (Rev 1) [b]"><category>Games</category></game>
</datafile>
"""
# What the DAT above imports: one game per title, no demos.
DAT_TITLES = ["Ape Escape", "Crash Bandicoot", "Final Fantasy VII"]
# No-Intro's DATs have no categories: the tags mark what is not a retail game.
NO_INTRO_DAT = """<?xml version="1.0"?>
<datafile>
  <header><name>Nintendo - Super Nintendo Entertainment System</name></header>
  <game name="Donkey Kong Country (USA)"><description>Donkey Kong Country (USA)</description></game>
  <game name="Donkey Kong Country (USA) (Rev 2)"><description>DKC</description></game>
  <game name="Super Donkey Kong (Japan)"><description>Super Donkey Kong (Japan)</description></game>
  <game name="Donkey Kong Country (USA) (Beta)"><description>Beta</description></game>
  <game name="Super Mario World (USA) (Kiosk Demo)"><description>Kiosk</description></game>
  <game name="[BIOS] Nintendo Super System (USA)"><description>BIOS</description></game>
</datafile>
"""
NO_INTRO_TITLES = ["Donkey Kong Country", "Super Donkey Kong"]
PLAYSTATION_RA_ID = 12
SNES_RA_ID = 3


@pytest.fixture
def playstation(db):
    return Console.objects.create(ra_id=PLAYSTATION_RA_ID, name="PlayStation", short_name="PS1")


@pytest.fixture
def dat(tmp_path):
    path = tmp_path / "psx.dat"
    path.write_text(DAT)
    return path


def _import(path, console="PS1"):
    out = StringIO()
    call_command("import_catalog", console, str(path), stdout=out)
    return out.getvalue()


@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("Crash Bandicoot (USA)", "Crash Bandicoot"),
        ("Final Fantasy VII (USA) (Disc 1)", "Final Fantasy VII"),
        ("Ape Escape (Japan) (Rev 1) [b]", "Ape Escape"),
        ("Legend of Dragoon, The (USA) (Disc 1)", "Legend of Dragoon, The"),
    ],
)
def test_the_title_drops_every_tag(name, title):
    assert catalog_title(name) == title


def test_one_game_per_title_and_no_demos(playstation, dat):
    _import(dat)

    titles = list(Game.objects.filter(console=playstation).values_list("title", flat=True))
    assert titles == DAT_TITLES


def test_a_game_already_on_the_site_is_reused(playstation, dat):
    crash = Game.objects.create(title="CRASH BANDICOOT", console=playstation)

    output = _import(dat)

    assert Game.objects.filter(title__iexact="Crash Bandicoot").get() == crash
    assert "2 added, 1 already on the site" in output


def test_a_subset_of_the_same_name_does_not_count_as_the_game(playstation, dat):
    core = Game.objects.create(title="Ape Escape Bonus", console=playstation)
    Game.objects.create(
        title="Ape Escape",
        console=playstation,
        parent_game=core,
        set_type=SET_TYPE_BONUS,
        set_title="Bonus",
    )

    _import(dat)

    assert Game.objects.core().filter(title="Ape Escape").exists()


def test_importing_twice_adds_nothing(playstation, dat):
    _import(dat)

    output = _import(dat)

    assert Game.objects.count() == len(DAT_TITLES)
    assert "0 added" in output


def test_a_file_that_is_not_a_dat_is_refused(playstation, tmp_path):
    path = tmp_path / "notes.xml"
    path.write_text("<notes/>")

    with pytest.raises(CommandError, match="not a Logiqx DAT"):
        _import(path)


def test_a_missing_file_is_refused(playstation, tmp_path):
    with pytest.raises(CommandError, match="Cannot read"):
        _import(tmp_path / "missing.dat")


def test_the_console_must_exist(db, dat):
    with pytest.raises(CommandError, match="loaddata consoles"):
        _import(dat)


@pytest.mark.parametrize(
    ("name", "category", "retail"),
    [
        ("Crash Bandicoot (USA)", "Games", True),
        ("Spyro the Dragon (USA) (Demo)", "Demos", False),
        ("Donkey Kong Country (USA) (Rev 2)", None, True),
        ("Donkey Kong Country (USA) (Beta)", None, False),
        ("Star Fox (USA) (Proto 2)", None, False),
        ("Super Mario World (USA) (Kiosk Demo)", None, False),
        ("[BIOS] Nintendo Super System (USA)", None, False),
    ],
)
def test_only_retail_games_are_imported(name, category, retail):
    assert is_retail_game(name, category) is retail


def test_a_no_intro_dat_imports_its_retail_games_on_their_console(playstation, tmp_path):
    snes = Console.objects.create(ra_id=SNES_RA_ID, name="Super Nintendo", short_name="SNES")
    path = tmp_path / "snes.dat"
    path.write_text(NO_INTRO_DAT)

    output = _import(path, console="snes")

    titles = list(Game.objects.filter(console=snes).values_list("title", flat=True))
    assert titles == NO_INTRO_TITLES
    assert not Game.objects.filter(console=playstation).exists()
    assert "2 added" in output
