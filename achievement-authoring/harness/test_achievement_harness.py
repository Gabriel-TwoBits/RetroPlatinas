"""Harness tests: the real disc with every repo achievement, leaderboard and the rich presence
active, judged by the rcheevos runtime; and the SNES boot with RA's memory map.

Skipped (not failed) when CRASH1_CUE or DKC1_ROM is unset or names no file, so the suite stays
green without the games. The first run builds the cores and the shim and derives the states into
the cache.
"""

import subprocess
import sys

import achievements
import navigation
import provision
import pytest
import scenarios
from harness import TRIGGERED, Emu
from probes import ISLAND_CAM_STATE, LEVEL_ID, LID_TITLE, ON_THE_MAP

SCENARIOS_SCRIPT = provision.HARNESS_DIR / "scenarios.py"
OUTPUT_TAIL_CHARS = 4000
# Past the logos, so the game has written its RAM. Run in its own process: one emulator each.
SNES_BOOT = """
import provision
from harness import SNES, SNES_CARTRIDGE_RAM_START, SNES9X, Emu

BOOT_FRAMES = 600
COMPARED_BYTES = 16
emu = Emu(SNES9X).load(provision.dkc1_rom())
emu.step(BOOT_FRAMES)
assert emu.console is SNES
peeked = [emu.lib.h_peek(address) for address in range(COMPARED_BYTES)]
assert peeked == list(emu.read(0, COMPARED_BYTES))
assert emu.lib.h_peek(SNES_CARTRIDGE_RAM_START) >= 0, "no cartridge RAM at $020000"
print("OK snes boot:", emu.core_version)
"""


@pytest.fixture
def disc():
    try:
        return provision.disc()
    except provision.MissingInput as missing:
        pytest.skip(str(missing))


@pytest.fixture
def dkc_rom():
    try:
        return provision.dkc1_rom()
    except provision.MissingInput as missing:
        pytest.skip(str(missing))


def test_the_snes_maps_wram_and_cartridge_ram_where_ra_reads_them(dkc_rom):
    result = subprocess.run(
        [sys.executable, "-c", SNES_BOOT],
        cwd=provision.HARNESS_DIR,
        capture_output=True,
        text=True,
        check=False,
    )

    output = (result.stdout + result.stderr)[-OUTPUT_TAIL_CHARS:]
    assert result.returncode == 0, output
    assert "OK snes boot:" in result.stdout, output


def test_cold_boot_reaches_the_map_without_unlocking_anything(disc):
    emu = Emu().load()
    definitions = achievements.definitions()
    for definition in definitions:
        emu.activate(definition.runtime_id, definition.mem_addr)
    emu.activate_rich_presence(achievements.rich_presence())

    navigation.boot_to_map(emu)

    assert emu.u8(ISLAND_CAM_STATE) == ON_THE_MAP
    assert emu.u8(LEVEL_ID) == LID_TITLE
    unlocked = [
        definition.title
        for definition in definitions
        if emu.achievement_state(definition.runtime_id) == TRIGGERED
    ]
    assert unlocked == []
    assert emu.rich_presence() == scenarios.ISLAND_MAP


@pytest.mark.parametrize("name", list(scenarios.SCENARIOS))
def test_scenario_fires_exactly_the_expected_achievements(disc, name):
    """A clear fires its stage's achievement once, on Stage Clear; nothing else fires anything;
    the rich presence shows every string the scenario expects; every leaderboard attempt ends as
    the scenario states and passes scenarios.attempt_problems.

    Each scenario runs in its own process: the core and the rcheevos shim are process-global.
    """
    result = subprocess.run(
        [sys.executable, str(SCENARIOS_SCRIPT), name],
        capture_output=True,
        text=True,
        check=False,
    )

    output = (result.stdout + result.stderr)[-OUTPUT_TAIL_CHARS:]
    assert result.returncode == 0, output
    assert f"OK {name}:" in result.stdout, output
