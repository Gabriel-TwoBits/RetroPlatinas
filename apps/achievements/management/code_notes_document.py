"""A game's memory map document (`apps/games/code-notes/<game-slug>.md`) as `CodeNote` rows."""

import re

from apps.achievements.models import CodeNote

CODE_NOTES_TABLE_HEADING = "## All code notes"
CODE_NOTES_ROW = re.compile(r"^\| `(0x[0-9a-f]+)` \| [^|]* \| (.*) \|$", re.MULTILINE)
CODE_NOTES_ROW_START = re.compile(r"^\| `0x", re.MULTILINE)


def load_code_notes(path):
    """`[(address, note), ...]` from the document's code-notes table; raises `ValueError` when the
    table is missing, empty, or has a row out of the `| \\`0xADDR\\` | type | note |` layout."""
    document = path.read_text(encoding="utf-8")
    if CODE_NOTES_TABLE_HEADING not in document:
        raise ValueError(f"{path} has no '{CODE_NOTES_TABLE_HEADING}' table")
    else:
        pass  # the table is there: parse it

    table = document.split(CODE_NOTES_TABLE_HEADING, 1)[1]
    notes = [
        (address, note.replace("<br>", "\n").replace(r"\|", "|"))
        for address, note in CODE_NOTES_ROW.findall(table)
    ]

    expected = len(CODE_NOTES_ROW_START.findall(table))
    if not expected:
        raise ValueError(f"{path} has no code-note rows")
    elif len(notes) != expected:
        raise ValueError(
            f"{path}: parsed {len(notes)} of {expected} code-note rows — "
            "a row does not match the expected `| \\`0xADDR\\` | type | note |` layout"
        )
    else:
        return notes


def seed_code_notes(game, author, code_notes):
    """Creates the notes `game` lacks, keeping the ones already there (edited on the site or not);
    returns `(created, already_present)` counts."""
    existing = set(CodeNote.objects.filter(game=game).values_list("address", flat=True))
    created = CodeNote.objects.bulk_create(
        [
            CodeNote(game=game, author=author, address=address, note=note)
            for address, note in code_notes
            if address not in existing
        ]
    )
    return len(created), len(existing)
