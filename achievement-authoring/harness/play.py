"""Play a derivable state by hand in a browser and record the inputs as a plan.

For a fight the search cannot win (Neo Cortex): a person plays it, and the plan replays it frame
by frame like a searched one, from the same derivable start. The emulator runs here at 60 Hz;
the page at http://localhost:PORT shows each frame, plays the sound and sends the keyboard or a
gamepad's buttons.
The run is recorded from the start state; Backspace (or the gamepad's L2) restarts it. Once the
level leaves the start's level and RECORD_TAIL_FRAMES more have run, the plan is written:
`done` when the level was won (game state 3, or the ending level loaded), else not. With
`--until-bit ADDRESS:BIT` (a key: won in a bonus round, which is another level, with a save
screen on the title level after it) the run goes on through other levels until that bit rises,
`done`, or the run is lost (a game over, a quit, Stage Clear), not `done`. With
`--through-bonus` (a stage played through a Tawna or Brio bonus round) the run goes on through
the round and back until the Stage Clear screen loads, `done`, or the run is lost (a game over, a
quit), not `done`. The first frame of a key run's Cortex round, or of a bonus run's first bonus
round, becomes the run's restart point:
Backspace returns there, the inputs before it kept, and they are saved under CHECKPOINTS_DIR,
for `--resume` to replay in a later session. A hard round is then retried without its stage's
tokens, still as one real run.

    python achievement-authoring/harness/play.py STATE --out PLAN [--port PORT]
        [--until-bit A:B | --through-bonus] [--resume PLAN]

Run in the container with the port published, e.g. `podman run -p 127.0.0.1:8765:8765 ...`.
"""

import argparse
import http.server
import json
import threading
import time
from pathlib import Path

import plan as plans
import states
from explore import runs_of
from harness import AUDIO_FRAME_BYTES, FRAMES_PER_SECOND, Btn, Emu
from probes import (
    GAME_STATE,
    GAME_STATE_GAME_OVER,
    GAME_STATE_LEVEL_WON,
    GAME_STATE_QUIT,
    LEVEL_ID,
    LID_BONUS_CORTEX,
    LID_GAME_WON,
    LID_STAGE_CLEAR,
    LID_TITLE,
)
from provision import CHECKPOINTS_DIR

DEFAULT_PORT = 8765
LISTEN_ADDRESS = "0.0.0.0"  # inside the container; publish the port on the host's loopback only
RECORD_TAIL_FRAMES = 2 * FRAMES_PER_SECOND
FRAME_SECONDS = 1 / FRAMES_PER_SECOND
PAGE = Path(__file__).with_name("play.html")
RESTART_PLAN_SUFFIX = "-restart.json"
ALL_BUTTONS = (1 << (Btn.R2 + 1)) - 1  # every pad button bit; Btn.R2 is the highest
LOST_GAME_STATES = (GAME_STATE_GAME_OVER, GAME_STATE_QUIT)
MAX_INPUT_BYTES = 256  # {"mask": n, "restart": true} with room to spare
MAX_PENDING_AUDIO_SECONDS = 1  # kept for the page; older audio is dropped while nobody listens


class Recorder:
    """The button mask of every frame since the start state; decides when the run ended."""

    def __init__(self, start_level_id, masks=()):
        self.start_level_id = start_level_id
        self.masks = list(masks)
        self.left_at = None  # frame index the level first left the start's level
        self.won = False

    def frame(self, mask, level_id, game_state, _bit_set=False):
        """Records one frame's mask and what it led to; returns whether the run is over."""
        self.masks.append(mask)
        if game_state == GAME_STATE_LEVEL_WON or level_id == LID_GAME_WON:
            self.won = True
        else:
            pass  # Not won on this frame.
        if self.left_at is None and level_id != self.start_level_id:
            self.left_at = len(self.masks)
        else:
            pass  # Still in the start's level, or already leaving it.
        return self.left_at is not None and len(self.masks) - self.left_at >= RECORD_TAIL_FRAMES

    def plan(self, start, emu):
        return plans.Plan(
            start=start,
            core=emu.core_name,
            core_version=emu.core_version,
            done=self.won,
            macros=["played-by-hand"],
            inputs=runs_of(self.masks),
        )


class BitRecorder(Recorder):
    """A run that ends on a RAM bit rising, whatever level it rises on, or lost: a game over, a
    quit, or the stage finished without it."""

    def frame(self, mask, level_id, game_state, bit_set=False):
        self.masks.append(mask)
        self.won = self.won or bit_set
        lost = game_state in LOST_GAME_STATES or level_id == LID_STAGE_CLEAR
        if self.left_at is None and (bit_set or lost):
            self.left_at = len(self.masks)
        else:
            pass  # Still playing, or already in the tail.
        return self.left_at is not None and len(self.masks) - self.left_at >= RECORD_TAIL_FRAMES


class StageRecorder(Recorder):
    """A stage played through its bonus rounds: won once the Stage Clear screen loads, or lost: a
    game over or a quit. The save screen after a Tawna round, on the title level, goes on."""

    def frame(self, mask, level_id, game_state, _bit_set=False):
        self.masks.append(mask)
        self.won = self.won or level_id == LID_STAGE_CLEAR
        if self.left_at is None and (self.won or game_state in LOST_GAME_STATES):
            self.left_at = len(self.masks)
        else:
            pass  # Still playing, or already in the tail.
        return self.left_at is not None and len(self.masks) - self.left_at >= RECORD_TAIL_FRAMES


class Shared:
    """What the page and the emulator loop exchange, under one lock."""

    def __init__(self):
        self.lock = threading.Lock()
        self.mask = 0
        self.restart = False
        self.frame = b""
        self.size = (0, 0)
        self.audio = bytearray()
        self.sample_rate = 0
        self.status = {"frames": 0, "restart": 0, "saved": None}


def handler(shared):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                self._send(PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/frame":
                with shared.lock:
                    body, (width, height) = shared.frame, shared.size
                self._send(body, "application/octet-stream", {"X-Size": f"{width}x{height}"})
            elif self.path == "/audio":
                with shared.lock:
                    body, rate = bytes(shared.audio), shared.sample_rate
                    shared.audio.clear()
                self._send(body, "application/octet-stream", {"X-Sample-Rate": f"{rate:g}"})
            elif self.path == "/status":
                with shared.lock:
                    body = json.dumps(shared.status).encode()
                self._send(body, "application/json")
            else:
                self.send_error(404)

        def do_POST(self):
            body = self._json_body()
            mask = body.get("mask") if isinstance(body, dict) else None
            if self.path != "/input" or type(mask) is not int or not 0 <= mask <= ALL_BUTTONS:
                self.send_error(400)
                return
            with shared.lock:
                shared.mask = mask
                shared.restart = shared.restart or bool(body.get("restart"))
            self._send(b"{}", "application/json")

        def _json_body(self):
            """The request's JSON body, or None when it is missing, too long or not JSON."""
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= MAX_INPUT_BYTES:
                    return None
                return json.loads(self.rfile.read(length))
            except ValueError:
                return None

        def _send(self, body, content_type, headers=None):
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass  # One request per frame: no access log.

    return Handler


def parse_bit(text):
    """`ADDRESS:BIT` -> `(address, bit)`; the address may be hex."""
    address, bit = text.split(":")
    return int(address, 0), int(bit)


def masks_of(inputs):
    """`[frames, button_mask]` runs -> the mask of every frame."""
    return [mask for frames, mask in inputs for _ in range(frames)]


def play(emu, start, out, shared, until_bit=None, resumed=(), through_bonus=False):
    """Runs the emulator at 60 Hz on the page's buttons until a run ends; writes its plan.

    `resumed`: the masks already played on `emu`, a restart point saved by an earlier session.
    """

    def bit_set():
        return until_bit is not None and bool(emu.u8(until_bit[0]) >> until_bit[1] & 1)

    def new_recorder(masks):
        if until_bit is not None:
            return BitRecorder(start_level_id, masks)
        elif through_bonus:
            return StageRecorder(start_level_id, masks)
        else:
            return Recorder(start_level_id, masks)

    def at_restart_point(level_id):
        if until_bit is not None:
            return level_id == LID_BONUS_CORTEX
        else:
            # The only levels a stage leads to besides the map, the save screen and Stage Clear.
            return level_id not in (start_level_id, LID_TITLE, LID_STAGE_CLEAR)

    if bit_set():
        raise ValueError(f"{start} already has the bit {until_bit}: nothing to win")
    start_level_id = emu.u8(LEVEL_ID)
    max_pending_audio = int(emu.sample_rate * MAX_PENDING_AUDIO_SECONDS) * AUDIO_FRAME_BYTES
    with shared.lock:
        shared.sample_rate = emu.sample_rate
    restart_state, restart_masks = emu.snapshot(), list(resumed)
    # A plain run restarts from its start.
    restart_moved = bool(resumed) or (until_bit is None and not through_bonus)
    recorder = new_recorder(restart_masks)
    next_frame = time.monotonic()
    while True:
        with shared.lock:
            mask, restart = shared.mask, shared.restart
            shared.restart = False
        if restart:
            emu.restore(restart_state)
            recorder = new_recorder(restart_masks)
        else:
            pass  # The run goes on.
        emu.run(1, mask)
        over = recorder.frame(mask, emu.u8(LEVEL_ID), emu.u32(GAME_STATE), bit_set())
        if not restart_moved and at_restart_point(emu.u8(LEVEL_ID)):
            restart_moved = True
            restart_state, restart_masks = emu.snapshot(), list(recorder.masks)
            path = CHECKPOINTS_DIR / f"{Path(out).stem}{RESTART_PLAN_SUFFIX}"
            print(f"restart point at frame {len(restart_masks)}: {path}", flush=True)
            plans.save(recorder.plan(start, emu), path)
        else:
            pass  # The restart point stands.
        rgb, width, height = emu.framebuffer()
        pcm = emu.audio()
        with shared.lock:
            shared.frame, shared.size = rgb, (width, height)
            shared.audio += pcm
            del shared.audio[:-max_pending_audio]
            shared.status["frames"] = len(recorder.masks)
            shared.status["restart"] = len(restart_masks)
        if over:
            target = plans.save(recorder.plan(start, emu), out)
            with shared.lock:
                shared.status["saved"] = {"path": str(target), "done": recorder.won}
            print(f"plan written to {target}; done={recorder.won}", flush=True)
            return recorder.won
        next_frame += FRAME_SECONDS
        time.sleep(max(next_frame - time.monotonic(), 0))


def main():
    parser = argparse.ArgumentParser(description="Play a state by hand and record a plan.")
    parser.add_argument("state", choices=sorted(states.RECIPES))
    parser.add_argument("--out", required=True, help="plan to write")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--until-bit", type=parse_bit, help="ADDRESS:BIT that ends the run, won")
    parser.add_argument(
        "--through-bonus",
        action="store_true",
        help="play the stage through a bonus round until Stage Clear",
    )
    parser.add_argument("--resume", help="a saved restart point: replayed, then the run goes on")
    args = parser.parse_args()
    if args.until_bit is not None and args.through_bonus:
        parser.error("--until-bit and --through-bonus end a run differently: give one")
    elif args.resume and args.until_bit is None and not args.through_bonus:
        parser.error(
            "--resume continues a key or bonus run: it needs --until-bit or --through-bonus"
        )
    else:
        pass  # Arguments that go together.
    emu = Emu().load()
    states.load(emu, args.state)
    resumed = []
    if args.resume:
        restart_point = plans.load(args.resume)
        if restart_point.start != args.state:
            parser.error(f"{args.resume} starts from {restart_point.start}, not {args.state}")
        else:
            pass  # A restart point of this state.
        plans.replay(emu, restart_point)
        resumed = masks_of(restart_point.inputs)
    else:
        pass  # A run from the start.
    emu.capture_audio()
    shared = Shared()
    server = http.server.ThreadingHTTPServer((LISTEN_ADDRESS, args.port), handler(shared))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"open http://localhost:{args.port} and play; Backspace restarts", flush=True)
    won = play(emu, args.state, args.out, shared, args.until_bit, resumed, args.through_bonus)
    server.shutdown()
    return 0 if won else 1


if __name__ == "__main__":
    raise SystemExit(main())
