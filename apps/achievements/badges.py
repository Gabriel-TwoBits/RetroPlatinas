"""A game's badges page: many achievements' badges changed in one go.

Each uploaded file goes to an achievement, named by its row's field or, for the files sent
together, by the file's name (the achievement's id or its title in kebab-case). Accepted files
become badges at once; the achievements are pointed at them only when the uploader confirms.
"""

from dataclasses import dataclass
from pathlib import PurePath

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.achievements.editing import can_edit
from apps.achievements.models import Achievement, Badge, validate_badge_image
from apps.games.models import site_set_order

ROW_FIELD_PREFIX = "badge-"
BULK_FIELD = "files"

REFUSED_NO_MATCH = "no_match"
REFUSED_AMBIGUOUS = "ambiguous"
REFUSED_NOT_ALLOWED = "not_allowed"
REFUSED_DUPLICATE = "duplicate"
REFUSED_INVALID = "invalid"

REFUSAL_MESSAGES = {
    REFUSED_NO_MATCH: _("No achievement of this game has this id or title."),
    REFUSED_AMBIGUOUS: _("Several achievements of this game have this title. Use the id."),
    REFUSED_NOT_ALLOWED: _("Only the achievement's author or staff can change its badge."),
    REFUSED_DUPLICATE: _("Another file already goes to this achievement."),
    REFUSED_INVALID: _("Not a valid badge image."),
}


@dataclass(frozen=True)
class Refusal:
    filename: str
    code: str
    # The validator's own message for an invalid image, else empty.
    detail: str = ""

    @property
    def message(self):
        return REFUSAL_MESSAGES[self.code]


@dataclass(frozen=True)
class Staged:
    achievement: Achievement
    badge: Badge


def game_achievements(sets):
    """Every achievement of `sets`, set by set in site order, each in the emulator's order."""
    order = {set_game.pk: site_set_order(set_game) for set_game in sets}
    achievements = Achievement.objects.filter(game__in=sets).select_related("game")
    return sorted(
        achievements, key=lambda achievement: (order[achievement.game_id], achievement.pk)
    )


def can_change_any(user, sets):
    """Whether `user` may change the badge of at least one achievement of `sets`."""
    if not user.is_authenticated:
        return False
    elif user.is_staff:
        return Achievement.objects.filter(game__in=sets).exists()
    else:
        return Achievement.objects.filter(game__in=sets, author=user).exists()


def _name_keys(achievements):
    """`{key: achievement}` by id and by kebab-case title; a title several share maps to None."""
    keys = {}
    for achievement in achievements:
        title_key = slugify(achievement.title)
        if title_key in keys:
            keys[title_key] = None
        else:
            keys[title_key] = achievement
    for achievement in achievements:
        keys[str(achievement.pk)] = achievement
    return keys


def _matches(achievements, files):
    """`(targets, refusals)`: `targets` lists `(achievement, file)`, one file per achievement.

    `files` is the request's `MultiValueDict` of uploads: `badge-<id>` fields name their
    achievement, the bulk field's files are matched by name.
    """
    by_id = {str(achievement.pk): achievement for achievement in achievements}
    keys = _name_keys(achievements)
    targets, refusals, taken = [], [], set()

    def target(achievement, upload):
        if achievement.pk in taken:
            refusals.append(Refusal(upload.name, REFUSED_DUPLICATE))
        else:
            taken.add(achievement.pk)
            targets.append((achievement, upload))

    for field, upload in files.items():
        if field.startswith(ROW_FIELD_PREFIX):
            achievement = by_id.get(field.removeprefix(ROW_FIELD_PREFIX))
            if achievement is None:
                refusals.append(Refusal(upload.name, REFUSED_NO_MATCH))
            else:
                target(achievement, upload)
        else:
            # The bulk field, matched below; any other field is ignored.
            pass
    for upload in files.getlist(BULK_FIELD):
        key = slugify(PurePath(upload.name).stem)
        if key not in keys:
            refusals.append(Refusal(upload.name, REFUSED_NO_MATCH))
        elif keys[key] is None:
            refusals.append(Refusal(upload.name, REFUSED_AMBIGUOUS))
        else:
            target(keys[key], upload)
    return targets, refusals


def stage(user, achievements, files):
    """`(staged, refusals)`: a new badge per accepted upload, not yet shown by any achievement.

    TRADEOFF: an upload the uploader never confirms leaves its badge unused; sweep badges no
    achievement names if they ever take noticeable storage.
    """
    targets, refusals = _matches(achievements, files)
    staged = []
    for achievement, upload in targets:
        if not can_edit(user, achievement.author_id):
            refusals.append(Refusal(upload.name, REFUSED_NOT_ALLOWED))
        else:
            try:
                validate_badge_image(upload)
            except ValidationError as error:
                refusals.append(Refusal(upload.name, REFUSED_INVALID, " ".join(error.messages)))
            else:
                badge = Badge.objects.create(image=upload, uploaded_by=user)
                staged.append(Staged(achievement, badge))
    staged.sort(key=lambda item: achievements.index(item.achievement))
    return staged, refusals


def staged_choices(post):
    """`{achievement_id: badge_name}` from a confirmation form's `badge-<id>` fields; any other
    field, or a malformed id, is ignored."""
    choices = {}
    for field, badge_name in post.items():
        suffix = field.removeprefix(ROW_FIELD_PREFIX)
        if field.startswith(ROW_FIELD_PREFIX) and suffix.isdigit():
            choices[int(suffix)] = badge_name
        else:
            pass  # The CSRF token, or a field this form never renders.
    return choices


@transaction.atomic
def apply(user, sets, choices):
    """Points each achievement of `choices` at its badge; returns how many changed.

    An achievement outside `sets`, one `user` may not edit, or a badge `user` did not upload is
    skipped: the confirmation form only ever holds what `stage` accepted for this user.
    """
    changed = 0
    achievements = Achievement.objects.select_for_update().filter(
        game__in=sets, pk__in=list(choices)
    )
    for achievement in achievements:
        badge = Badge.objects.named(choices[achievement.pk])
        if _applicable(user, achievement, badge):
            achievement.badge_name = badge.name
            achievement.save(editor=user)
            changed += 1
        else:
            pass  # Skipped, as the docstring says.
    return changed


def _applicable(user, achievement, badge):
    if not can_edit(user, achievement.author_id):
        return False
    elif badge is None or badge.uploaded_by_id != user.pk:
        return False
    else:
        return achievement.badge_name != badge.name
