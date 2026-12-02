# CLAUDE.md

Guidance for Claude Code working in this repository. See `README.md` for human setup instructions.

## Project

RetroPlatinas is an alternative to RetroAchievements.org with full protocol compatibility (rcheevos). MVP targets Crash Bandicoot 1 (PS1).

- **Full roadmap (40 PRs):** kept privately by the maintainer, outside this repository
- **Current state:** `git log` — do not document progress here, it decays fast

## Stack

Django 5.2 · Python 3.12 · Postgres 16 · Redis 7 · uv · podman-compose

**Everything runs in the container. Never call `python` or `manage.py` on the host.** All commands go through:

```bash
podman-compose exec web python manage.py migrate
podman-compose exec web python manage.py makemigrations <app>
podman-compose exec web python manage.py createsuperuser
podman-compose exec web python -m pytest
podman-compose exec web python manage.py makemessages -l pt_BR -l en --ignore=staticfiles
podman-compose exec web python manage.py compilemessages
```

## Frontend

Dark-first, mobile-first SSR: Django templates + **HTMX** (vendored, `static/js/htmx.min.js`)
+ **Tailwind CSS**. Full visual reference in `DESIGN.md`.

- **Tailwind is the Tailwind v3 standalone CLI** (no Node). The binary is installed in the
  `Containerfile`; `entrypoint.sh` compiles `static/css/input.css` → `static/css/output.css`
  **at container startup**, same pattern as `compilemessages`. `output.css` is a build artifact
  (gitignored), `input.css` and `tailwind.config.js` are tracked.
- **Design tokens live in `tailwind.config.js`** (`theme.extend`) — colours, `font-*`, radii,
  the `rp-pulse` animation. Do not hardcode brand hexes in markup; add or reuse a
  token. Spacing/type use Tailwind's default 4px scale; no arbitrary `[…]` values.
- **`state-*` colour utilities are safelisted** — they're composed from data (`state='beaten'` →
  `text-state-beaten`), so scanning the markup can't find them.
- **Reusable components are partials in `templates/components/`** (`{% include ... with ... %}`),
  meant for reuse across screens. Fonts are self-hosted in `static/fonts/` (Oxanium for
  `font-display`/`font-data`, Atkinson Hyperlegible Next for `font-sans`) — never load them from a CDN.
- After changing `input.css`/`tailwind.config.js`, rebuild the container (or re-run the CLI) so
  `output.css` regenerates; `podman-compose up` needs `--in-pod=false`.

## Conventions (non-negotiable)

**Commits** — English, Conventional Commits, **one line, no body**.
- Good: `feat: add game search endpoint`
- Bad: `adiciona busca de jogo` / multi-line with bullets

**Naming** — kebab-case in all repo files, directories, and configs. Forced exceptions: (1) gettext locale directories, whose names are fixed by gettext — `locale/pt_BR` (the site speaks Brazilian Portuguese, `LANGUAGE_CODE = "pt-br"`; plain `pt` would make Django render European Portuguese) and `locale/en`; (2) Python modules and packages, which must be importable and so stay snake_case (migrations, management commands, app modules).

**i18n mandatory** — every user-visible string is born inside `{% trans %}` / `{% blocktrans %}` (templates) or `gettext_lazy` (forms/models). No "we'll translate later" PRs.

**Comments** — default is none. Only add a comment when the *why* is non-obvious.

**A bugfix is not a refactor** — don't introduce abstractions beyond what the task requires. This is not licence to walk past a failing check: see **Definition of done**.

## Documentation

- **Language** — repo docs are written in **English**, like the rest of the codebase (only user-facing UI strings are i18n'd).
- **Location** — reference/design docs live beside the app they describe (`apps/<app>/…`). Game memory maps live in `apps/games/code-notes/<game-slug>.md`, one file per game. What only serves creating achievements (research notes per game, the harness, the RA docs) lives in `achievement-authoring/` (see **Achievements** below).
- **Filenames** — kebab-case (`.md`), same as every other non-module file.
- **Structured technical references use tables** — e.g. a memory map is `| Address | Type | Description |`.
- **Credit external sources** — a short header with the URL and attribution.
- **No ephemeral progress** — same rule as the roadmap: state and history belong in `git log`, not in docs.
- **Seed data is not a data migration** — data migrations run against the test DB and collide with test fixtures. Seed reference data with a fixture (`loaddata`) or an idempotent management command instead (e.g. `manage.py seed_crash1_code_notes`).

## Workflow

- Branch off `main` as `pr/NN-slug-curto` where `NN` matches the PR number in the roadmap.
- One commit per PR (or a few focused ones).
- **Never `git push` without explicit user authorization.** This has caused incidents.
- Never use `--force`, `--no-verify`, or `reset --hard` unless explicitly asked.
- There is no PR mechanism — push directly to `main` when approved.

## Definition of done

No task is finished until all of these pass, in the container, with the real output shown:

```bash
podman-compose exec web python -m pytest              # whole suite, not just your file
podman-compose exec web ruff check apps/ achievement-authoring/ && podman-compose exec web ruff format --check apps/ achievement-authoring/
podman-compose exec web python manage.py check
podman-compose exec web python manage.py makemigrations --check --dry-run
podman-compose build                                  # the deploy image must build
```

Every one of these must pass over the **whole tree**, not just the files you touched. A failing test,
lint error or unformatted file is a defect in the repository — fix it, whoever wrote it, and commit
the fix separately from the feature. Then re-check every commit of the change against this file and
the user's global `CLAUDE.md`, line by line.

## Common traps

- **`AUTH_USER_MODEL`** is only safe to change before any `migrate` has run. If changed after: `podman-compose down -v` to destroy the Postgres volume before migrating.
- **`userns_mode: keep-id`** in `compose.yml` is required for Podman rootless UID mapping. Do not remove it.
- **Bind mounts:** the `:Z` suffix (SELinux relabel) is inert on hosts without SELinux — harmless, kept for portability.
- **`gettext` lives in the container only.** Run `makemessages` and `compilemessages` inside the container, not on the host.
- **After `makemessages`:** remove the `#, fuzzy` flag from the `.po` header and set `Language:` correctly (`pt_BR`, `en`) before running `compilemessages`, or Django silently ignores the translations.

## Achievements (conditions, harness, research)

**Mandatory before writing or debugging any `mem_addr`, seed or game note:** read
`achievement-authoring/CLAUDE.md`. Everything used to create achievements lives in
`achievement-authoring/`: the vendored RetroAchievements developer docs, the headless harness, each
game's research notes, the rules for writing conditions and for testing them in game. The seeds that
build the conditions stay in `apps/achievements/management/commands/`.

## i18n workflow

When any UI-touching change adds new visible strings:

1. `{% load i18n %}` at the top of the template (once per file).
2. Wrap strings: `{% trans "..." %}` for simple strings, `{% blocktrans %}...{% endblocktrans %}` for strings with variables.
3. In forms/models: `from django.utils.translation import gettext_lazy as _`, then `_("string")`.
4. `podman-compose exec web python manage.py makemessages -l pt_BR -l en --ignore=staticfiles`
5. Fill in `msgstr` entries in `locale/pt_BR/LC_MESSAGES/django.po` in **Brazilian** Portuguese
   ("usuário", "senha", "arquivo", "tela", "você", gerund "está rodando"), never European Portuguese.
6. `compilemessages` to check the result, then commit only the `.po` files: `.mo` files are
   gitignored build artifacts, compiled by `entrypoint.sh` at container startup.
