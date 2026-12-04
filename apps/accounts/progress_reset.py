"""Resetting progress: a player deletes their unlocks of one achievement or of one whole set,
hardcore and softcore alike, and their points are recounted. Leaderboard entries and play records
stay."""

from django import forms
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from apps.achievements.models import Achievement
from apps.achievements.scoring import points_recounted
from apps.games.models import site_set_order


def _set_order(game):
    """A set's place among the choices: by its core game's title, the core set before its
    subsets."""
    core = game.core_game
    return (core.title.casefold(), core.pk, site_set_order(game))


def _set_label(game):
    core = game.core_game
    label = f"{core.title} ({game.console.short_name})"
    if game.is_subset:
        subset = gettext("%(name)s subset") % {"name": game.set_title}
        return f"{label} · {subset}"
    else:
        return label


def _unlocked_sets(user):
    """`{set: [its achievements user unlocked, in id order]}`, the sets in choice order."""
    achievements = (
        Achievement.objects.filter(userunlock__user=user)
        .distinct()
        .select_related("game__parent_game", "game__console")
        .order_by("id")
    )
    sets = {}
    for achievement in achievements:
        sets.setdefault(achievement.game, []).append(achievement)
    return {game: sets[game] for game in sorted(sets, key=_set_order)}


class ResetProgressForm(forms.Form):
    """What to reset: a `game` (a set) the player unlocked in, and in it one `achievement`, or
    none for the whole set."""

    game = forms.TypedChoiceField(label=_("Game"), coerce=int)
    achievement = forms.TypedChoiceField(
        label=_("Achievement"), coerce=int, required=False, empty_value=None
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.sets = _unlocked_sets(user)
        self.fields["game"].choices = [
            ("", _("Choose a game")),
            *[(game.pk, _set_label(game)) for game in self.sets],
        ]
        self.fields["achievement"].choices = [
            ("", _("All achievements (whole set)")),
            *self._achievement_choices(self._submitted_set()),
        ]

    def _achievement_choices(self, game):
        """The unlocked achievements of `game`, or none before a set is chosen."""
        if game is None:
            return []
        else:
            return [(achievement.pk, achievement.display_title) for achievement in self.sets[game]]

    def _submitted_set(self):
        """The player's set the raw data names, `None` for none; it limits the second select's
        choices, before validation."""
        by_pk = {str(game.pk): game for game in self.sets}
        return by_pk.get(self.data.get(self.add_prefix("game"), ""))

    def chosen_set(self):
        """The validated set, `None` before a valid one is chosen."""
        if self.is_bound and self.is_valid():
            return self.cleaned_data["game"]
        else:
            return None

    def clean_game(self):
        # The choices hold only the player's sets, so the pk names one of them.
        pk = self.cleaned_data["game"]
        return next(game for game in self.sets if game.pk == pk)

    def clean(self):
        cleaned_data = super().clean()
        game = cleaned_data.get("game")
        pk = cleaned_data.get("achievement")
        if game is None or pk is None:
            cleaned_data["achievement"] = None
        else:
            # The choices hold only the chosen set's unlocked achievements.
            cleaned_data["achievement"] = next(
                achievement for achievement in self.sets[game] if achievement.pk == pk
            )
        return cleaned_data

    def unlocks(self):
        """The unlocks the reset deletes, in both modes."""
        achievement = self.cleaned_data["achievement"]
        if achievement is not None:
            return self.user.unlocks.filter(achievement=achievement)
        else:
            return self.user.unlocks.filter(achievement__game=self.cleaned_data["game"])

    def achievement_count(self):
        return self.unlocks().values("achievement").distinct().count()

    def reset(self):
        unlocks = self.unlocks()
        with points_recounted(unlocks):
            unlocks.delete()
