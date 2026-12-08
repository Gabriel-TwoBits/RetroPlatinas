"""The rows every Donkey Kong Country seed command attaches its data to."""

from django.contrib.auth import get_user_model
from django.core.management.base import CommandError
from django.db import transaction

from apps.games.models import Console, Game, GameHash

GAME_TITLE = "Donkey Kong Country"
SNES_RA_ID = 3
IMPORT_AUTHOR = "ra-import"
# rcheevos SNES hash of the headerless Rev 2 (v1.2) ROM; RetroAchievements resolves it to game 337.
USA_REV2_MD5 = "2e604bc12fb8f9467765c807c24877fa"
USA_REV2_LABEL = "Donkey Kong Country (USA) (Rev 2)"


@transaction.atomic
def seed_dkc1_game():
    """Get or create the Donkey Kong Country game (the SNES catalog's, when imported), its USA
    Rev 2 hash and the import author.

    Returns `(game, author)`. Raises `CommandError`, creating nothing, when the hash belongs to
    another game: `gameid` would resolve the ROM to a game without the seeded rows.
    """
    console, _ = Console.objects.get_or_create(
        ra_id=SNES_RA_ID, defaults={"name": "Super Nintendo", "short_name": "SNES"}
    )
    game, _ = Game.objects.get_or_create(title=GAME_TITLE, console=console, parent_game=None)
    rom_hash, _ = GameHash.objects.get_or_create(
        md5=USA_REV2_MD5, defaults={"game": game, "label": USA_REV2_LABEL}
    )
    if rom_hash.game_id != game.pk:
        raise CommandError(
            f"GameHash {USA_REV2_MD5} belongs to game {rom_hash.game_id} ({rom_hash.game}), "
            f"not to {GAME_TITLE!r} (game {game.pk})"
        )
    else:
        pass  # the hash is this game's
    author, _ = get_user_model().objects.get_or_create(
        username=IMPORT_AUTHOR, defaults={"is_active": False}
    )
    return game, author
