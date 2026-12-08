# Donkey Kong Country — Memory Map (Code Notes)

> **Source:** RetroAchievements code notes for *Donkey Kong Country* (Super Nintendo), game id 337 — <https://retroachievements.org/codenotes.php?g=337>  
> **Community authors:** Bartis1989, JAM, thatdude1286, SamuraiGoroh, GalacticSpear, TheScarletDevil, Thoreau, Lucoshi, ShadwSonic, matheus2653, dude1286, vivo, TheJediSonic.  
> **Also used:** Yoshifanatic1's *Donkey Kong Country 1* disassembly (GPL-3.0), commit `c2080f4` —
> <https://github.com/Yoshifanatic1/Donkey-Kong-Country-1-Disassembly> (`DKC1/RAM_Map_DKC1.asm`,
> `DKC1/Misc_Defines_DKC1.asm`, the routines in `DKC1/Routine_Macros_DKC1.asm` named below).

RetroAchievements maps the SNES 128 KiB work RAM (`$7E0000-$7FFFFF`) at `$000000-$01FFFF` and cartridge RAM from `$020000`, so `$7E0583` is `0x583` below. The `Type` column is inferred from each note's text and is best-effort. Seed these notes into the database as `CodeNote` rows with `python manage.py seed_dkc1_code_notes` (idempotent).

Target ROM: **Donkey Kong Country (USA) (Rev 2)**, the v1.2 cartridge, headerless, md5 `2e604bc12fb8f9467765c807c24877fa` (rcheevos SNES hash; RetroAchievements resolves it to game 337).

## Scope

- **One hash, USA Rev 2.** The addresses below were checked on that ROM in the headless harness
  (`achievement-authoring/harness/`, snes9x). Other revisions are not registered; the disassembly
  builds the USA 1.0 ROM, so a routine named below may sit at another ROM address on Rev 2, while the
  RAM it touches was measured on Rev 2.
- **Untagged notes are the community's.** A *RetroPlatinas correction* is appended where the
  disassembly or the harness adds to or contradicts a note.

## Validated addresses

| Address (rcheevos) | Size | Meaning | Source | Status |
| --- | --- | --- | --- | --- |
| `0xH527` | 8-bit | `00` inside a level, `01` on the map. Goes `00 → 01` when the Kongs return to the map | code note + harness | **VALIDATED** (harness: after a clear) |
| `0xH563` | 8-bit | Level being played, as its main entrance id (table below); kept on the map as the last level. Reptile Rumble reads `ea`, which the game maps to table index `01` (`CODE_809B24`) | code note + disassembly + harness | **VALIDATED** (harness: `16` Jungle Hijinxs, `0c` Ropey Rampage) |
| `0x583` + entrance | 8-bit | Level progress table, one byte per level (`CODE_BCB912`): **bit 0** level cleared, set when the victory animation at the exit starts (a boss: when it is beaten); **bit 7** set alongside bit 0 when Diddy touched the exit; **bit *n*** (1–5) bonus room *n* of the level, set when its entrance is used: a breakable wall breaking (sprite `14`, `CODE_B6C5D4`) or a barrel cannon launching the Kongs into the room (sprite `38`, `CODE_BFE57A`). A warp barrel (entrances `35`, `54`, `62`, `65`, `bd`, `cc`, `cd`) clears the level too. Kept by the save; a second clear sets the same bits again | disassembly + harness | **VALIDATED** (harness: Jungle Hijinxs `00 → 81`, cleared by Diddy; Ropey Rampage `00 → 02 → 83`, its bonus bit about 40 frames before `0xH3e` turns to the room's entrance; Mine Cart Carnage `00 → 01` through its warp) |
| `0x5e1` bit 0 | bit | The credits' entry in the level table: set when K. Rool is beaten (`CODE_B884D7`), the 101st item of the 101% | disassembly | from the disassembly |
| `0xH57f` | 8-bit | KONG letters of the current visit, one bit each: `08` K, `04` O, `02` N, `01` G (`DKC1_NorSpr16_KongLetter_Main`). Taking the fourth letter rewrites the byte to `90` (`CODE_BFD551`): the letter bits drop to `0`, **bit `10`** means all four were taken and hides the letters for the rest of the visit, bit `80` is cleared when the extra life is awarded (`CODE_BFD5D3`). Back to `00` whenever a level is entered | code note + disassembly + harness | **VALIDATED** (harness: K `08`, N `02`; O, G and the `90` rewrite from the disassembly) |
| `0xH56f` | 8-bit | Kong in front: `01` Donkey, `02` Diddy | code note + disassembly + harness | **VALIDATED** (harness) |
| `0xH571`–`0xH574` | 8-bit ×4 | Animal tokens held: Winky, Expresso, Rambi, Enguarde (0–3); the third of a kind sets the warp (`$1929 = 11`) that sends the Kongs to that animal's bonus stage (`CODE_B683D2`); a fourth wraps to `1` | code note + disassembly + harness | **VALIDATED** (harness: two Enguarde or Expresso tokens plus the third sent the Kongs to that stage) |
| `0xH3e` | 8-bit | Entrance the Kongs last came through (16-bit with `0x3f`); in an animal bonus stage, that stage's entrance: `d2` Rambi, `6c` Expresso, `d3` Winky, `a6` Enguarde (`DATA_B990C6`) | code note + disassembly + harness | **VALIDATED** (harness: Jungle Hijinxs bonus rooms `06`, `1a`; a third token reached `a6` Enguarde in Reptile Rumble, `6c` Expresso in Coral Capers and `d3` Winky in Barrel Cannon Canyon); Rambi from the same table |
| `0xH575` | 8-bit | Lives (16-bit with `0x576`); `-1` on a death | code note + harness | **VALIDATED** (harness) |
| `0xH539`–`0xH548` | 16 bytes | **Not** bonus flags: the level's object states (barrels broken, items taken), saved when a bonus room is entered and restored on the way back (`CODE_BCBBBA`) | disassembly + harness | **VALIDATED** (harness) |
| `0x7a0a` | 8-bit | The completion percentage in the save written by Candy (`CODE_B89359` copies it from the scratch `$4E`); **only updated when saving** | code note + disassembly | from the disassembly |

## The 101%

The percentage is computed when saving (`CODE_B89905`): for every level whose entry in
`DATA_BCC288` is non-zero, the bits 0–6 set in its progress byte are counted. Those entries are the
33 regular levels (1 + its bonus rooms each) and the credits (1), so the total is 33 levels + 67
bonus rooms + K. Rool = **101**. The six bosses and Gang-Plank Galleon's own entry do not count.

## Levels

Entrance ids from `DKC1/Misc_Defines_DKC1.asm` (`!Define_DKC1_EntranceID_*_Main`); bonus rooms
from its `*_EnterBonusN` entrances.

| Level | World | Entrance (`0xH563`) | Progress byte | Bonus rooms | Counts toward 101% |
| --- | --- | --- | --- | --- | --- |
| Jungle Hijinxs | Kongo Jungle | `0x16` | `0x599` | 2 | yes |
| Ropey Rampage | Kongo Jungle | `0x0c` | `0x58f` | 2 | yes |
| Reptile Rumble | Kongo Jungle | `0x01` | `0x584` | 3 | yes |
| Coral Capers | Kongo Jungle | `0xbf` | `0x642` | 0 | yes |
| Barrel Cannon Canyon | Kongo Jungle | `0x17` | `0x59a` | 2 | yes |
| Very Gnawty's Lair | Kongo Jungle | `0xe0` | `0x663` | 0 | no |
| Winky's Walkway | Monkey Mines | `0xd9` | `0x65c` | 1 | yes |
| Mine Cart Carnage | Monkey Mines | `0x2e` | `0x5b1` | 0 | yes |
| Bouncy Bonanza | Monkey Mines | `0x07` | `0x58a` | 2 | yes |
| Stop & Go Station | Monkey Mines | `0x31` | `0x5b4` | 2 | yes |
| Millstone Mayhem | Monkey Mines | `0x42` | `0x5c5` | 3 | yes |
| Necky's Nuts | Monkey Mines | `0xe1` | `0x664` | 0 | no |
| Vulture Culture | Vine Valley | `0xa5` | `0x628` | 3 | yes |
| Tree Top Town | Vine Valley | `0xa4` | `0x627` | 2 | yes |
| Forest Frenzy | Vine Valley | `0xd0` | `0x653` | 2 | yes |
| Temple Tempest | Vine Valley | `0x43` | `0x5c6` | 2 | yes |
| Orang-utan Gang | Vine Valley | `0x0d` | `0x590` | 5 | yes |
| Clam City | Vine Valley | `0xde` | `0x661` | 0 | yes |
| Bumble B. Rumble | Vine Valley | `0xe5` | `0x668` | 0 | no |
| Snow Barrel Blast | Gorilla Glacier | `0x24` | `0x5a7` | 3 | yes |
| Slipslide Ride | Gorilla Glacier | `0x6d` | `0x5f0` | 3 | yes |
| Ice Age Alley | Gorilla Glacier | `0xa7` | `0x62a` | 2 | yes |
| Croctopus Chase | Gorilla Glacier | `0x3e` | `0x5c1` | 0 | yes |
| Torchlight Trouble | Gorilla Glacier | `0x14` | `0x597` | 2 | yes |
| Rope Bridge Rumble | Gorilla Glacier | `0xce` | `0x651` | 2 | yes |
| Really Gnawty Rampage | Gorilla Glacier | `0xe2` | `0x665` | 0 | no |
| Oil Drum Alley | Kremkroc Industries, Inc. | `0x40` | `0x5c3` | 4 | yes |
| Trick Track Trek | Kremkroc Industries, Inc. | `0x2f` | `0x5b2` | 3 | yes |
| Elevator Antics | Kremkroc Industries, Inc. | `0x18` | `0x59b` | 3 | yes |
| Poison Pond | Kremkroc Industries, Inc. | `0x22` | `0x5a5` | 0 | yes |
| Mine Cart Madness | Kremkroc Industries, Inc. | `0x27` | `0x5aa` | 3 | yes |
| Blackout Basement | Kremkroc Industries, Inc. | `0x41` | `0x5c4` | 2 | yes |
| Boss Dumb Drum | Kremkroc Industries, Inc. | `0xe3` | `0x666` | 0 | no |
| Tanked Up Trouble | Chimp Caverns | `0x30` | `0x5b3` | 1 | yes |
| Manic Mincers | Chimp Caverns | `0x12` | `0x595` | 2 | yes |
| Misty Mine | Chimp Caverns | `0x0a` | `0x58d` | 2 | yes |
| Loopy Lights | Chimp Caverns | `0x36` | `0x5b9` | 2 | yes |
| Platform Perils | Chimp Caverns | `0x2b` | `0x5ae` | 2 | yes |
| Necky's Revenge | Chimp Caverns | `0xe4` | `0x667` | 0 | no |
| Gang-Plank Galleon | Gang-Plank Galleon | `0x68` | `0x5eb` | 0 | no |
| Credits (K. Rool beaten) | Gang-Plank Galleon | `0x5e` | `0x5e1` | 0 | yes |

## All code notes (134)

The 134 RetroAchievements code notes, verbatim, with a *RetroPlatinas correction* appended where research or
validation adds to them.

| Address | Type | Note |
| --- | --- | --- |
| `0x2` | 8-bit | 8-bit -> Overworld Screen ID |
| `0x4` | 8-bit | Music? |
| `0x8` | 8-bit | Music? |
| `0xa` | 8-bit | Music! |
| `0x1c` | 16-bit | 16-bit -> Might be Color Pallette handler |
| `0x28` | 16-bit | [2 Byte] Frame Counter |
| `0x2a` | 16-bit | [2 Byte] Stage Timer? (Continues when pausing, stops in world map) |
| `0x2e` | 8-bit | Room ID to start from (changes after Star Barrel) |
| `0x3e` | 8-bit | Room ID (last exit used) |
| `0x40` | 8-bit | Last Room ID inside a level (else 0) |
| `0x42` | 8-bit | Game Mode (00: One Player, 01: Two Player Team, 02: Two Player Contest) |
| `0x46` | 16-bit | [2 Byte] Frames (Up to 0x0E0F or 3599) |
| `0x48` | 16-bit | [2 Byte] Minutes (Up to 0x176F or 99:59) |
| `0x5e` | 16-bit | [2 Byte] Character's X coord |
| `0x60` | 16-bit | [2 Byte] Character's Y coord |
| `0xbe` | 16-bit | [16-Bits] Camera - X coord |
| `0xc0` | 16-bit | [16-Bits] Camera - Y coord |
| `0xc4` | 16-bit | [16-Bits] Will be 0 when animal bonus time ends |
| `0x501` | 8-bit | player inputs<br>b0 = right<br>b1 = left<br>b2 = down<br>b3 = up<br>b4 = start<br>b5 = select<br>b6 = Y<br>b7 = B |
| `0x514` | 8-bit | " |
| `0x516` | 8-bit | Riding Buddy? No=0, Rambi=9, Expresso=0a, Winky=0b, Enguarde=0c, Bonus doesn't affect, Persists on Level Clear, resets on Start/Select or death |
| `0x51a` | 8-bit | screen fade-in/fade-out<br>00 = dark<br>0f = full view |
| `0x51b` | 8-bit | 82 = Screen is Fading-Out |
| `0x521` | 8-bit | Music track selected |
| `0x523` | 8-bit | Music track playing |
| `0x527` | 8-bit | 00=In a Stage<br>01=In Overworld |
| `0x529` | 8-bit | Bananas |
| `0x52b` | 8-bit | Banana/Mini Animal Token Display Digit: 00X |
| `0x52c` | 8-bit | Banana/Mini Animal Token Display Digit: 0X0 |
| `0x52d` | 8-bit | Mini Animal Token Display Digit: X00 |
| `0x563` | 8-bit | Stage ID? |
| `0x565` | 8-bit | Stage's Room ID:<br>16 = Universal main room of the stage (By entering the level)<br>00 = Universal main room of the stage (By returning from a bonus) |
| `0x56b` | 8-bit | Cheat Mode flags: b0=Bad Buddy, b1=Dyddy, b2=Barral, b3=Darby Day |
| `0x56f` | 8-bit | 1=DK, 2=Diddy |
| `0x571` | 8-bit | Winky - Frog Token (Up to 3) |
| `0x572` | 8-bit | Expresso - Ostrich Token |
| `0x573` | 8-bit | Rambi - Rhino Token |
| `0x574` | 8-bit | Engarde - Swordfish Token |
| `0x575` | 16-bit | [2 Byte] Lives |
| `0x577` | 16-bit | [2 Byte] Lives (Display) |
| `0x579` | 8-bit | State: b0=2 Kongs, b1=Invulnerable?, b2=?, b3=Inside Barrel/Bouncing?, b4=?, b5=?, b6=Pause, b7=Launched from barrel? |
| `0x57b` | 8-bit | Bananas / Mini Animal Tokens (Up to 0x03E7 or 999) |
| `0x57f` | 8-bit | KONG letters flag |
| `0x581` | 8-bit | 8-bit -> Cursor at the "Select a game" screen |
| `0x584` | 8-bit | Reptile Rumble<br>*RetroPlatinas correction:* progress byte of Reptile Rumble (`0x583` + entrance `0x01`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–3 its bonus rooms (3). |
| `0x58a` | 8-bit | Bouncy Bonanza<br>*RetroPlatinas correction:* progress byte of Bouncy Bonanza (`0x583` + entrance `0x07`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x58d` | 8-bit | Misty Mine<br>*RetroPlatinas correction:* progress byte of Misty Mine (`0x583` + entrance `0x0a`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x58f` | 8-bit | Ropey Rampage<br>*RetroPlatinas correction:* progress byte of Ropey Rampage (`0x583` + entrance `0x0c`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x590` | 8-bit | Orang-utan Gang<br>*RetroPlatinas correction:* progress byte of Orang-utan Gang (`0x583` + entrance `0x0d`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–5 its bonus rooms (5). |
| `0x595` | 8-bit | Manic Mincers<br>*RetroPlatinas correction:* progress byte of Manic Mincers (`0x583` + entrance `0x12`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x597` | 8-bit | Torchlight Trouble<br>*RetroPlatinas correction:* progress byte of Torchlight Trouble (`0x583` + entrance `0x14`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x599` | 8-bit | Jungle Hijinx<br>*RetroPlatinas correction:* progress byte of Jungle Hijinxs (`0x583` + entrance `0x16`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x59a` | 8-bit | Barrel Cannon Canyon<br>*RetroPlatinas correction:* progress byte of Barrel Cannon Canyon (`0x583` + entrance `0x17`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x59b` | 8-bit | Elevator Antics<br>*RetroPlatinas correction:* progress byte of Elevator Antics (`0x583` + entrance `0x18`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–3 its bonus rooms (3). |
| `0x5a5` | 8-bit | Poison Pond<br>*RetroPlatinas correction:* progress byte of Poison Pond (`0x583` + entrance `0x22`): bit 0 cleared, bit 7 Diddy touched the exit, no bonus rooms. |
| `0x5a7` | 8-bit | Snow Barrel Blast<br>*RetroPlatinas correction:* progress byte of Snow Barrel Blast (`0x583` + entrance `0x24`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–3 its bonus rooms (3). |
| `0x5aa` | 8-bit | Mine Cart Madness<br>*RetroPlatinas correction:* progress byte of Mine Cart Madness (`0x583` + entrance `0x27`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–3 its bonus rooms (3). |
| `0x5ae` | 8-bit | Platform Perils<br>*RetroPlatinas correction:* progress byte of Platform Perils (`0x583` + entrance `0x2b`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x5b1` | 8-bit | Mine Cart Carnage<br>*RetroPlatinas correction:* progress byte of Mine Cart Carnage (`0x583` + entrance `0x2e`): bit 0 cleared, bit 7 Diddy touched the exit, no bonus rooms. |
| `0x5b2` | 8-bit | Trick Track Trek<br>*RetroPlatinas correction:* progress byte of Trick Track Trek (`0x583` + entrance `0x2f`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–3 its bonus rooms (3). |
| `0x5b3` | 8-bit | Tanked Up Trouble<br>*RetroPlatinas correction:* progress byte of Tanked Up Trouble (`0x583` + entrance `0x30`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1 its bonus room. |
| `0x5b4` | 8-bit | Stop and Go Station<br>*RetroPlatinas correction:* progress byte of Stop & Go Station (`0x583` + entrance `0x31`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x5b9` | 8-bit | Loopy Lights<br>*RetroPlatinas correction:* progress byte of Loopy Lights (`0x583` + entrance `0x36`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x5c1` | 8-bit | Croctopus Chase<br>*RetroPlatinas correction:* progress byte of Croctopus Chase (`0x583` + entrance `0x3e`): bit 0 cleared, bit 7 Diddy touched the exit, no bonus rooms. |
| `0x5c3` | 8-bit | Oil Drum Alley<br>*RetroPlatinas correction:* progress byte of Oil Drum Alley (`0x583` + entrance `0x40`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–4 its bonus rooms (4). |
| `0x5c4` | 8-bit | Blackout Basement<br>*RetroPlatinas correction:* progress byte of Blackout Basement (`0x583` + entrance `0x41`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x5c5` | 8-bit | Millstone Mayhem<br>*RetroPlatinas correction:* progress byte of Millstone Mayhem (`0x583` + entrance `0x42`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–3 its bonus rooms (3). |
| `0x5c6` | 8-bit | Temple Tempest<br>*RetroPlatinas correction:* progress byte of Temple Tempest (`0x583` + entrance `0x43`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x5eb` | 8-bit | Gang-Plank Galleon<br>*RetroPlatinas correction:* progress byte of Gang-Plank Galleon (`0x583` + entrance `0x68`): bit 0 cleared, bit 7 Diddy touched the exit, no bonus rooms. |
| `0x5f0` | 8-bit | Slipslide Ride<br>*RetroPlatinas correction:* progress byte of Slipslide Ride (`0x583` + entrance `0x6d`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–3 its bonus rooms (3). |
| `0x627` | 8-bit | Tree Top Town<br>*RetroPlatinas correction:* progress byte of Tree Top Town (`0x583` + entrance `0xa4`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x628` | 8-bit | Vulture Culture<br>*RetroPlatinas correction:* progress byte of Vulture Culture (`0x583` + entrance `0xa5`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–3 its bonus rooms (3). |
| `0x62a` | 8-bit | Ice Age Alley<br>*RetroPlatinas correction:* progress byte of Ice Age Alley (`0x583` + entrance `0xa7`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x642` | 8-bit | Coral Capers?<br>*RetroPlatinas correction:* progress byte of Coral Capers (`0x583` + entrance `0xbf`): bit 0 cleared, bit 7 Diddy touched the exit, no bonus rooms. |
| `0x651` | 8-bit | Rope Bridge Rumble<br>*RetroPlatinas correction:* progress byte of Rope Bridge Rumble (`0x583` + entrance `0xce`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x653` | 8-bit | Forest Frenzy<br>*RetroPlatinas correction:* progress byte of Forest Frenzy (`0x583` + entrance `0xd0`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1–2 its bonus rooms (2). |
| `0x65c` | 8-bit | Winky's Walkway<br>*RetroPlatinas correction:* progress byte of Winky's Walkway (`0x583` + entrance `0xd9`): bit 0 cleared, bit 7 Diddy touched the exit, bit 1 its bonus room. |
| `0x661` | 8-bit | Clam City<br>*RetroPlatinas correction:* progress byte of Clam City (`0x583` + entrance `0xde`): bit 0 cleared, bit 7 Diddy touched the exit, no bonus rooms. |
| `0x663` | 8-bit | Really Gnawty<br>*RetroPlatinas correction:* progress byte of Very Gnawty's Lair (`0x583` + entrance `0xe0`): bit 0 cleared, bit 7 Diddy touched the exit, no bonus rooms. |
| `0x664` | 8-bit | Necky's Nuts<br>*RetroPlatinas correction:* progress byte of Necky's Nuts (`0x583` + entrance `0xe1`): bit 0 cleared, bit 7 Diddy touched the exit, no bonus rooms. |
| `0x665` | 8-bit | Really Gnawty Rampage<br>*RetroPlatinas correction:* progress byte of Really Gnawty Rampage (`0x583` + entrance `0xe2`): bit 0 cleared, bit 7 Diddy touched the exit, no bonus rooms. |
| `0x666` | 8-bit | Boss Dumb Drum<br>*RetroPlatinas correction:* progress byte of Boss Dumb Drum (`0x583` + entrance `0xe3`): bit 0 cleared, bit 7 Diddy touched the exit, no bonus rooms. |
| `0x667` | 8-bit | Necky's Revenge<br>*RetroPlatinas correction:* progress byte of Necky's Revenge (`0x583` + entrance `0xe4`): bit 0 cleared, bit 7 Diddy touched the exit, no bonus rooms. |
| `0x668` | 8-bit | Bumble B rumble<br>*RetroPlatinas correction:* progress byte of Bumble B. Rumble (`0x583` + entrance `0xe5`): bit 0 cleared, bit 7 Diddy touched the exit, no bonus rooms. |
| `0xd4b` | 8-bit | Object ID _3 |
| `0xd4d` | 8-bit | Object ID _4 |
| `0xd4f` | 8-bit | Object ID _5 |
| `0xd51` | 8-bit | Object ID _6 |
| `0xd53` | 8-bit | Object ID _7 |
| `0xd55` | 8-bit | Object ID _8 |
| `0xd57` | 8-bit | Object ID _9 |
| `0xd59` | 8-bit | Object ID _10 |
| `0xd5b` | 8-bit | Object ID _11 |
| `0xd5d` | 8-bit | Object ID _12 |
| `0xd5f` | 8-bit | Object ID _13 |
| `0xd61` | 8-bit | Object ID _14 |
| `0xfc3` | 16-bit | [16-Bits] DK's Position X |
| `0xfc5` | 16-bit | [16-Bits] Diddy's Position X |
| `0xff7` | 16-bit | [16-Bits] DK's Position Y |
| `0xff9` | 16-bit | [16-Bits] Diddy's Position Y |
| `0x102f` | 8-bit | 01 = Object _3 Defeated |
| `0x1031` | 8-bit | 01 = Object _4 Defeated |
| `0x1033` | 8-bit | 01 = Object _5 Defeated |
| `0x1035` | 8-bit | 01 = Object _6 Defeated |
| `0x1037` | 8-bit | 01 = Object _7 Defeated |
| `0x1039` | 8-bit | 01 = Object _8 Defeated |
| `0x103b` | 8-bit | 01 = Object _9 Defeated |
| `0x103d` | 8-bit | 01 = Object _10 Defeated |
| `0x103f` | 8-bit | 01 = Object _11 Defeated |
| `0x1041` | 8-bit | 01 = Object _12 Defeated |
| `0x1043` | 8-bit | 01 = Object _13 Defeated |
| `0x1045` | 8-bit | 01 = Object _14 Defeated |
| `0x1049` | 8-bit | 01 = Object _15 Defeated(?) |
| `0x1175` | 8-bit | Queen Bee's Health |
| `0x137f` | 8-bit | [8-Bits] Inside Bonus Game Timer<br><br>After the timer hits zero, this is also used as a buffer timer before the game starts counting down your mini tokens |
| `0x13f3` | 8-bit BCD | [8-Bits] [BCD] Inside Bonus Game Timer<br><br>This completely turns into something else once the timer hits zero. Be careful while using it |
| `0x1501` | 8-bit | Master Necky's Health |
| `0x1503` | 8-bit | Very Gnawty and Really Gnawty's Health |
| `0x16d1` | 16-bit | [2 Byte] Timer: Donkey flashes (when taking hit) |
| `0x16d3` | 16-bit | [2 Byte] Timer: Diddy flashes (when taking hit) |
| `0x16d5` | 16-bit | [2 Byte] Timer: Donkey's Invulnerability |
| `0x16d7` | 16-bit | [2 Byte] Timer: Diddy's Invulnerability |
| `0x16e1` | 16-bit | [2 Byte] DK - Distance walked?! |
| `0x16e3` | 16-bit | [2 Byte] Diddy - Distance walked?! |
| `0x180f` | 8-bit | Character's State= 0=Idle, walking, running, 1=Jumping, 2=Grabbing/Throwing barrel, 4=Bouncing from unkillable enemy, 6=Rolling, 7=Riding Steel Barrel, 8=Ducking, 9=Climbing, A=Swimming, ... |
| `0x191f` | 8-bit | Player's Animations:<br>0x03 = Walking |
| `0x1ae9` | 8-bit | Related to Sprites on Screen (Used for the DK Barrel in the "Why Not Both?" cheevo) |
| `0x1df3` | 8-bit | Weather: 00=Sunny Day, 01=Rainy Day, 02=Night, 03=Rainy Night, 04=Lightning, 07=Rain and Lightning |
| `0x1e13` | 8-bit | Blue balloon timer (4-1) |
| `0x1e17` | 8-bit | Enemies stomped in a row |
| `0x7a06` | 8-bit | Candy's Game Save - Seconds |
| `0x7a07` | 8-bit | Candy's Game Save - Minutes |
| `0x7a08` | 8-bit | Candy's Game Save - Hours |
| `0x7a0a` | 16-bit | [16-Bit] Candy's Game Save - Percentage<br>Note found by SamuraiGoroh |
