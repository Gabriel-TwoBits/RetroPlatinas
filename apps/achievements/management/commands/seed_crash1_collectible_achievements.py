from django.core.management.base import BaseCommand
from django.db import transaction

from apps.achievements.management.commands.seed_crash1_level_achievements import (
    GAME_STATE_ADDRESS,
    GAME_STATE_LEVEL_WON,
    LEVEL_ACHIEVEMENTS,
    LEVEL_ID_ADDRESS,
    STAGE_CLEAR_LEVEL_ID,
    TITLE_LEVEL_ID,
    rcheevos_hex,
)
from apps.achievements.management.commands.seed_crash1_rich_presence import (
    DEMO_PLAYBACK_ADDRESS,
    LEVEL_SETTLED,
    PLAYER_LOADED,
    PLAYER_POINTER_ADDRESS,
)
from apps.achievements.management.crash1 import (
    BONUS_SET_TITLE,
    seed_crash1_bonus_subset,
    seed_crash1_game,
    upsert_achievements,
)
from apps.achievements.models import Achievement

# c1 `game_state >> 8`: 1 while a stage (or a boss fight, a bonus round, an attract demo) plays;
# 5 (`GAME_STATE_NEW_GEM`) from the frame a stage is cleared, gem or not, for about 90 frames.
GAME_STATE_PLAYING = 1
GAME_STATE_STAGE_CLEARED = 5
NO_DEMO = 0  # c1 `pbak_state`: no attract demo picked or playing

# The player object's 24.8 counters, read at their integer byte: Wumpa (+0x160) wraps from 99
# back past 0 and the game adds an extra life; lives (+0x164) are capped at 99.
PLAYER_FRUIT = "0xH161"
PLAYER_LIVES = "0xH165"
MAX_LIVES = 99
# The Aku Aku object (shield level 24.8 at +0x188): one level per mask, the third turns Crash
# invincible for a while.
AKU_POINTER_ADDRESS = "0xW618cc"
AKU_LEVEL = "0xH189"
AKU_INVINCIBLE_LEVEL = 3
# c1 `fruit_count`: the Wumpa count committed when a stage is left (cleared or quit) and handed
# to the player object when the next one starts.
COMMITTED_FRUIT_ADDRESS = "0xH618f5"
NO_WUMPA_STAGE = "N. Sanity Beach"

WUMPA_POINTS = 3
AKU_POINTS = 2
CHALLENGE_POINTS = 10

# Three Tawna or Brio tokens in a stage open its bonus round, a level of its own. Winning it turns
# the game state from playing to won on that level; a fall leaves for the stage still playing
# (measured on hand-played Jungle Rollers and Rolling Stones rounds). Tawna rounds load one of
# two levels (c1 `LID_BONUSTAWNA1`, `LID_BONUSTAWNA2`), Brio's one (`LID_BONUSBRIO`).
TAWNA_ROUND_LEVEL_IDS = (0x24, 0x33)
BRIO_ROUND_LEVEL_IDS = (0x25,)
TAWNA_ROUND_POINTS = 5
BRIO_ROUND_POINTS = 10

WUMPA_TITLE = "Fruit Into Life"
AKU_TITLE = "Mask Stack"
LIVES_TITLE = "Bandicoot Reserve"
NO_WUMPA_TITLE = "Beach Diet"
TAWNA_ROUND_TITLE = "Heart of the Bonus"
BRIO_ROUND_TITLE = "Beaker Bounce"
# Beyond the game's own 100% (bonus-round boxes count for no gem): the opt-in bonus subset holds
# these, core the rest.
BONUS_SUBSET_TITLES = (NO_WUMPA_TITLE, LIVES_TITLE, TAWNA_ROUND_TITLE, BRIO_ROUND_TITLE)


def player_value(offset):
    """A byte of the player object; AddAddress applies the pointer to both sides of a compare."""
    return f"I:{PLAYER_POINTER_ADDRESS}_{offset}"


def aku_value(offset):
    return f"I:{AKU_POINTER_ADDRESS}_{offset}"


def in_play():
    """The player is in control of a stage (not a demo, the title or map, nor Stage Clear), the
    player object has not moved since the previous frame, and the level has held 60 frames.

    Objects hold leftovers of the previous level for a few frames after a level loads, so the
    settle keeps a load from passing for a change of a counter.
    """
    return "_".join(
        [
            f"{GAME_STATE_ADDRESS}={GAME_STATE_PLAYING}",
            f"{DEMO_PLAYBACK_ADDRESS}={NO_DEMO}",
            f"{LEVEL_ID_ADDRESS}!={rcheevos_hex(TITLE_LEVEL_ID)}",
            f"{LEVEL_ID_ADDRESS}!={rcheevos_hex(STAGE_CLEAR_LEVEL_ID)}",
            PLAYER_LOADED,
            f"{PLAYER_POINTER_ADDRESS}=d{PLAYER_POINTER_ADDRESS}",
            LEVEL_SETTLED,
        ]
    )


def build_wumpa_mem_addr():
    """Fires on the frame the player's Wumpa count goes down: it passed 100 and wrapped."""
    return f"{in_play()}_{player_value(PLAYER_FRUIT)}<d{PLAYER_FRUIT}"


def build_lives_mem_addr():
    """Fires on the frame the player's lives rise to the cap.

    TRADEOFF: a 99th life landing after the end of a stage closes `in_play()` is missed until a
    life is lost and earned back; the committed lives (`0x618ed`) could cover it, once measured.
    """
    return (
        f"{in_play()}_"
        f"{player_value(PLAYER_LIVES)}={MAX_LIVES}_"
        f"{player_value(f'd{PLAYER_LIVES}')}<{MAX_LIVES}"
    )


def build_aku_mem_addr():
    """Fires on the frame Aku Aku reaches three masks, from any fewer: two masks can land on one
    game tick."""
    return (
        f"{in_play()}_"
        f"{AKU_POINTER_ADDRESS}=d{AKU_POINTER_ADDRESS}_"
        f"{aku_value(AKU_LEVEL)}={AKU_INVINCIBLE_LEVEL}_"
        f"{aku_value(f'd{AKU_LEVEL}')}<{AKU_INVINCIBLE_LEVEL}"
    )


def build_no_wumpa_mem_addr(level_id):
    """Fires on the frame this stage is cleared while the committed Wumpa count stays as it was
    when the stage started: the clear commits the player's count on that very frame. The clear
    leads to Stage Clear (alt 1), or straight to the map after a death past a checkpoint (alt 2).

    TRADEOFF: exactly 100 Wumpa collected in the run also commits an unchanged count; telling it
    apart needs the lives, which a death changes on the same run.
    """
    core = "_".join(
        [
            f"{DEMO_PLAYBACK_ADDRESS}={NO_DEMO}",
            f"{LEVEL_ID_ADDRESS}={rcheevos_hex(level_id)}",
            f"d{GAME_STATE_ADDRESS}={GAME_STATE_PLAYING}",
            f"{COMMITTED_FRUIT_ADDRESS}=d{COMMITTED_FRUIT_ADDRESS}",
        ]
    )
    return (
        f"{core}"
        f"S{GAME_STATE_ADDRESS}={GAME_STATE_STAGE_CLEARED}"
        f"S{GAME_STATE_ADDRESS}={GAME_STATE_LEVEL_WON}"
    )


def build_bonus_round_mem_addr(level_ids):
    """Fires on the frame a bonus round on one of `level_ids` is won; each level is an alt group,
    held on the previous frame too, so a level load or a state load cannot fire it."""
    won = f"d{GAME_STATE_ADDRESS}={GAME_STATE_PLAYING}_{GAME_STATE_ADDRESS}={GAME_STATE_LEVEL_WON}"
    rounds = [
        f"d{LEVEL_ID_ADDRESS}={rcheevos_hex(level_id)}_{LEVEL_ID_ADDRESS}={rcheevos_hex(level_id)}"
        for level_id in level_ids
    ]
    return "S".join([won, *rounds])


def collectible_achievements():
    """`(title, description, mem_addr, points, type)` of every collectible achievement."""
    no_wumpa_level_id = dict(LEVEL_ACHIEVEMENTS)[NO_WUMPA_STAGE]
    return [
        (
            WUMPA_TITLE,
            "Gather 100 Wumpa fruit and watch them turn into an extra life.",
            build_wumpa_mem_addr(),
            WUMPA_POINTS,
            Achievement.TYPE_NONE,
        ),
        (
            AKU_TITLE,
            "Hold three Aku Aku masks at once and become invincible.",
            build_aku_mem_addr(),
            AKU_POINTS,
            Achievement.TYPE_NONE,
        ),
        (
            LIVES_TITLE,
            f"Stock up {MAX_LIVES} lives, the most the game can hold.",
            build_lives_mem_addr(),
            CHALLENGE_POINTS,
            Achievement.TYPE_NONE,
        ),
        (
            NO_WUMPA_TITLE,
            f"Finish {NO_WUMPA_STAGE} without picking up a single Wumpa fruit.",
            build_no_wumpa_mem_addr(no_wumpa_level_id),
            CHALLENGE_POINTS,
            Achievement.TYPE_NONE,
        ),
        (
            TAWNA_ROUND_TITLE,
            "Collect three Tawna tokens in a stage and win the bonus round they open.",
            build_bonus_round_mem_addr(TAWNA_ROUND_LEVEL_IDS),
            TAWNA_ROUND_POINTS,
            Achievement.TYPE_NONE,
        ),
        (
            BRIO_ROUND_TITLE,
            "Collect three Nitrus Brio tokens in a stage and win the bonus round they open.",
            build_bonus_round_mem_addr(BRIO_ROUND_LEVEL_IDS),
            BRIO_ROUND_POINTS,
            Achievement.TYPE_NONE,
        ),
    ]


def split_by_set(rows):
    """`(core_rows, bonus_rows)` of collectible achievement rows, by `BONUS_SUBSET_TITLES`."""
    core_rows, bonus_rows = [], []
    for row in rows:
        title, *_ = row
        if title in BONUS_SUBSET_TITLES:
            bonus_rows.append(row)
        else:
            core_rows.append(row)
    return core_rows, bonus_rows


class Command(BaseCommand):
    help = (
        "Seed the Crash Bandicoot 1 Wumpa, lives, Aku Aku and bonus round achievements and the "
        "bonus subset the lives, no-Wumpa and bonus round ones belong to (idempotent); existing "
        "rows, matched by title in the core set or the bonus subset, move to their set and get "
        "the current condition, description, type and pt-BR text."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        core, author = seed_crash1_game()
        bonus = seed_crash1_bonus_subset(core)
        rows = collectible_achievements()
        core_rows, bonus_rows = split_by_set(rows)
        core_created, core_updated = upsert_achievements(core, author, core_rows)
        bonus_created, bonus_updated = upsert_achievements(bonus, author, bonus_rows)
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(rows)} collectible achievements, {len(bonus_rows)} in the "
                f"{BONUS_SET_TITLE} subset: {core_created + bonus_created} created, "
                f"{core_updated + bonus_updated} updated."
            )
        )
