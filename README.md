# RetroPlatinas — Server

Alternative platform to RetroAchievements.org with full protocol compatibility (rcheevos), built
so anyone can start a game's set. A game's **core set** is its normal 100% — what the game itself
asks of a player to finish it — without walls of missables and grinds. Challenges such as deathless
runs, no-hit bosses, single-character runs and grinds live in **subsets** that each player turns
on only if they want them (see [Subsets](#subsets)).

Copyright (C) 2026 Gabriel-TwoBits. Licensed under the [GNU AGPL-3.0](LICENSE) —
if you run a modified version as a network service, you must offer its source to your users.

## Prerequisites

- **Podman** 4+ (`podman --version`)
- **podman-compose** — the native `podman compose` subcommand requires an external docker-compose provider that is usually not installed. Install via pip:

```bash
pip install --user podman-compose
```

## Initial setup

```bash
# 1. Clone the repository
git clone git@github.com:Gabriel-TwoBits/RetroPlatinas.git
cd RetroPlatinas

# 2. Copy environment variables
cp .env.example .env
# Edit .env if you need different passwords in dev

# 3. Start services (builds the image on first run)
podman-compose --in-pod=false up --build
```

The server will be available at http://localhost:8000

## Common commands

```bash
# Apply migrations
podman-compose exec web python manage.py migrate

# Create a superuser for the admin
podman-compose exec web python manage.py createsuperuser

# Open Django shell
podman-compose exec web python manage.py shell

# Run tests
podman-compose exec web python -m pytest

# Regenerate lockfile after changing dependencies in pyproject.toml
# (the image installs exactly what uv.lock pins; a stale lock fails the build)
podman-compose exec web uv lock
# Then: git add uv.lock && git commit

# Add a new dependency
podman-compose exec web uv add package-name
# Then: git add pyproject.toml uv.lock && git commit
```

## Accessing the admin

http://localhost:8000/admin/ → log in with the superuser created above.

Players' point totals follow every unlock the admin adds, moves or deletes, directly or along with
the achievements, games and subsets that hold them.

## Accounts and email

- **Failed logins:** five wrong passwords for one username from one network (an IPv4 address, or
  an IPv6 /64) lock that pair out for 15 minutes; 20 from one network, whatever the usernames,
  lock the network for 15 minutes; 50 for one username, from anywhere, lock it for an hour, until
  a new password. This holds on the site, the admin and the emulator's `login2` alike, and the
  password asked by *Change password* and *Delete my account* counts the same way. A new password
  also ends the emulator's sign-in (its API token).
- **Emails on request:** sign-up, a new confirmation link and a password reset send at most 3
  emails an hour to one address and 10 an hour from one network. Past that, sign-up and the
  confirmation page say so; the password reset page answers as usual and sends nothing.
- **Email confirmation:** an account signed up on the site cannot log in (site or emulator)
  until its owner follows the link mailed at sign-up, which confirms the address and sends them to
  the login page (it never logs anyone in); *Didn't get the confirmation email?* on
  the login page mails a new one. Accounts made by `createsuperuser`, the admin or a command
  start confirmed, and staff can tick *email verified* in the admin. Signing up with an address
  that already has an account answers like any sign-up, so the page tells nobody which addresses
  have one; the address's owner is emailed instead (a new confirmation link, if still unconfirmed).
- **Forgotten passwords:** *Forgot your password?* on the login page mails a one-time link. In
  development every email is printed to the `web` container's console
  (`podman-compose logs web`) instead of being sent. Production sends them over SMTP (see
  [Production](#production)).
- **Privacy and terms:** `/privacy/` and `/terms/` (linked in the footer, accepted at sign-up)
  name `PRIVACY_CONTACT_EMAIL` as the address for data requests. Production refuses to start
  without it; never commit a real address.
- **Resetting progress:** *Reset the progress of an achievement or a set* on the profile's edit
  page picks a game among those the player unlocked in (each subset on its own), then one of its
  unlocked achievements or the whole set; after a confirmation page the unlocks go in both modes
  and the player's points are recounted. Leaderboard entries and play records stay.
- **Deleting an account:** *Delete my account* on the profile's edit page asks for the password,
  then deletes the player's unlocks, leaderboard entries, comments, tickets, set requests,
  developer applications, game claims, follows, notifications and play records and wipes the
  account, which stays inactive as `deleted-user-<id>` so the achievements, code notes and
  leaderboards it authored keep an author. Sign-up refuses that prefix.

## Game catalog

Every PlayStation (PS1) and Super Nintendo (SNES) title can get a page, so players can ask for a
set before anyone builds one. The titles come from each console's DAT, which is not kept in this
repository: [Redump](http://redump.org/)'s for the PlayStation (http://redump.org/datfile/psx/)
and No-Intro's for the Super Nintendo (DAT-o-MATIC, https://datomatic.no-intro.org/, *Download*
→ *Standard DAT*, system *Nintendo - Super Nintendo Entertainment System*). Unzip it somewhere
the container sees (the project directory is mounted at `/app`) and import it with the console's
short name from the `consoles` fixture:

```bash
podman-compose exec web python manage.py import_catalog PS1 "<the unzipped Redump .dat>"
podman-compose exec web python manage.py import_catalog SNES "<the unzipped No-Intro .dat>"
```

Only retail games are imported: Redump's *Games* category, and no entry tagged as a beta,
prototype, demo, sample, kiosk, program, pirate or BIOS (No-Intro's DATs have no categories).
One game per title: region, language, revision and disc tags are dropped, so "Crash Bandicoot
(USA)" and "Crash Bandicoot (Europe, Australia)" are one game, while a different title such as
"Super Donkey Kong (Japan)" is its own. A title already on the site, such as the seeded Crash
Bandicoot, is kept as it is, so the import can run again after each new DAT. The imported games
have no hash and no achievements; the games list shows them only in a title search, after the
games with an official set.

## Playing with DuckStation

The official DuckStation build works as is: it sends its achievement requests to the host set in
`[Cheevos] Host` of its `settings.ini`. No fork or patched binary is needed.

1. Seed the game, so the server recognises the disc (idempotent):

   ```bash
   podman-compose exec web python manage.py seed_crash1_level_achievements
   podman-compose exec web python manage.py seed_crash1_collectible_achievements
   podman-compose exec web python manage.py seed_crash1_advanced_achievements
   podman-compose exec web python manage.py seed_crash1_rich_presence
   podman-compose exec web python manage.py seed_crash1_leaderboards
   ```

   They register *Crash Bandicoot (USA)* (SCUS-94900, rcheevos hash
   `35386fd0891e594c9b6d8a4a5baa0027`) with its achievements, its rich presence script and its
   leaderboards (rcheevos runs leaderboards in hardcore mode). Any other disc is an unknown game.
   `Beach Diet`, `Bandicoot Reserve`, `Heart of the Bonus` and `Beaker Bounce` go into the game's
   `Bonus` subset, served once you opt into it on the game page; every other achievement and both
   leaderboards are on the core set.
2. With DuckStation closed, edit the `[Cheevos]` section of its `settings.ini` (on Linux,
   `~/.local/share/duckstation/settings.ini`):

   ```ini
   [Cheevos]
   Enabled = true
   Host = http://localhost:8000
   ```

3. Register on the site (http://localhost:8000/register/), then log in from DuckStation:
   *Settings → Achievements → Login*. DuckStation encrypts the stored token with a per-machine key,
   so a token cannot be pasted into `settings.ini`: log in through the GUI on every machine.

Other keys of the same section:

| Key | Setting | When |
| --- | --- | --- |
| `UnofficialTestMode = true` | Test Unofficial Achievements | Only to see `unofficial` achievements, which every player is served but which are never awarded: an author tests a new condition with it on. `official` achievements load without it. |
| `ChallengeMode = true` | Hardcore mode | Save states are blocked; turning it on requires a reset. Each unlock reports its mode, and a hardcore unlock counts for both the hardcore and the softcore totals. |

## Badges, game icons and avatars

Badges are uploaded images named after their sequential number, as RetroAchievements names them
(`00001`, `00002`, …): upload one in the admin (**Achievements → Badges**) or from RAIntegration,
then set that name as the achievement's badge name; the site's achievement editor uploads one
and names the achievement after it in one step. A badge's image never changes; new art is a new
badge. Staff may delete a badge no achievement or achievement revision uses. `00000` is the
placeholder every achievement shows until it gets a badge. Upload a game's icon in the game's admin
page; until one is uploaded, a placeholder is shown too. Placeholders are drawn in code. Emulators fetch the images from
RetroAchievements-compatible paths, served by Django views (not by the `/media/` static serving,
which exists in development only):

| Path | Image |
| --- | --- |
| `/Badge/<badge name>.png` | the badge, 64×64 |
| `/Badge/<badge name>_lock.png` | the grayscale locked badge, derived from the upload |
| `/Images/<game image name>.png` | the game icon, 96×96 (`000001` is reserved for the unknown-game placeholder) |
| `/UserPic/<username>.png` | an identicon drawn from the username, 128×128 |

API payloads carry these as absolute URLs with a `?v=` version that changes with the image:
DuckStation caches images by URL, and a missing URL makes rcheevos fetch RetroAchievements' own art.

## Sessions, presence and hardcore

`PlayerGame` (one row per user and game) records who plays what. `startsession` creates it,
records when the session started and moves its last-played time, `ping` (rc_client sends one
every 120 s while the emulator runs) stores the current rich presence, and an unlock also moves
last played. Each `ping` credits the time since the previous contact as playtime when the gap is
at most 4 minutes; a longer gap
(emulator paused, closed or offline) credits nothing, and so does a new `startsession`, which also
clears the previous session's rich presence. A session pinged within the last
5 minutes is "playing now" (`PlayerGame.objects.playing_now()`). Rarity counts a game's
`PlayerGame` rows as its players.

Hardcore follows what rcheevos actually sends:

- `h` on each `awardachievement` is trusted as the mode of that unlock. A hardcore unlock also
  records the softcore one and adds its points to both totals (no 2× hardcore points).
- `h` on `startsession`/`ping` only records the session's mode (`PlayerGame.hardcore`).
- There is no `resethardcore` request: disabling hardcore or loading a state happens inside the
  emulator, which then sends softcore unlocks.

With `DEBUG` on, `GET /api/test/presence/<username>/` returns that user's live sessions (game,
rich presence, mode, last ping) as JSON, or 404 for an unknown user. It is a test endpoint and
answers 404 whenever `DEBUG` is off.

## Subsets

A game's own achievements are its **core set**: the accessible 100%. Challenges live in
**subsets**, `Game` rows with a parent game (`parent_game`, always a core game), a type
(`set_type`) and the title the emulator shows (`set_title`), as RetroAchievements' "supporting
games": achievements, leaderboards, players, rarity and `AchievementsRemaining` are per subset.
Staff add subsets inline on the core game's admin page or from the game page
(`/games/<core id>/subsets/new/`); a subset is on its parent's console and moves with it. A
subset's page, `/games/<subset id>/`, redirects to its section of the core game's page.

| Type | Loaded |
| --- | --- |
| `bonus`, `challenge` | with the core set's discs, once the player opts in with *Play this subset* in its section of the game page (`POST /games/<subset id>/play/` with `play=on` or `off`, stored as a `UserSetPreference`: off without a row, also editable in the admin); it applies the next time the game is opened in the emulator. They take no hash of their own |
| `specialty` | by its own disc hash: the core set, the specialty set and the opted-in bonus and challenge subsets |
| `exclusive` | by its own disc hash, alone |

`achievementsets` resolves `m` as RAWeb's `ResolveAchievementSetsAction` does: the top-level
`GameId`, `Title`, console and icon are the core game's (an exclusive load's too); `Sets` come core
first, then specialty, challenge and bonus, each with its own game's id as `AchievementSetId` and
`GameId`, `Type` as stored (`core` for the core set) and `Title` null for the core set, which
rcheevos then titles after the game. A specialty or exclusive load runs that subset's rich
presence when it has one, else the core game's. With `g` alone the game is served by itself as a
core set (legacy clients). A hash linked to a bonus or challenge subset, which validation
refuses, loads its parent's sets.

`startsession` and `ping` record the session on the game of the hash they carry (`m`, `x`): a
specialty or exclusive disc plays that subset, any other disc the core game; an absent or unknown
hash falls back to `g`. `startsession` returns the unlocks of every set the hash serves.

A subset shares its parent's memory map, so its code notes are the parent's: `codenotes2`,
`submitcodenote` and `submitcodenotes` with a subset's id read and write the parent's notes, and
the site's code-notes pages of a subset redirect to the parent's. The games list, the home page
and "games played" (profile, stats API) list core games only, a specialty or exclusive disc
counting as its core game, and a platinum is a core set completed in hardcore; a subset completed
in hardcore earns its own *Completed* seal instead, and a subset's points and unlocks count
everywhere.

## Stats API

Read-only JSON for the public site, outside `dorequest.php` (`GET` only; an unknown user, game or
leaderboard answers 404 with `{"Error": …}`). The queries behind it live in `apps/core/stats.py`,
shared with the `dorequest.php` leaderboard handlers, the profile page, the home page, the game
page, the achievement page, the leaderboard page, the ranking page, the feed page and the games
list.

| Path | Returns |
| --- | --- |
| `/api/users/<username>/` | hardcore and softcore points, global rank per mode, games played, achievements unlocked per mode |
| `/api/users/<username>/recent/` | the last 20 unlocks, newest first |
| `/api/games/<id>/leaderboard/<lb_id>/` | the top 100 entries: rank, raw score and the leaderboard's `Format` |
| `/api/games/<id>/players/` | the 100 most recent players: first and last played, playtime, achievements unlocked per mode |

Only official achievements count. A hardcore unlock also counts as a softcore one, as in the point
totals. Ranks are competition ranks (ties share a rank); a user with no points in a mode has no rank
in it. Inactive accounts (deactivated users and system accounts such as `ra-import`) hold no rank
and are left out of leaderboards and player lists, including the `submitlbentry` and `lbinfo`
leaderboards `dorequest.php` serves the emulator.

## Anti-cheat

The `anticheat` app flags requests for manual review in the admin (**Anti-cheat → Suspicious
activities**, bulk actions *mark legitimate* / *mark cheating*, which record the reviewer and the
time). Flagging never blocks or bans a user. Thresholds are constants in
`apps/anticheat/detection.py`.

| Kind | Flagged when | Request outcome |
| --- | --- | --- |
| `invalid_signature` | `awardachievement` or `submitlbentry` arrives without `v`, or with a `v` that does not match (once per user, request type and minute) | rejected (`missing_parameter` / `invalid_parameter`) |
| `rate_limited` | a user sends more than 30 `awardachievement` in a minute (once per window) | HTTP 429, which rc_client retries with backoff, so the unlock is delayed, not lost |
| `unlock_burst` | 10 new unlocks of one game's sessions (a core set and the subsets loaded with it count together), in either mode, arrive within a minute (once per burst) | accepted |
| `early_unlock` | a new unlock arrives less than 30 s after the `startsession` of the session its `m` hash loads (the core game's without one) | accepted |

Both timing checks go by when the request arrives, not by the unlock time `o` claims: `v` is an
unkeyed MD5 of public values, so anyone can sign any `o`. Unlocks out of an unlikely order are not
detected.

`v` is the lowercase hex MD5 rcheevos signs every unlock and leaderboard entry with (`u` is the
username as sent):

| Request | `v` without `o` | `v` with `o` |
| --- | --- | --- |
| `awardachievement` | `md5(a + u + h)` | `md5(a + u + h + a + o)` |
| `submitlbentry` | `md5(i + u + s)` | `md5(i + u + s + o)` |

rcheevos sends `o` (seconds since the unlock or completion) only on retries and only when it is
not zero. An unlock carrying `o` is dated that far back, at most one day. A request crafted by hand
(curl, a test script) must sign itself the same way — `award_validation_hash` and
`leaderboard_validation_hash` in `apps/anticheat/detection.py` compute it.

## Editing achievements on the site

Logged-in users create an achievement at `/games/<id>/achievements/new/` and edit one at
`/games/<id>/achievements/<aid>/edit/`: title, description, points (RetroAchievements' scale),
type, a badge upload (which becomes a new badge), the `mem_addr` condition and the status. The
status of a new achievement defaults to unofficial; its author may also create it as official
right away. Only its author or staff edit it, and either makes it official or unofficial; another
user gets 403. A change of status or points recounts its unlockers' points, as the admin does.
The condition must parse with the vendored rcheevos parser: `apps/achievements/triggers.py` runs
`scripts/check-mem-addr.sh`, whose binary `entrypoint.sh` compiles at container startup.

### Revisions

Every save that changes an achievement's title, description, points, type, `mem_addr`, badge name
or status records an `AchievementRevision` with who made it and when, whatever the path: the
site's editor, the admin (its change form and status actions) or RAIntegration's
`uploadachievement`. A save that changes none of them records nothing. An achievement with no
revision yet, written without `save()` (`bulk_create`, `update()`, `loaddata`), gets its stored
state recorded, with no editor, right before its next recorded change; a later write without
`save()` is folded into the next revision. `/games/<id>/achievements/<aid>/history/` lists the
revisions, newest first, each with a line diff against the one before it (`mem_addr` one condition
per line); it is visible to anyone. Its author or staff may revert to an
earlier revision: the revert is a new revision, the history is never rewritten, and only to
points they may set in the editor, so nobody restores points off RA's scale.

## Code notes on the site

`/games/<id>/code-notes/` lists a game's code notes to anyone, in address order, searchable by
text or address. Developers and staff add one at `/games/<id>/code-notes/new/`: the address is
typed in hex (`0x` optional, up to `0xffffffff`) and stored as `0x%x`, one note per address, at
most 4,000 characters and 10,000 notes a game. Only its author
or staff edit (`/games/<id>/code-notes/<note_id>/edit/`) or delete it; another user gets 403, as
from RAIntegration (`can_edit` in `apps/achievements/editing.py`). A change keeps the author and
records who made it and when. A subset's code-notes pages redirect to its parent game's (see
[Subsets](#subsets)).

## Comments on the site

Games and achievements take comments, shown at the bottom of the game page and of the achievement
page (`/games/<id>/achievements/<aid>/`). Logged-in users add one with
`POST /games/<id>/comments/` or `POST /games/<id>/achievements/<aid>/comments/` (at most 2000
characters); only its author or staff delete it with `POST /comments/<id>/delete/`, and another
user gets 403. Official and unofficial achievements take comments alike; staff also moderate
every comment in the admin.

## Set requests

A core game whose set has no official achievement yet shows *Request a set* in its header
(`POST /games/<id>/request-set/`, withdrawn with `POST /games/<id>/withdraw-set-request/`). Each
player holds 1 pending request plus one per 2,500 points; a request stops counting once its game
gets an official achievement. `/games/requested/` lists the 100 most requested games still
without a set, linked from the games list.

## Developers

Only developers and staff create achievements, make them official, write code notes and upload
badges (`is_builder` in `apps/achievements/editing.py`, `build_refusal` in
`apps/claims/claiming.py`); the role is also what claiming a game needs. A player applies at `/developers/apply/` (linked from the contributing docs), one pending
application at a time, and every active staff member is notified. Staff approve or reject it with
the actions of *Developer applications* in the admin, which grant the role on approval and notify
the applicant; a rejected player may apply again. A developer shows a *Developer* chip on their
profile. Staff revoke the role by unticking *developer* on the user in the admin.

## Game claims

A developer (or staff) announces they are building a core game's sets with *Claim this game*
under the game page's header (`POST /games/<id>/claim/`). A claim lasts 90 days from when it was
made or last renewed; its developer or staff renew it (another 90 days from then) or release it.
A developer owns one claim at a time, staff any number, and a game has one claim; a lapsed claim
frees the game and its developer without any scheduled job. Another developer asks to
collaborate on the game page; both the claim's developer and a staff member accept (a staff
developer's own acceptance counts as both), and each side is notified. While a claim is active,
only its developer, its accepted collaborators and staff create achievements in the game's sets
(web editor and RAIntegration's `uploadachievement`), make one official (editor or revert), and
see *New achievement*; everyone else keeps editing their existing achievements as unofficial.
Staff also release claims in the admin.

## Tickets

A player reports a broken achievement with *Report a problem* on its page
(`/games/<id>/achievements/<aid>/tickets/new/`): what went wrong (did not trigger, or triggered at
the wrong time), the mode, the emulator and a description. Only a player with a recorded session
of the game (or, for a subset, of its core game) may open one; anyone else gets 403. Tickets are
public: the achievement page lists them, open first, and each has its own page
(`/tickets/<id>/`). The achievement's author or staff resolve it, close it without a fix or
reopen it there (`POST /tickets/<id>/state/`). The author is notified of each new ticket, and the
reporter when it is resolved or closed.

## Following

Following is one-way, as on Twitter. A logged-in user follows another from their profile
(`POST /users/<username>/follow/`) and stops with `POST /users/<username>/unfollow/`; nobody
follows themselves (400), and an inactive account gains no followers (404) but can still be
unfollowed. `/users/<username>/friends/` lists whom the user follows and who follows them, the
feed's *Friends* filter (`/feed/?filter=friends`) shows only the unlocks of the users the viewer
follows, and emulators read the same list through `getfriendlist`. Inactive accounts are left out
everywhere.

## Notifications

An achievement's author is notified when another user comments on it, unlocks it for the first
time, or changes its status (in the web editor, a revert or the admin, bulk actions included);
nobody is notified of their own action, and an inactive account (such as the seeded achievements'
`ra-import` author) is notified of nothing. Notifications store their kind and parameters, so each
reader sees the message in their own language. The header's bell shows the unread count, refreshed
every 60 seconds, and the latest 10; `/notifications/` lists them all. Opening one marks it read,
and *Mark all as read* clears the count.

## Editing sets from RAIntegration

RAIntegration writes sets through `POST /dorequest.php` (the badge upload goes to
`POST /doupload.php`). Every action but `codenotes2`, `badgeiter` and `latestclient` needs `u` + `t`.
A refusal answers `access_denied` with `Status` 403, as RetroAchievements does.

| Action | Allowed to | Behaviour |
| --- | --- | --- |
| `codenotes2` | anyone | the game's notes (a subset's are its parent's), `Address` as `0x%06x` |
| `submitcodenote`, `submitcodenotes` | developers and staff add; only the note's author or staff changes or deletes it | a subset's notes are written to its parent; an empty note deletes; a change keeps the note's author and is served as the last writer's (`User`); `submitcodenotes` lists the refused addresses in `AccessDeniedAddresses` |
| `uploadachievement` | developers and staff create (only the claim's builders on a claimed game); only the author or staff changes | a new achievement is always **unofficial**, whatever `f` says, and `f` never changes a status: make it official on the site (the achievement editor or the admin). `b` must be an uploaded badge or `00000`; `x` is the type |
| `uploadleaderboard` | staff creates; only the author or staff changes | stored as `STA:…::CAN:…::SUB:…::VAL:…`; format aliases (`TIME`, `POINTS`, …) are stored by their canonical name. Leaderboards have no status: a new one is live for every player, hence staff only |
| `submitrichpresence` | staff | replaces the game's rich presence script |
| `submitgametitle` | staff | links the hash to game `g`, or to the game titled `i` on console `c`, created if there is none; a bonus or challenge subset takes no hash (`invalid_parameter`) |
| `badgeiter` | anyone | the first badge number and the next one |
| `uploadbadgeimage` | developers and staff, 200 a day each | multipart `u`, `t`, `file` (PNG, JPEG or GIF, at most 1 MiB and 1024 px a side); answers the new badge's name as `BadgeIter` |
| `achievementwondata` | any user | the achievement's latest unlockers; the friends-only page (`f=1`) lists only those the user follows, while `NumEarned` still counts everyone |
| `getfriendlist` | any user | the active users the user follows, most recently seen first, at most 100: avatar, hardcore points (`RAPoints`) and, from their latest play record, the rich presence (`LastSeen`, `Unknown` without one), when it was seen and the game (a bonus or challenge subset's unlocks are seen as its parent's session); the last-seen fields are null for one who never played |
| `latestclient` | anyone | answers `not_found`, which lets every emulator through |

`uploadachievement` and `uploadleaderboard` carry a checksum `h`, the lowercase hex MD5 rcheevos
computes (`u` is the username as sent; `a`/`i` is `0` for a new one), checked by
`achievement_upload_checksum` and `leaderboard_upload_checksum` in `apps/api/editor.py`:

| Request | `h` |
| --- | --- |
| `uploadachievement` | `md5(u + "SECRET" + a + "SEC" + m + z + "RE2" + z × 3)` |
| `uploadleaderboard` | `md5(u + "SECRET" + i + "SEC" + s + b + c + l + "RE2" + f)` |

## Running in background

```bash
podman-compose --in-pod=false up -d   # start in background
podman-compose logs -f web    # follow Django server logs
podman-compose down           # stop all (data persists in volumes)
podman-compose down -v        # stop AND delete volumes (full reset)
```

## Production

`compose.prod.yml` runs the site on one host that no one reaches directly: a Cloudflare Tunnel
(the `tunnel` service) carries every request to `web`, and no service publishes a port.

- **Host user:** run it as a dedicated user without `sudo`, whose home no other user reads, so a
  container escape lands in an account that holds nothing else. Rootless podman needs the user's
  `/etc/subuid` and `/etc/subgid` ranges (`useradd` allocates them); `loginctl enable-linger
  <user>` keeps its services running without a login, and `systemctl --user enable
  podman-restart.service` brings the containers back at boot.
- **Settings:** copy `.env.prod.example` to `.env` beside `compose.prod.yml` and fill in every
  line; the compose file refuses to start with one missing. The database and the cache live in
  podman volumes; `DATA_DIR` holds the uploads (`media/`) and the `backup` service's daily
  compressed dumps (`backups/`, kept 14 days, readable by their owner only, without the
  sessions table's rows). Restore one with
  `gunzip -c <dump> | podman exec -i <db container> psql -U retroplatinas retroplatinas`.
- **Tunnel:** create a Cloudflared tunnel in Cloudflare's dashboard (Networking → Tunnels), put
  its token (the `eyJ…` part of the install command it shows) in `TUNNEL_TOKEN`, and give it a
  public hostname for the domain whose service is HTTP `web:8000`.
- **Start:**

  ```bash
  podman-compose -f compose.prod.yml -p retroplatinas-prod --in-pod=false up -d --build
  podman-compose -f compose.prod.yml -p retroplatinas-prod exec web python manage.py createsuperuser
  ```

  `web` applies migrations, then serves with gunicorn; static files are served by WhiteNoise
  with hashed names. `/health/` answers `ok` while the database and the cache do.
- **Behind the tunnel:** `retroplatinas.settings.prod` trusts Cloudflare's `X-Forwarded-Proto`
  for HTTPS and `CF-Connecting-IP` for the client's address (login throttling and the logs
  key on it), which holds only while `web` publishes no port.
- **Logs:** every service logs to journald, kept for the 90 days the privacy policy promises; see
  [Reading the logs](#reading-the-logs), which also sets that retention.

### Reading the logs

Every container logs to journald, which keeps the lines when a deploy removes and recreates a
container. As the host user that runs the site (containers are named
`<project>_<service>_1`, here with `-p retroplatinas-prod`):

```bash
journalctl --user CONTAINER_NAME=retroplatinas-prod_web_1 --since "1 hour ago"  # the site
journalctl --user CONTAINER_NAME=retroplatinas-prod_web_1 -f                    # follow it
journalctl --user CONTAINER_NAME=retroplatinas-prod_tunnel_1 --since today      # the tunnel
```

Each line of the site is `<time> <level> <channel> <fields>`, its fields `key=value` pairs (a
value with a space is quoted, `-` is no value, control characters are escaped, and a value is cut
at 128 characters):

| Channel | What | Fields |
| --- | --- | --- |
| `retroplatinas.access` | One line per request, except static files, images and `/health/` | `method`, `path` (an emailed link's token shows as `<token>`), `status`, `ms`, `ip`, `user` (signed in), `r` and `u` (the emulator's action and claimed user), `ua` |
| `retroplatinas.security` | Security events, below | `event`, `ip` and `path` when a request caused it, then the event's own |
| `apps.*` | The site's own warnings and errors | |
| `django.*`, `gunicorn.*` | Server errors with their traceback, CSRF refusals, worker restarts | |

| Event | Level | When |
| --- | --- | --- |
| `login_succeeded`, `login_failed` | INFO, WARNING | A password login on the site, the admin or the emulator (`path` says which) |
| `login_locked` | WARNING | A login or password check refused by the failed-login limits |
| `password_check_failed` | WARNING | A wrong current password when changing it or deleting the account |
| `password_changed`, `password_reset_requested`, `password_reset_completed` | INFO | |
| `account_registered`, `registration_email_taken`, `email_verified`, `account_deleted` | INFO | `account_deleted` names the account before it is anonymized |
| `email_throttled` | WARNING | An email the send limits refused |
| `progress_reset` | INFO | A player deleted their own unlocks (`game`, `achievement`) |
| `api_token_rejected` | WARNING | An emulator request with an unknown token, or with another user's (`token_owner`) |
| `anticheat_flagged` | WARNING | A `SuspiciousActivity` row, with its detail |
| `developer_role_granted` | INFO | Staff approved a developer application (`by`) |

No line holds a password, a token or an email address. Some searches (`-o cat` drops journald's
own prefix):

```bash
web="journalctl --user CONTAINER_NAME=retroplatinas-prod_web_1 -o cat"
$web --since yesterday | grep 'WARNING retroplatinas.security'  # security warnings of a day
$web | grep -F 'ip=203.0.113.7 '                                 # everything one address did
$web | grep -E 'user=alice( |$)'                                # everything one account did
$web --since today | grep -A30 ' ERROR '                         # errors, with their traceback
```

**Retention.** The privacy policy promises the lines are deleted after 90 days. journald's limits
are host-wide and need root: in `/etc/systemd/journald.conf.d/retention.conf`

```ini
[Journal]
MaxRetentionSec=90day
# Journal files are deleted whole: one per day keeps the deletion within a day of the 90.
MaxFileSec=1day
```

then `systemctl restart systemd-journald`. A size cap (`SystemMaxUse`) also drops the oldest lines
once reached; check with `journalctl --disk-usage` that it holds 90 days.

## Troubleshooting

### `podman-compose up` fails: `--userns and --pod cannot be set together`

podman-compose 1.x creates a pod by default, which is incompatible with the
`userns_mode: keep-id` this project uses. Pass `--in-pod=false` on every `up`
(already shown in the commands above):

```bash
podman-compose --in-pod=false up --build
```

### SELinux: permission denied on bind mounts

Fedora uses SELinux in Enforcing mode. The `compose.yml` already adds `:Z` to bind mounts,
which relabels the directory automatically. If you still get a permission error:

```bash
# Check SELinux context of the directory
ls -lZ .

# Relabel manually if needed
chcon -Rt svirt_sandbox_file_t .
```

### Ownership of files created by the container

The container uses `userns_mode: keep-id`, which maps your host UID into the container.
Files created inside the container will appear with your user's ownership on the host.

If you run into ownership issues, verify your UID matches what Podman is using:

```bash
podman-compose exec web id
```

### Port 8000 already in use

```bash
# Check which process is using it
ss -tlnp | grep 8000
# Change the port in compose.yml: "8001:8000"
```

### Container `web` restarting in a loop

```bash
# View full logs
podman-compose logs web

# Common cause: db or redis not ready yet
# The compose already uses healthchecks, but on slow hardware you may need more retries
```
