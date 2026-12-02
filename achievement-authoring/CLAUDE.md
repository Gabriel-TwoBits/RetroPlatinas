# CLAUDE.md — achievement authoring

Everything used to create achievements, as opposed to the site that serves them: the vendored
RetroAchievements developer docs (`ra-developer-docs/`), the headless harness (`harness/`), each
game's research notes (`games/`) and how an agent runs the whole loop
(`how-AI-generates-achievements.md`). The repository's root `CLAUDE.md` applies here too.

What the site serves stays in the apps: the seed commands that build every condition
(`apps/achievements/management/commands/seed_crash1_*.py`), the memory maps
(`apps/games/code-notes/<game-slug>.md`, read by the code-notes seeds) and the syntax checker
(`scripts/check-mem-addr.sh`, which the site's tests run). Commands below run from the repository
root.

## Writing `mem_addr` (achievement conditions)

**Mandatory before writing or debugging any condition:** read
`achievement-authoring/ra-developer-docs/README.md` and the files it lists. The RetroAchievements
developer documentation is vendored into that directory precisely so the logic is written against
the specification instead of reverse-engineered by trial and error in the emulator. Guessing at
condition semantics has already cost several play-through debugging sessions.

The server never evaluates `mem_addr` — rcheevos does, inside the emulator. Automated tests can
only prove the backend cycle and the shape of the expression. **Every `mem_addr` must be
validated in game before it ships.**

**Check the syntax before asking anyone to boot a game.** The rcheevos parser is vendored in
`vendor/rcheevos/`, so a malformed condition is caught locally instead of silently becoming an
"unsupported" achievement in the emulator:

```bash
podman-compose exec web bash scripts/check-mem-addr.sh '0xH61998=1_d0xH61998=0'
```

`apps/achievements/tests.py` runs it over every generated condition, so `pytest` already fails on a
syntax error. It compiles on first use into `.cache/` (gitignored).

**Then run it in the headless harness — mandatory after the syntax check.**
`achievement-authoring/harness/` boots the real disc in a libretro core and evaluates the conditions
the seed commands build, frame by frame, with the vendored rcheevos runtime. Every scenario must
print `OK`; a new achievement needs a scenario that reaches its event and the look-alike events
that must not fire it (death, quit, attract demo). Mount the disc into a one-off container:

```bash
podman-compose --in-pod=false run --rm --no-deps \
  -v "/path/to/Crash Bandicoot (USA)":/roms:ro \
  -e CRASH1_CUE="/roms/Crash Bandicoot (USA).cue" \
  web python achievement-authoring/harness/scenarios.py all
```

See `achievement-authoring/harness/README.md`. The harness narrows the search, it does not replace
the game: **the user's check in DuckStation remains the final gate** before a condition ships.

When no search reaches the event (a boss, a Cortex bonus round for a key), the user plays it in
the browser with `play.py`, which records the inputs as a replayable plan: see *Playing a state by
hand* in the harness README for the command, the controls and where the plan goes.

- **Code notes are best-effort, not truth.** They come from the RA community and describe another
  region/revision as often as not. Verify each address before relying on it.
- **Console RAM is zeroed at reset, so `0` means "not initialised yet", not "state zero".** Any
  address that legitimately holds `0` during play (`0x61994` = in a stage, `0x619c5` = stage 0)
  is indistinguishable from the boot sequence. Add a guard that is provably non-zero only when
  the game is really running — a pointer (e.g. `0xW618cc!=0`) is the reliable one.
- **Prefer rising edges to level comparisons** for anything that means "an event happened":
  `0xHaddr=1_d0xHaddr=0` instead of `0xHaddr=1`. A transient spike during boot will otherwise
  unlock the achievement the moment the game loads.
- **rcheevos suppresses achievements whose condition is already true at load**, so a bad condition
  that is true on the results screen will not re-fire after a save-state load. Re-test from a
  state saved *before* the trigger.
- **Debug memory with Rich Presence.** Put a dump in `Game.rich_presence_patch` and read the
  values off the emulator overlay; restore the seeded script afterwards (for Crash,
  `manage.py seed_crash1_rich_presence`):
  ```
  Format:Val
  FormatType=VALUE

  Display:
  ovw @Val(0xH61994) stg @Val(0xH619c5) res @Val(0xH61998)
  ```
- **DuckStation only fetches the patch (conditions + Rich Presence) when the game loads.** A reset
  is not enough — close the game and open it again, or you are testing the old conditions.

## Testing an achievement in game

An achievement is `official` or `unofficial`, as on RetroAchievements. `achievementsets`/`patch`
serve each status like this:

| Status | Served to | `Flags` | `Rarity` | Awarded (`UserUnlock` + points) |
| --- | --- | --- | --- | --- |
| `unofficial` | everyone | `5` (unofficial) | `0` | never |
| `official` | everyone | `3` (core / official) | real | yes |

**A new condition is tested as `unofficial`** (the default for a new achievement). An achievement
of a bonus or challenge subset loads only once the tester turns that subset on (*Play this subset*
in its section of the game page); every subset starts off. Enable "Test Unofficial Achievements"
(`Cheevos/UnofficialTestMode`) and reload the game, then read the **achievement list**, not the
pause-screen counter:

- The "X of Y" counter only counts core achievements, so it stays put no matter how many
  unofficial ones loaded. They live in their own list bucket, suffixed `(Unofficial)`.
- The in-game popup **does** fire for them, which is what proves the `mem_addr` is right.
- rcheevos **never sends `awardachievement` for an unofficial achievement**, and the server rejects
  one anyway (`invalid_state`), so no `UserUnlock` and no points.

**Make it official to see the full cycle**: its author or staff set the status in the web editor
(on a game another developer claimed, only that developer, their collaborators and staff can)
(`/games/<id>/achievements/<aid>/edit/`); staff also use the admin bulk actions (make official,
make unofficial). Every player then receives it as core, without UnofficialTestMode: the unlock is
sent, recorded and scored, and `AchievementsRemaining` (official achievements not yet unlocked in
that mode) reaching `0` fires the mastery event. Making an official achievement unofficial (web
editor, bulk action or change form) keeps its unlocks but recalculates every unlocker's points
without it; making it official again counts them again.
