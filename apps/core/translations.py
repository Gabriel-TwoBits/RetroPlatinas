"""Text an author writes in English and may translate to Brazilian Portuguese: the titles and
descriptions of achievements and leaderboards.

The English field (`title`) is what RetroAchievements clients and tools know; its translation
(`title_pt_br`) is optional, and an empty one reads as the English text.
"""

from django.utils.translation import get_language

PT_BR = "pt-br"
TRANSLATION_SUFFIX = "_pt_br"


def text_field(instance, field, language):
    """The name of the field holding `field` as a `language` reader gets it: the pt-BR
    translation when that is the language and it is written, else the English field."""
    translated = f"{field}{TRANSLATION_SUFFIX}"
    if language == PT_BR and getattr(instance, translated):
        return translated
    else:
        return field


def localized(instance, field, language):
    """`field` of `instance` as a `language` reader gets it."""
    return getattr(instance, text_field(instance, field, language))


class TranslatedText:
    """`display_title` and `display_description` in the language of the current request, for a
    model with `title`, `description` and their `_pt_br` translations."""

    @property
    def display_title(self):
        return localized(self, "title", get_language())

    @property
    def display_description(self):
        return localized(self, "description", get_language())


def write_text(instance, field, value, language):
    """Stores `value` where a `language` reader was served `field` from, so a client that sends
    back the text it received edits the translation in place, never the English text."""
    setattr(instance, text_field(instance, field, language), value)
