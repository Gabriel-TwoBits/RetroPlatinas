import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.achievements.management.commands.seed_dkc1_code_notes import load_code_notes
from apps.achievements.management.dkc1 import (
    GAME_TITLE,
    SNES_RA_ID,
    USA_REV2_LABEL,
    USA_REV2_MD5,
)
from apps.achievements.models import CodeNote
from apps.games.models import Console, Game, GameHash

CODE_NOTE_COUNT = 134
JUNGLE_HIJINXS_PROGRESS = "0x599"


def test_the_memory_map_holds_every_ra_note_with_the_level_corrections():
    notes = dict(load_code_notes())

    assert len(notes) == CODE_NOTE_COUNT
    assert notes["0x57f"] == "KONG letters flag"
    assert "bit 0 cleared" in notes[JUNGLE_HIJINXS_PROGRESS]
    assert "player inputs\nb0 = right" in notes["0x501"]


@pytest.mark.django_db
def test_the_seed_attaches_the_notes_and_the_rev2_hash_to_the_catalog_game():
    snes = Console.objects.create(ra_id=SNES_RA_ID, name="Super Nintendo", short_name="SNES")
    catalog_game = Game.objects.create(title=GAME_TITLE, console=snes)

    call_command("seed_dkc1_code_notes", verbosity=0)
    call_command("seed_dkc1_code_notes", verbosity=0)

    rom_hash = GameHash.objects.get(md5=USA_REV2_MD5)
    assert rom_hash.game == catalog_game
    assert rom_hash.label == USA_REV2_LABEL
    assert CodeNote.objects.filter(game=catalog_game).count() == CODE_NOTE_COUNT
    assert Game.objects.filter(title=GAME_TITLE).count() == 1


@pytest.mark.django_db
def test_the_seed_refuses_a_hash_that_belongs_to_another_game():
    snes = Console.objects.create(ra_id=SNES_RA_ID, name="Super Nintendo", short_name="SNES")
    other = Game.objects.create(title="Super Donkey Kong", console=snes)
    GameHash.objects.create(md5=USA_REV2_MD5, game=other, label="wrong")

    with pytest.raises(CommandError, match="belongs to game"):
        call_command("seed_dkc1_code_notes", verbosity=0)

    assert not CodeNote.objects.exists()
    assert not Game.objects.filter(title=GAME_TITLE).exists()
