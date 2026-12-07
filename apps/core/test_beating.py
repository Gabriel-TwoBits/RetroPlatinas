import pytest

from apps.achievements.models import Achievement
from apps.core.stats import beating_progress

PROGRESSION = Achievement.TYPE_PROGRESSION
WIN = Achievement.TYPE_WIN_CONDITION
STANDARD = Achievement.TYPE_NONE
MISSABLE = Achievement.TYPE_MISSABLE


@pytest.mark.parametrize(
    ("types", "unlocked", "beaten"),
    [
        ([PROGRESSION, PROGRESSION, WIN], {0, 1, 2}, True),
        ([PROGRESSION, PROGRESSION, WIN], {0, 2}, False),
        ([PROGRESSION, PROGRESSION, WIN], {0, 1}, False),
        # Several win conditions are alternative endings: any one beats the game.
        ([PROGRESSION, WIN, WIN], {0, 2}, True),
        ([WIN, WIN], {1}, True),
        ([PROGRESSION, PROGRESSION], {0, 1}, True),
        # Standard and missable achievements never stand in the way.
        ([PROGRESSION, WIN, STANDARD, MISSABLE], {0, 1}, True),
        ([STANDARD, MISSABLE], {0, 1}, False),
        ([], set(), False),
    ],
)
def test_beaten_is_every_progression_and_any_win_condition(types, unlocked, beaten):
    achievements = list(enumerate(types))

    assert beating_progress(achievements, unlocked).beaten is beaten


def test_the_counts_cover_each_beating_type():
    achievements = list(enumerate([PROGRESSION, PROGRESSION, WIN, WIN, STANDARD]))

    progress = beating_progress(achievements, {0, 3, 4})

    assert (
        progress.progression,
        progress.progression_unlocked,
        progress.win_conditions,
        progress.win_conditions_unlocked,
    ) == (2, 1, 2, 1)
