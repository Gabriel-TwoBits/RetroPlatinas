"""Named save states, each derived from a cold boot by scripted navigation and cached.

No state is hand-made: `load(emu, name)` restores it from `.cache/achievement-harness/states/` or
derives it from its parent recipe, down to a cold boot. The cache directory is named after the core
build and a digest of RECIPE_SOURCES, so a new core build or an edited recipe, navigation move or
plan derives afresh instead of reusing a state a fresh checkout could no longer derive.
`fresh=True` re-derives anyway.

    python achievement-authoring/harness/states.py [--core CORE] [--fresh] [NAME ...]
"""

import argparse
import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass

import navigation
import plan as plans
from harness import CORE_DEFAULTS, DEFAULT_CORE, SHORT_HASH_CHARS, Emu
from probes import (
    CHECKPOINT_ID,
    LEVELS_UNLOCKED,
    LID_BOULDER_DASH,
    LID_BOULDERS,
    LID_CASTLE_MACHINERY,
    LID_CORTEX_POWER,
    LID_FUMBLING_IN_THE_DARK,
    LID_GENERATOR_ROOM,
    LID_HEAVY_MACHINERY,
    LID_HOG_WILD,
    LID_JAWS_OF_DARKNESS,
    LID_JUNGLE_ROLLERS,
    LID_KOALA_KONG,
    LID_LIGHTS_OUT,
    LID_NATIVE_FORTRESS,
    LID_NEO_CORTEX,
    LID_NITRUS_BRIO,
    LID_NSANITY_BEACH,
    LID_PAPU_PAPU,
    LID_PINSTRIPE,
    LID_RIPPER_ROO,
    LID_ROAD_TO_NOWHERE,
    LID_ROLLING_STONES,
    LID_SLIPPERY_CLIMB,
    LID_SUNSET_VISTA,
    LID_TEMPLE_RUINS,
    LID_THE_GREAT_GATE,
    LID_THE_GREAT_HALL,
    LID_THE_HIGH_ROAD,
    LID_THE_LAB,
    LID_THE_LOST_CITY,
    LID_TOXIC_WASTE,
    LID_UP_THE_CREEK,
    LID_UPSTREAM,
    LID_WHOLE_HOG,
    NO_CHECKPOINT,
    RESPAWN_COUNT,
    aku_level,
    player_fruit,
)
from provision import HARNESS_DIR, PLANS_DIR, SHIM_SOURCE, STATES_DIR

STAGE_CLEAR_SETTLE_FRAMES = 60
NAME_COLUMN_WIDTH = 24
FIRST_MAP_INDEX = 0
# Map stages up to Rolling Stones (cursor 6), the last of the level achievements.
MAP_STAGES_UNLOCKED = 7
# The community's password for the Koala Kong save point (crashbandicoot.fandom.com/wiki/Password,
# StrategyWiki Crash_Bandicoot/Secrets). Measured: it unlocks the map up to Koala Kong (17 stages),
# with no gem and no key, and opens the map on Koala Kong. No RAM write.
WUMPA_ISLAND_PASSWORD = "XOOOXSXS"
WUMPA_ISLAND_STAGES_UNLOCKED = 17
# The community's "skip to the third island" password (StrategyWiki Crash_Bandicoot/Secrets).
# Measured: the map up to Slippery Climb (24 stages), Heavy Machinery's gem, no key.
CORTEX_ISLAND_PASSWORD = "TTTTOXTTXXTOSOXTTOSXXSTT"
CORTEX_ISLAND_STAGES_UNLOCKED = 24
# The community's password for The Lab's save point (crashbandicoot.fandom.com/wiki/The_Lab).
# Measured: the map up to The Lab (29 stages), 21 gems, no key.
THE_LAB_PASSWORD = "TTTSXXOXXSOXXXXOSTSOOSST"
THE_LAB_STAGES_UNLOCKED = 29
# The community's 100% password, every stage, gem and key (crashbandicoot.fandom.com/wiki/Password,
# psxdatacenter.com/games/U/C/SCUS-94900.html). Measured: the map with all 31 stages and both
# secret stages' paths, all 26 gems and both keys.
ALL_GEMS_PASSWORD = "TTTTXSTTTTSXTOTTTOSTXXXX"
ALL_GEMS_STAGES_UNLOCKED = 31
# Farming N. Sanity Beach: its clearing plan, replayed up to a point, then a quit and a re-entry,
# which commits what was collected and brings the crates back.
# The plan breaks the stage's first Aku Aku crate at frame 2229.
FIRST_MASK_ROUTE_FRAMES = 2320
FARMED_MASKS = 2
# The plan's 20th Wumpa lands at frame 6087; the second pass collects 16 of them.
WUMPA_ROUTE_FRAMES = 6100
WUMPA_FARM_PASSES = 2
FARMED_WUMPA = 36
# Longer than navigation.QUIT_STAND_FRAMES; the plans searched from the farmed states depend on it.
FARM_STAND_FRAMES = 120
# Dying after a checkpoint: seeded random macros of the stage's heading, deterministic on the
# interpreter, so a plan searched from the respawn replays after the same death.
CHECKPOINT_DEATH_SEED = 1
# Dying before any checkpoint: on N. Sanity Beach this seed dies near the start, which restarts
# the stage with every box back and the box count at 0. Random play finds no death at all in
# The Great Gate, so the restart state exists only for the stages given a seed.
NSANITY_BEACH_EARLY_DEATH_SEED = 2
DEATH_TIMEOUT_SEGMENTS = 900
NITRUS_BRIO_DEATHS_HEALTH_LEFT = 2


@dataclass(frozen=True)
class Stage:
    name: str  # prefix of its states, plan and scenarios
    level_id: int  # c1 LID, what `0x6188D` reads inside the stage
    map_index: int  # map cursor (`0x619C5`) on the stage
    heading: str  # plan.HEADINGS key: the way the stage runs on screen
    early_death_seed: int | None = None  # dies before any checkpoint (`early_death_restart`)
    # The map state the stage is entered from; None: `map` for the first stage, else `map-unlocked`.
    map_state: str | None = None
    # False where Crash cannot stand still (Hog Wild's hog runs on by itself, into the hazards).
    can_idle: bool = True
    # Extra lives in reach of the start (Castle Machinery): deaths need not bring the count low.
    extra_lives_at_start: bool = False
    # A boss fight where Crash can die after the boss's last health is lost, restarting the fight.
    can_die_after_last_hit: bool = False
    # The boss's whole health its deaths scenario dies at: one hit from defeat, but on Nitrus Brio
    # the searched win's last stomp takes his last two 3 frames apart (one bounce).
    deaths_health_left: int = 1

    @property
    def start(self):
        return f"{self.name}-start"

    @property
    def clear(self):
        return f"{self.name}-clear"

    @property
    def plan_path(self):
        return self.goal_plan_path("clear")

    def goal_plan_path(self, goal):
        """`plans/<stage>-<goal>.json`: a searched route to the goal (explore.GOALS)."""
        return PLANS_DIR / f"{self.name}-{goal}.json"

    @property
    def checkpoint_respawn(self):
        """The stage after its checkpoint route and a death: the player back at the checkpoint."""
        return f"{self.name}-checkpoint-respawn"

    @property
    def checkpoint_clear_plan_path(self):
        """A clear searched from `checkpoint_respawn`."""
        return PLANS_DIR / f"{self.name}-checkpoint-clear.json"

    @property
    def early_death_restart(self):
        """The stage after a death before any checkpoint: the player back at its start."""
        return f"{self.name}-early-death-restart"

    @property
    def early_death_clear_plan_path(self):
        """A clear searched from `early_death_restart`."""
        return PLANS_DIR / f"{self.name}-early-death-clear.json"

    @property
    def deepest_plan_path(self):
        """A failed search's furthest alive route (`done: false`), where deaths are played."""
        return PLANS_DIR / f"{self.name}-deepest.json"


STAGES = (
    Stage("nsanity-beach", LID_NSANITY_BEACH, 0, "up", NSANITY_BEACH_EARLY_DEATH_SEED),
    Stage("jungle-rollers", LID_JUNGLE_ROLLERS, 1, "up"),
    Stage("the-great-gate", LID_THE_GREAT_GATE, 2, "right"),
    Stage("boulders", LID_BOULDERS, 3, "down"),
    Stage("upstream", LID_UPSTREAM, 4, "up"),
    Stage("rolling-stones", LID_ROLLING_STONES, 6, "up"),
    Stage("hog-wild", LID_HOG_WILD, 7, "up", map_state="map-password", can_idle=False),
    Stage("native-fortress", LID_NATIVE_FORTRESS, 8, "up", map_state="map-password"),
    Stage("up-the-creek", LID_UP_THE_CREEK, 9, "up", map_state="map-password"),
    Stage("the-lost-city", LID_THE_LOST_CITY, 11, "up", map_state="map-password"),
    Stage("temple-ruins", LID_TEMPLE_RUINS, 12, "up", map_state="map-password"),
    Stage("road-to-nowhere", LID_ROAD_TO_NOWHERE, 13, "up", map_state="map-password"),
    Stage("boulder-dash", LID_BOULDER_DASH, 14, "down", map_state="map-password"),
    Stage("sunset-vista", LID_SUNSET_VISTA, 15, "up", map_state="map-password"),
    Stage("heavy-machinery", LID_HEAVY_MACHINERY, 17, "up", map_state="map-password-cortex"),
    Stage("cortex-power", LID_CORTEX_POWER, 18, "up", map_state="map-password-cortex"),
    Stage("generator-room", LID_GENERATOR_ROOM, 19, "up", map_state="map-password-cortex"),
    Stage("toxic-waste", LID_TOXIC_WASTE, 20, "up", map_state="map-password-cortex"),
    Stage("the-high-road", LID_THE_HIGH_ROAD, 22, "up", map_state="map-password-cortex"),
    Stage("slippery-climb", LID_SLIPPERY_CLIMB, 23, "up", map_state="map-password-cortex"),
    Stage("lights-out", LID_LIGHTS_OUT, 24, "up", map_state="map-password-lab"),
    Stage("jaws-of-darkness", LID_JAWS_OF_DARKNESS, 25, "up", map_state="map-password-lab"),
    Stage(
        "castle-machinery",
        LID_CASTLE_MACHINERY,
        26,
        "up",
        map_state="map-password-lab",
        extra_lives_at_start=True,
    ),
    Stage("the-lab", LID_THE_LAB, 28, "up", map_state="map-password-lab"),
    # Its deaths walk sideways off the platform: walking up leaves through the arch, a clear.
    Stage("the-great-hall", LID_THE_GREAT_HALL, 29, "right", map_state="map-password-all"),
    # The secret stages, off the path (navigation.SECRET_STAGE_BRANCHES); their keys come with the
    # 100% password. Whole Hog is a hog ride, like Hog Wild.
    Stage("fumbling-in-the-dark", LID_FUMBLING_IN_THE_DARK, 31, "up", map_state="map-password-all"),
    Stage("whole-hog", LID_WHOLE_HOG, 32, "up", map_state="map-password-all", can_idle=False),
)
# Boss fights on the map path of STAGES, entered only to judge what they show and fire.
BOSS_FIGHTS = (
    Stage("papu-papu", LID_PAPU_PAPU, 5, "up"),
    Stage(
        "ripper-roo",
        LID_RIPPER_ROO,
        10,
        "up",
        map_state="map-password",
        can_die_after_last_hit=True,
    ),
    Stage("koala-kong", LID_KOALA_KONG, 16, "up", map_state="map-password"),
    Stage("pinstripe", LID_PINSTRIPE, 21, "up", map_state="map-password-cortex"),
    Stage(
        "nitrus-brio",
        LID_NITRUS_BRIO,
        27,
        "up",
        map_state="map-password-lab",
        deaths_health_left=NITRUS_BRIO_DEATHS_HEALTH_LEFT,
    ),
    Stage("neo-cortex", LID_NEO_CORTEX, 30, "up", map_state="map-password-all"),
)
# Every file that decides what a derived state holds, clearing plans included.
RECIPE_SOURCES = (
    HARNESS_DIR / "states.py",
    HARNESS_DIR / "navigation.py",
    HARNESS_DIR / "probes.py",
    HARNESS_DIR / "plan.py",
    HARNESS_DIR / "harness.py",
    SHIM_SOURCE,
    *sorted(PLANS_DIR.glob("*.json")),
)

_derived_this_process = set()


@dataclass(frozen=True)
class Recipe:
    parent: str | None  # None: derived from a cold boot
    derive: Callable
    about: str


def _unlock_map(emu):
    """Pokes the unlocked-stage count, then enters and quits a stage so the map reloads with it.

    The only RAM write the harness makes: it reaches a stage, and every clear is still played.
    """
    emu.write_u32(LEVELS_UNLOCKED, MAP_STAGES_UNLOCKED)
    navigation.enter_stage(emu)
    navigation.pause_and_quit(emu)


def _password_map(password, stages_unlocked):
    """The map a password loads, checked by the stages it unlocks."""

    def derive(emu):
        navigation.boot_to_password_map(emu, password)
        if emu.s32(LEVELS_UNLOCKED) != stages_unlocked:
            raise RuntimeError(
                f"password {password} unlocked {emu.s32(LEVELS_UNLOCKED)} stages, "
                f"not {stages_unlocked}"
            )
        else:
            pass  # The map the password promises.

    return derive


def _enter(stage):
    def derive(emu):
        navigation.move_cursor_to(emu, stage.map_index)
        entered = navigation.enter_stage(emu)
        if entered != stage.level_id:
            raise RuntimeError(f"expected {stage.name} (lid {stage.level_id:#x}), got {entered:#x}")

    return derive


def _clear(stage):
    def derive(emu):
        plan = plans.load(stage.plan_path)
        if plan.start != stage.start:
            raise RuntimeError(f"{stage.plan_path.name} starts from {plan.start}")
        plans.replay(emu, plan)
        navigation.wait_for_stage_clear(emu, stage.plan_path.name)
        emu.step(STAGE_CLEAR_SETTLE_FRAMES)

    return derive


def _stage_recipes(stage):
    """`<stage>-start` and, when its plan is committed, `<stage>-clear`.

    N. Sanity Beach is the first stage of a new game; the others are entered from `map-unlocked`,
    or from the map state the stage names.
    """
    if stage.map_state is not None:
        parent = stage.map_state
    elif stage.map_index == FIRST_MAP_INDEX:
        parent = "map"
    else:
        parent = "map-unlocked"
    recipes = {
        stage.start: Recipe(
            parent, _enter(stage), f"{stage.name}, just after the player gains control"
        )
    }
    if stage.plan_path.is_file():
        recipes[stage.clear] = Recipe(
            stage.start,
            _clear(stage),
            f"Stage Clear screen after plans/{stage.plan_path.name}",
        )
    else:
        pass  # No clearing plan: no clear state, no clear scenario.
    if stage.goal_plan_path("checkpoint").is_file():
        recipes[stage.checkpoint_respawn] = Recipe(
            stage.start,
            _checkpoint_respawn(stage),
            f"{stage.name} respawned at the checkpoint of plans/{stage.name}-checkpoint.json",
        )
    else:
        pass  # No checkpoint route: no respawn state.
    if stage.early_death_seed is not None:
        recipes[stage.early_death_restart] = Recipe(
            stage.start,
            _early_death_restart(stage),
            f"{stage.name} restarted after a death before any checkpoint",
        )
    else:
        pass  # No seed known to die before a checkpoint: no restart state.
    return recipes


def die_by_random_play(emu, stage, seed):
    """Seeded random macros of the stage's heading until a respawn, then the player's control."""
    rng = random.Random(seed)
    names = plans.HEADINGS[stage.heading]
    before = emu.s32(RESPAWN_COUNT)
    for _ in range(DEATH_TIMEOUT_SEGMENTS):
        if emu.s32(RESPAWN_COUNT) != before:
            break
        for frames, buttons in plans.MACROS[rng.choice(names)]:
            emu.step(frames, buttons)
    else:
        raise TimeoutError(f"no death in {stage.name} after {DEATH_TIMEOUT_SEGMENTS} segments")
    navigation.wait_until(
        emu, navigation.playing_a_stage, navigation.LOAD_TIMEOUT_FRAMES, "control after a respawn"
    )
    emu.step(navigation.CONTROL_SETTLE_FRAMES)


def _early_death_restart(stage):
    def derive(emu):
        die_by_random_play(emu, stage, stage.early_death_seed)
        if emu.s32(CHECKPOINT_ID) != NO_CHECKPOINT:
            raise RuntimeError(f"{stage.name}: the early death came after a checkpoint")
        else:
            pass  # Restarted from the stage's start.

    return derive


def _checkpoint_respawn(stage):
    def derive(emu):
        plans.replay(emu, plans.load(stage.goal_plan_path("checkpoint")))
        die_by_random_play(emu, stage, CHECKPOINT_DEATH_SEED)

    return derive


def _farm(route_frames, passes, probe, expected, what):
    """`passes` times: the beach's clearing plan up to `route_frames`, a stand, a quit and a
    re-entry; then `probe` must read `expected`, or the replay diverged.

    Real play, as a player farming crates would: nothing is written to RAM.
    """

    def derive(emu):
        plan = plans.load(STAGES[FIRST_MAP_INDEX].plan_path)
        route, frames = [], 0
        for run in plan.inputs:
            if frames >= route_frames:
                break
            route.append(run)
            frames += run[0]
        for _ in range(passes):
            for run_frames, mask in route:
                emu.run(run_frames, mask)
            emu.step(FARM_STAND_FRAMES)
            navigation.pause_and_quit(emu)
            navigation.enter_stage(emu)
        if probe(emu) != expected:
            raise RuntimeError(f"expected {expected} {what} after farming, got {probe(emu)}")

    return derive


RECIPES = {
    "map": Recipe(None, navigation.boot_to_map, "island map after NEW GAME, on N. Sanity Beach"),
    "map-unlocked": Recipe(
        "map",
        _unlock_map,
        f"island map with {MAP_STAGES_UNLOCKED} stages unlocked by a RAM poke",
    ),
    "map-password-all": Recipe(
        None,
        _password_map(ALL_GEMS_PASSWORD, ALL_GEMS_STAGES_UNLOCKED),
        f"island map with every stage, gem and key, loaded by the password {ALL_GEMS_PASSWORD}",
    ),
    "map-password-lab": Recipe(
        None,
        _password_map(THE_LAB_PASSWORD, THE_LAB_STAGES_UNLOCKED),
        f"island map up to The Lab, loaded by the password {THE_LAB_PASSWORD}",
    ),
    "map-password-cortex": Recipe(
        None,
        _password_map(CORTEX_ISLAND_PASSWORD, CORTEX_ISLAND_STAGES_UNLOCKED),
        f"island map up to Slippery Climb, loaded by the password {CORTEX_ISLAND_PASSWORD}",
    ),
    "map-password": Recipe(
        None,
        _password_map(WUMPA_ISLAND_PASSWORD, WUMPA_ISLAND_STAGES_UNLOCKED),
        f"island map up to Koala Kong, loaded by the password {WUMPA_ISLAND_PASSWORD}",
    ),
}
for _stage in (*STAGES, *BOSS_FIGHTS):
    RECIPES.update(_stage_recipes(_stage))
RECIPES["nsanity-beach-two-masks"] = Recipe(
    STAGES[FIRST_MAP_INDEX].start,
    _farm(FIRST_MASK_ROUTE_FRAMES, FARMED_MASKS, aku_level, FARMED_MASKS, "Aku Aku masks"),
    f"N. Sanity Beach re-entered with {FARMED_MASKS} Aku Aku masks farmed from its first crate",
)
RECIPES["nsanity-beach-farmed-wumpa"] = Recipe(
    STAGES[FIRST_MAP_INDEX].start,
    _farm(WUMPA_ROUTE_FRAMES, WUMPA_FARM_PASSES, player_fruit, FARMED_WUMPA, "Wumpa"),
    f"N. Sanity Beach re-entered with {FARMED_WUMPA} Wumpa farmed by its clearing route",
)


def build_dir(emu):
    """States of one core build: another build may not load them, let alone replay them."""
    build = "".join(c if c.isalnum() else "-" for c in emu.core_version)
    return STATES_DIR / emu.core_name / build


def recipes_dir(emu):
    """Derived states of one core build and one version of RECIPE_SOURCES."""
    sources = hashlib.sha256()
    for path in RECIPE_SOURCES:
        sources.update(path.read_bytes())
    return build_dir(emu) / f"recipes-{sources.hexdigest()[:SHORT_HASH_CHARS]}"


def load(emu, name, fresh=False):
    """Restores state `name` on `emu`, deriving it (and its parents) first when not cached.

    `fresh` re-derives every state of the chain not yet derived by this process. A derived
    state is saved and then loaded back, so a run continues from the same restored emulation
    whether the state came from the cache or was derived moments ago.
    """
    if name not in RECIPES:
        raise ValueError(f"unknown state {name!r}; derivable states: {sorted(RECIPES)}")
    target = recipes_dir(emu) / f"{name}.state"
    if target.is_file() and (not fresh or name in _derived_this_process):
        emu.load_state(target)
        return target
    recipe = RECIPES[name]
    if recipe.parent is not None:
        load(emu, recipe.parent, fresh)
    elif not emu.pristine:
        raise RuntimeError(f"{name} derives from a cold boot: load it on a fresh emulator")
    else:
        pass  # A freshly booted emulator is the cold-boot parent.
    recipe.derive(emu)
    emu.save_state(target)
    emu.load_state(target)
    _derived_this_process.add(name)
    return target


def digest(target):
    return hashlib.sha256(target.read_bytes()).hexdigest()[:SHORT_HASH_CHARS]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Derive (or re-derive) named states.")
    parser.add_argument("names", nargs="*", default=list(RECIPES), metavar="NAME")
    parser.add_argument("--core", default=DEFAULT_CORE, choices=sorted(CORE_DEFAULTS))
    parser.add_argument("--fresh", action="store_true", help="ignore cached states")
    args = parser.parse_args()
    emu = Emu(core=args.core).load()
    print(f"{emu.core_version}, rcheevos {emu.rcheevos_version}")
    for state_name in args.names:
        derived = load(emu, state_name, fresh=args.fresh)
        print(
            f"{state_name:{NAME_COLUMN_WIDTH}} {digest(derived)}  {RECIPES[state_name].about}",
            flush=True,
        )
