"""Go-Explore search for an input plan that reaches a goal in a stage or a boss fight.

An archive maps cells (player position and the goal's score) to compressed save states; each
iteration restores a rarely chosen cell and plays random 16-frame macros (the stage's
plan.HEADINGS set) from it. A rollout wins when the goal is reached (GOALS: the stage cleared, a
clear without a Wumpa, the Wumpa count wrapping at 100, a third Aku Aku mask, a clear the game
rewards with the stage's gem, a checkpoint crate broken, the boss fight won); a death, a level
change that is not the clear (a bonus round), or a move the goal forbids ends it. A goal that
farms also plays QUIT_MOVE now and then: stand, quit from the pause menu and enter the stage
again, which commits the player's Wumpa and masks and brings the stage's items back, as a player
farming them would. The winning plan starts from a derivable state (the stage's start, or
`--from`), so it replays on any checkout running the core build it records (a quit is kept as the
inputs it took).
Progress is logged every LOG_EVERY iterations, with a screenshot of the best cell (highest score,
then deepest), and that cell's route is saved every CHECKPOINT_SECONDS under
CHECKPOINTS_DIR (`done: false`), so a shutdown does not lose a long search's progress.

    python achievement-authoring/harness/explore.py STAGE [--goal G] [--from STATE] [--out PLAN]
        [--minutes M] [--seed N]
"""

import argparse
import random
import sys
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import achievements
import navigation
import plan as plans
import states
from harness import SECONDS_PER_MINUTE, Emu, mask_of
from probes import (
    CHECKPOINT_ID,
    DISPLAY_FLAGS_NORMAL,
    FIXED_POINT_SHIFT,
    GAME_STATE,
    GAME_STATE_LEVEL_WON,
    GAME_STATE_STAGE_CLEARED,
    LEVEL_ID,
    LID_GAME_WON,
    LID_STAGE_CLEAR,
    NEXT_DISPLAY_FLAGS,
    NO_CHECKPOINT,
    PLAYER_POINTER,
    PLAYER_POSITION_OFFSETS,
    RESPAWN_COUNT,
    STAGE_ID,
    aku_level,
    boss_health,
    boss_health_at,
    boss_object,
    box_count,
    has_gem,
    player_fruit,
)
from provision import CHECKPOINTS_DIR, SHOTS_DIR

CELL_SHIFT = 19
BOSS_TIME_CELL_SEGMENTS = 8  # 128 frames
# 128 units of 24.8 height: Crash on Nitrus Brio's fallen pillars, not on the floor, is a cell of
# its own (CELL_SHIFT's 2048 units hold the whole climb).
BOSS_HEIGHT_CELL_SHIFT = 15
HEIGHT_AXIS = 1  # PLAYER_POSITION_OFFSETS: x, y, z
# Koala Kong's health read flickers for single frames to other objects' words (measured: 0x300,
# 0x100, 0x39001A while he is at 3), so a boss's health counts once it holds this long.
BOSS_HEALTH_HELD_FRAMES = 30
FIXED_POINT_FRACTION = (1 << FIXED_POINT_SHIFT) - 1  # the fraction bits of a 24.8 value
ROLLOUT_SEGMENTS = 40
REPEAT_PROBABILITY = 0.7
DEATH_CONFIRM_FRAMES = 300
MAX_CELLS_WITH_STATE = 700
DEFAULT_ITERATIONS = 20000
DEFAULT_MINUTES = 45
DEFAULT_SEED = 1
LOG_EVERY = 50
CHECKPOINT_SECONDS = 300  # a shutdown loses at most this much of a search
ITERATION_DIGITS = 5
COMPRESSION_LEVEL = 1
POSITION_BYTES = 4
SIGN_BIT = 1 << 31
WORD_RANGE = 1 << 32
SELECTION_EXPONENT = 0.5
# Share of rollouts started from the FRONTIER_CELLS deepest cells: a hard obstacle (a boulder
# chase, a timed jump) is only passed from the frontier, which uniform picking rarely revisits.
FRONTIER_PROBABILITY = 0.5
FRONTIER_CELLS = 5
DEAD = "dead"
CLEARED = "cleared"
ELSEWHERE = "elsewhere"
REACHED = "reached"
FORBIDDEN = "forbidden"
STUCK = "stuck"  # a quit that never reached the map (SELECT ignored mid-air)
QUIT_MOVE = "quit-and-reenter"
QUIT_PROBABILITY = 0.02  # per segment: a quit costs about a thousand frames of menus and loading
CLEAR_GOAL = "clear"
# A clear shows Stage Clear, or goes straight to the map after a death past a checkpoint.
CLEARED_STATES = (GAME_STATE_STAGE_CLEARED, GAME_STATE_LEVEL_WON)
# Levels a clear loads: Stage Clear, and the ending a won Neo Cortex fight plays.
CLEARED_LEVELS = (LID_STAGE_CLEAR, LID_GAME_WON)
AKU_INVINCIBLE_LEVEL = achievements.collectible_seed().AKU_INVINCIBLE_LEVEL
# From the clear to the gem landing on the Stage Clear screen: about 370 frames on N. Sanity Beach.
GEM_AWARD_TIMEOUT_FRAMES = 900


@dataclass(frozen=True)
class Goal:
    about: str
    score: Callable  # Runner -> int; a cell key, and the frontier favours the highest
    check: Callable  # Runner -> REACHED, FORBIDDEN or None, after every frame
    clear_wins: bool  # the stage's clear is the goal; otherwise it ends the rollout
    farms: bool = False  # QUIT_MOVE is played: the goal's items come back on re-entry
    confirm: Callable | None = None  # Runner -> bool, after a winning clear: whether it counts
    # Segments per time cell, or None: a boss arena holds few positions, and its attacks come in
    # timed waves, so the fight's progress is also how long Crash has lasted.
    time_cell_segments: int | None = None
    # The height's cell shift: a boss is hit from a ledge a few units above the floor.
    height_cell_shift: int = CELL_SHIFT


def no_score(_runner):
    return 0


def nothing_to_check(_runner):
    return None


def fruit_score(runner):
    return runner.fruit or 0


def fruit_wrapped(runner):
    """The player's Wumpa count went down: it passed 100 and became an extra life."""
    if runner.fruit is not None and runner.previous_fruit is not None:
        if runner.fruit < runner.previous_fruit:
            return REACHED
        return None
    return None


def fruit_collected(runner):
    if runner.fruit is not None and runner.fruit != runner.start_fruit:
        return FORBIDDEN
    return None


def aku_score(runner):
    return aku_level(runner.emu) or 0


def aku_invincible(runner):
    return REACHED if aku_score(runner) >= AKU_INVINCIBLE_LEVEL else None


def box_score(runner):
    return box_count(runner.emu)


def gem_awarded(runner):
    """Plays on from the clear, without input, until the Stage Clear screen hands out the gem of
    the stage under the map cursor (the game's own verdict on every box in one run), or not."""
    map_index = runner.emu.u8(STAGE_ID)
    for _ in range(GEM_AWARD_TIMEOUT_FRAMES):
        if has_gem(runner.emu, map_index):
            return True
        runner.emu.run(1, 0)
    return False


def checkpoint_reached(runner):
    return REACHED if runner.emu.s32(CHECKPOINT_ID) != NO_CHECKPOINT else None


def boss_reading(runner):
    """The boss's health this frame, read at the fight's first boss object (the chain loses
    Nitrus Brio's monster to the falling pillars), or None when it is no reading: no boss object, a
    health that is not whole (Ripper Roo's reads 0x002 for one frame on a hit that leaves him at
    1), or 0 (a fight really won is the goal itself, its exit). A death ends the rollout before a
    respawn reuses the object."""
    health = boss_health_at(runner.emu, runner.start_boss_object)
    if not health or health & FIXED_POINT_FRACTION:
        return None
    return health


def boss_hits(runner):
    """Whole health points the boss lost since the fight started, by the last health that held
    BOSS_HEALTH_HELD_FRAMES frames: Koala Kong's read flickers to other objects' words."""
    if runner.start_boss_health is None or runner.held_boss_health is None:
        return 0
    return (runner.start_boss_health - runner.held_boss_health) >> FIXED_POINT_SHIFT


GOALS = {
    CLEAR_GOAL: Goal("clear the stage", no_score, nothing_to_check, clear_wins=True),
    "no-wumpa": Goal(
        "clear the stage without collecting a Wumpa", no_score, fruit_collected, clear_wins=True
    ),
    "wumpa": Goal(
        "wrap the Wumpa count at 100", fruit_score, fruit_wrapped, clear_wins=False, farms=True
    ),
    "aku": Goal(
        "hold three Aku Aku masks", aku_score, aku_invincible, clear_wins=False, farms=True
    ),
    "gem": Goal(
        "clear the stage with the gem: every box in one run",
        box_score,
        nothing_to_check,
        clear_wins=True,
        confirm=gem_awarded,
    ),
    "checkpoint": Goal("break a checkpoint crate", no_score, checkpoint_reached, clear_wins=False),
    # The fight won: it leaves for the map (game state 0x300). The boss's health reaching 0 is not
    # enough: a death before the fight leaves restarts it (scenario `<boss>-death-after-last-hit`).
    "boss": Goal(
        "beat the boss",
        boss_hits,
        nothing_to_check,
        clear_wins=True,
        time_cell_segments=BOSS_TIME_CELL_SEGMENTS,
        height_cell_shift=BOSS_HEIGHT_CELL_SHIFT,
    ),
}


def runs_of(masks):
    """Per-frame button masks -> [[frames, button_mask], ...], a run per unchanged mask."""
    runs = []
    for mask in masks:
        if runs and runs[-1][1] == mask:
            runs[-1][0] += 1
        else:
            runs.append([1, mask])
    return runs


class Runner:
    """Plays frames in a stage and reports a death, the clear, another level loading, or what the
    goal checks."""

    def __init__(self, emu, goal):
        self.emu = emu
        self.goal = goal
        self.respawns = emu.s32(RESPAWN_COUNT)
        self.level_id = emu.u8(LEVEL_ID)
        self.start_fruit = player_fruit(emu)
        self.start_boss_health = boss_health(emu)
        self.start_boss_object = boss_object(emu)
        self.held_boss_health = self.boss_health_now = self.start_boss_health
        self.boss_health_streak = 0
        self.fruit = self.previous_fruit = self.start_fruit

    def sync(self, held_boss_health):
        """After a restore: the counters the goal compares frame to frame restart from here, and
        the boss's held health is the one recorded with the state (a single read may flicker)."""
        self.fruit = self.previous_fruit = player_fruit(self.emu)
        self.boss_health_now = boss_reading(self)
        self.held_boss_health = held_boss_health
        self.boss_health_streak = 0

    def track_boss_health(self):
        reading = boss_reading(self)
        if reading is None or reading != self.boss_health_now:
            self.boss_health_now, self.boss_health_streak = reading, 0
        else:
            self.boss_health_streak += 1
        if self.boss_health_now is not None and self.boss_health_streak >= BOSS_HEALTH_HELD_FRAMES:
            self.held_boss_health = self.boss_health_now
        else:
            pass  # Not held long enough: the last held health stands.

    def position(self):
        coordinates = []
        for offset in PLAYER_POSITION_OFFSETS:
            value = self.emu.deref(PLAYER_POINTER, offset, size=POSITION_BYTES) or 0
            coordinates.append(value - WORD_RANGE if value & SIGN_BIT else value)
        return coordinates

    def outcome(self):
        """CLEARED, DEAD (respawned), ELSEWHERE (another level loaded), the goal's REACHED or
        FORBIDDEN, or None."""
        level_id = self.emu.u8(LEVEL_ID)
        if self.emu.u32(GAME_STATE) in CLEARED_STATES or level_id in CLEARED_LEVELS:
            return CLEARED
        if self.emu.s32(RESPAWN_COUNT) != self.respawns:
            return DEAD
        if level_id != self.level_id:
            return ELSEWHERE
        return self.goal.check(self)

    def frame(self, mask):
        """Runs one frame; the outcome, or DEAD on the death camera's first frame."""
        self.emu.run(1, mask)
        self.previous_fruit, self.fruit = self.fruit, player_fruit(self.emu)
        self.track_boss_health()
        outcome = self.outcome()
        if outcome is None and self.emu.u32(NEXT_DISPLAY_FLAGS) != DISPLAY_FLAGS_NORMAL:
            return DEAD
        return outcome

    def run_macro(self, macro):
        for frames, buttons in macro:
            mask = mask_of(buttons)
            for _ in range(frames):
                outcome = self.frame(mask)
                if outcome:
                    return outcome
        return None

    def confirm(self):
        """After the death camera flag moves: waits to tell a respawn from the stage ending."""
        for _ in range(DEATH_CONFIRM_FRAMES):
            self.emu.run(1, 0)
            outcome = self.outcome()
            if outcome in (CLEARED, DEAD, ELSEWHERE):
                return outcome
            else:
                pass  # The goal's own checks do not count on the way to a respawn.
        return DEAD

    def won(self, outcome):
        if outcome == REACHED:
            return True
        if outcome == CLEARED and self.goal.clear_wins:
            return self.goal.confirm is None or self.goal.confirm(self)
        return False

    def quit_and_reenter(self):
        """Stands, quits from the pause menu and enters the stage again from the map.

        Returns the outcome (None once back in control of the same stage) and the inputs every
        frame took, recorded so the plan replays them.
        """
        masks = []

        def record(emu):
            masks.append(emu.buttons)

        self.emu.frame_hooks.append(record)
        try:
            outcome = self.run_macro([(navigation.QUIT_STAND_FRAMES, [])])
            if outcome is None:
                navigation.pause_and_quit(self.emu)
                entered = navigation.enter_stage(self.emu)
                outcome = None if entered == self.level_id else ELSEWHERE
            else:
                pass  # Died or reached the goal while standing.
        except TimeoutError:
            outcome = STUCK
        finally:
            self.emu.frame_hooks.remove(record)
        self.respawns = self.emu.s32(RESPAWN_COUNT)  # the map resets the count
        self.sync(self.held_boss_health)
        return outcome, runs_of(masks)


class Explorer:
    def __init__(self, emu, goal, seed, macro_names, shot_dir, checkpoint=None):
        """`checkpoint(plan, quits)`, if any, gets the deepest route every CHECKPOINT_SECONDS."""
        self.emu = emu
        self.checkpoint = checkpoint
        self.runner = Runner(emu, goal)
        self.rng = random.Random(seed)
        self.macro_names = macro_names
        self.shot_dir = shot_dir
        self.moves = [*macro_names, QUIT_MOVE] if goal.farms else list(macro_names)
        self.archive = {}
        self._store(self._cell(), b"", ())

    def _cell(self, plan=b""):
        """Position cell, the time cell when the goal has one, then the goal's score: a higher
        score is a new cell at any position."""
        position = tuple(
            coordinate
            >> (self.runner.goal.height_cell_shift if axis == HEIGHT_AXIS else CELL_SHIFT)
            for axis, coordinate in enumerate(self.runner.position())
        )
        segments = self.runner.goal.time_cell_segments
        if segments is None:
            when = ()
        else:
            when = (len(plan) // segments,)
        return (*position, *when, self.runner.goal.score(self.runner))

    def _rank(self, cell):
        """Frontier order: the goal's score (the cell key's last field), then the plan's depth."""
        return (cell[-1], len(self.archive[cell]["plan"]))

    def _store(self, cell, plan, quits):
        """`plan`: indices into `moves`; `quits`: the recorded inputs of each QUIT_MOVE in it."""
        entry = self.archive.get(cell)
        if entry and len(entry["plan"]) <= len(plan):
            entry["seen"] += 1
            return
        state = zlib.compress(self.emu.snapshot(), COMPRESSION_LEVEL)
        chosen = entry["chosen"] if entry else 0
        seen = entry["seen"] + 1 if entry else 0
        self.archive[cell] = {
            "state": state,
            "plan": plan,
            "quits": quits,
            "chosen": chosen,
            "seen": seen,
            "held_boss_health": self.runner.held_boss_health,
        }
        if len(self.archive) > MAX_CELLS_WITH_STATE:
            # TRADEOFF: evicts the most-chosen cell outright; a disk-backed archive keeps them all.
            worst = max(self._evictable(), key=lambda c: self.archive[c]["chosen"])
            del self.archive[worst]

    def _evictable(self):
        """Cells below the best score, else every cell but the frontier: the frontier is the
        most chosen, and evicting it threw a boss search's best hits away (measured: 6 hits on
        Nitrus Brio fell back to 0 once the time cells filled the archive)."""
        best = max(cell[-1] for cell in self.archive)
        below = [cell for cell in self.archive if cell[-1] < best]
        if below:
            return below
        ranked = sorted(self.archive, key=self._rank, reverse=True)
        return ranked[FRONTIER_CELLS:]

    def _pick(self):
        cells = list(self.archive)
        if self.rng.random() < FRONTIER_PROBABILITY:
            cells.sort(key=self._rank, reverse=True)
            cells = cells[:FRONTIER_CELLS]
        else:
            pass  # Any cell, the rarely chosen and rarely seen ones first.
        weights = [
            (1 + self.archive[c]["chosen"]) ** -SELECTION_EXPONENT
            + (1 + self.archive[c]["seen"]) ** -SELECTION_EXPONENT
            for c in cells
        ]
        return self.rng.choices(cells, weights)[0]

    def rollout(self, cell):
        """Random moves from `cell`; returns the winning `(plan, quits)`, or None."""
        entry = self.archive[cell]
        entry["chosen"] += 1
        self.emu.restore(zlib.decompress(entry["state"]))
        self.runner.sync(entry["held_boss_health"])
        self.runner.respawns = self.emu.s32(RESPAWN_COUNT)
        plan = bytearray(entry["plan"])
        quits = entry["quits"]
        macro = self.rng.randrange(len(self.macro_names))
        for _ in range(ROLLOUT_SEGMENTS):
            if self.runner.goal.farms and self.rng.random() < QUIT_PROBABILITY:
                plan.append(self.moves.index(QUIT_MOVE))
                outcome, inputs = self.runner.quit_and_reenter()
                quits = (*quits, inputs)
            else:
                if self.rng.random() > REPEAT_PROBABILITY:
                    macro = self.rng.randrange(len(self.macro_names))
                else:
                    pass  # The previous macro plays again.
                plan.append(macro)
                outcome = self.runner.run_macro(plans.MACROS[self.macro_names[macro]])
            if outcome == DEAD:
                outcome = self.runner.confirm()
            if outcome is None:
                self._store(self._cell(plan), bytes(plan), quits)
            elif self.runner.won(outcome):
                return bytes(plan), quits
            elif outcome in (DEAD, ELSEWHERE, FORBIDDEN, CLEARED, STUCK):
                return None
            else:
                raise ValueError(f"unknown rollout outcome {outcome!r}")
        return None

    def run(self, iterations, seconds):
        """Rollouts until one reaches the goal (`(plan, quits)`), or None when out of budget."""
        started = saved_at = time.time()
        for iteration in range(iterations):
            won = self.rollout(self._pick())
            if won is not None:
                plan, quits = won
                print(
                    f"{self.runner.goal.about}: reached at iteration {iteration}, "
                    f"{len(plan)} moves, {len(quits)} quits",
                    flush=True,
                )
                return won
            now = time.time()
            elapsed = now - started
            if self.checkpoint is not None and now - saved_at >= CHECKPOINT_SECONDS:
                deepest = self.archive[self.deepest()]
                self.checkpoint(deepest["plan"], deepest["quits"])
                saved_at = now
            else:
                pass  # No checkpoint asked for, or not due yet.
            if iteration % LOG_EVERY == 0:
                self._report(iteration, elapsed)
            if elapsed > seconds:
                print(f"time box of {seconds:.0f}s spent at iteration {iteration}", flush=True)
                return None
        return None

    def deepest(self):
        """The best archived cell: the highest score, then the longest plan (the furthest the
        search got alive)."""
        return max(self.archive, key=self._rank)

    def inputs(self, plan, quits):
        """A plan's moves -> its names and its `[frames, button_mask]` inputs."""
        names, inputs = [], []
        recorded = iter(quits)
        for index in plan:
            name = self.moves[index]
            names.append(name)
            if name == QUIT_MOVE:
                inputs.extend(next(recorded))
            else:
                inputs.extend(plans.expand([name]))
        return names, inputs

    def _report(self, iteration, elapsed):
        deepest = self.deepest()
        entry = self.archive[deepest]
        print(
            f"it {iteration} cells {len(self.archive)} best score {deepest[-1]} "
            f"depth {len(entry['plan'])} quits {len(entry['quits'])} t={elapsed:.0f}s",
            flush=True,
        )
        self.emu.restore(zlib.decompress(self.archive[deepest]["state"]))
        self.emu.run(1, 0)
        self.emu.screenshot(self.shot_dir / f"it{iteration:0{ITERATION_DIGITS}d}.png")


def main():
    stages = {stage.name: stage for stage in (*states.STAGES, *states.BOSS_FIGHTS)}
    parser = argparse.ArgumentParser(description="Search an input plan that reaches a goal.")
    parser.add_argument("stage", choices=sorted(stages))
    parser.add_argument("--goal", default=CLEAR_GOAL, choices=sorted(GOALS))
    parser.add_argument(
        "--from",
        dest="start",
        choices=sorted(states.RECIPES),
        help="derivable state inside the stage to search from (default: the stage's start)",
    )
    parser.add_argument("--out", help="plan to write (default: the stage's plan for the goal)")
    parser.add_argument("--iterations", type=int, default=DEFAULT_ITERATIONS)
    parser.add_argument("--minutes", type=float, default=DEFAULT_MINUTES, help="wall-clock box")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()
    stage = stages[args.stage]
    start = args.start or stage.start
    emu = Emu().load()
    states.load(emu, start)
    macro_names = plans.HEADINGS[stage.heading]
    shot_dir = SHOTS_DIR / "explore" / f"{stage.name}-{args.goal}"

    def plan_of(moves, quits, done):
        names, inputs = explorer.inputs(moves, quits)
        return plans.Plan(
            start=start,
            core=emu.core_name,
            core_version=emu.core_version,
            done=done,
            macros=names,
            inputs=inputs,
        )

    checkpoint_path = CHECKPOINTS_DIR / f"{stage.name}-{args.goal}-s{args.seed}.json"

    def checkpoint(moves, quits):
        plans.save(plan_of(moves, quits, False), checkpoint_path)

    explorer = Explorer(emu, GOALS[args.goal], args.seed, macro_names, shot_dir, checkpoint)
    won = explorer.run(args.iterations, args.minutes * SECONDS_PER_MINUTE)
    out = Path(args.out) if args.out else stage.goal_plan_path(args.goal)
    if won is not None:
        best, quits = won
    elif args.goal == CLEAR_GOAL:
        # A failed search keeps its deepest alive route, a place mid-stage to die at.
        best, quits = explorer.archive[explorer.deepest()]["plan"], ()
        out = out.with_name(stage.deepest_plan_path.name)
    else:
        print(f"{GOALS[args.goal].about}: not reached; no plan written", flush=True)
        return 1
    plan = plan_of(best, quits, won is not None)
    print(f"plan written to {plans.save(plan, out)}; done={plan.done}", flush=True)
    return 0 if plan.done else 1


if __name__ == "__main__":
    sys.exit(main())
