from pathlib import Path

from django.core.management.base import BaseCommand

from apps.achievements.management import code_notes_document
from apps.achievements.management.dkc1 import seed_dkc1_game

CODE_NOTES_PATH = (
    Path(__file__).resolve().parents[3] / "games" / "code-notes" / "donkey-kong-country.md"
)


def load_code_notes():
    return code_notes_document.load_code_notes(CODE_NOTES_PATH)


class Command(BaseCommand):
    help = (
        "Seed the Donkey Kong Country RetroAchievements code notes as CodeNote rows (idempotent)."
    )

    def handle(self, *args, **options):
        code_notes = load_code_notes()
        game, author = seed_dkc1_game()
        created, existing = code_notes_document.seed_code_notes(game, author, code_notes)
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {created} code notes "
                f"({len(code_notes)} total, {existing} already present)."
            )
        )
