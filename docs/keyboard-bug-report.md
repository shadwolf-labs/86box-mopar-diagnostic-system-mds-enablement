# Bug report for 86Box: IBM PS/2 and PS/1 machines wait for a keyboard byte that was lost

*Written with Claude (Anthropic).*

**Fixed on 27 December 2026**, as
[issue 10543](https://github.com/86Box/86Box/issues/10543) in commit
[be2d85a](https://github.com/86Box/86Box/commit/be2d85a25ca11793f4fab00f7b381cfb90e69c51),
in the first of the two ways suggested below. Checked the same day with a build
from after the fix: the next message now comes about 4 seconds after the memory
count, instead of 25.

**Where it comes from:** this bug was found through this project. After the
Image Adapter/A, the Dual Async Adapter/A and the MC-GPIB were working and the
Mopar Diagnostic System ran in 86Box, it still started much slower than the real
machine, and comparing the two led here. The bug has nothing to do with those
cards; the timings below are from 86Box without them.

**Checked again on 27 December 2026** with the newest 86Box (`c0bce25db`,
unmodified), on a Model 80 type 2 with nothing connected: about 25 s from the end
of the memory count to the next message, and about 4 s with the possible fix.

**What happens:** during start-up, after the memory count, the machine does
nothing for some seconds and then goes on normally. No error is shown.

| Machine (unmodified 86Box `38bd9f43`) | Wait |
|---|---|
| `ibmps2_m80_type2`, `ibmps2_m80_type3` | 21.8 s |
| `ibmps2_m30_286` | 6.0 s |
| `ibmps2_m70_type3` | 5.1 s |
| `ibmps2_m55sx` | 4.6 s |
| `ibmps1_2121` | 3.2 s |

Keyboard type (AT or PS/2) and a PS/2 mouse make no difference (Model 80).

**What the BIOS does** (Model 80 type 2, 15F6637/15F6639). About 1.9 s after
power-on it enables the keyboard for 0.1 s and stores the byte it receives at
0040:0072 (F000:135A). After the memory count it looks there again (F000:1B28):

    cmp byte [0072h], 0AAh   ; did the keyboard report "test passed"?
    je  go_on
    ...                      ; no: enable it and wait for a byte, 4 times

So the wait is for a keyboard that has not reported yet. The same comparison is
in every PS/1, PS/2 and PS/55 BIOS that was examined.

**Why the byte is missing in 86Box:**

| Time | Event |
|---|---|
| 0 ms | The keyboard finishes its power-on test at once (`bat_counter` is 0) and has AAh ready |
| 240 ms | The BIOS sends the controller its self-test command, also AAh. `kbc_at_ctrl.c`, `case 0xaa`, sets `ports[0]->out_new = -1`: the keyboard's byte is gone |
| 1894 ms | The BIOS enables the keyboard. Nothing arrives |

**On a real Model 80** (measured December 2026, IBM PS/2 keyboard) 0040:0072
holds AAh after a cold start: the keyboard has reported in time, and there is no
wait. Its self-test takes 212 ms after a reset command, on top of the power-on
reset (150 ms to 2 s by IBM's figures), so it reports after the controller's
self-test. That one takes 190 ms; in 86Box it is instant.

**Why it is so long on the Model 80:** a slip in that BIOS. Its wait routine
(F000:064F) loads its counter once, before the loop, so five of six rounds count
65,536 instead of 13,228. The later Model 70 BIOS loads it inside the loop.

**How old it is:** the wait is there in releases 3.11 (November 2022), 4.0, 4.2.1,
5.3 and 6.0, 25 s between the memory count and the next message in the three
newer ones. Releases before 3.11 were not tried. The line named above dates from
the rewrite of April 2023 (commit `06fc5e9d`), and the keyboard's instant power-on
test in its present form from January 2024 (`937e2a52`). 3.11 is older than both,
so it loses the byte in another way, which was not looked into. Related: commit `2f95d44f` (August 2026) fixed the
order of a pending mouse byte on the PS/ValuePoint, in the same code.

**What the keyboard does with a byte it cannot send** (same machine): it was
reset, switched off at the controller (ADh) 50 ms later, while testing itself, and
left so for 1.5 s. Its AAh arrived 1 ms after it was switched on again. The same
happened when the controller was given its self-test command in between (2 of 2
times each). In 86Box the self-test loses the byte.

**Possible fixes**, either of which is enough on the Model 80:

- on PS/2 controllers, do not clear `out_new` in the self-test. This is what the
  measurement shows ([keyboard-possible-fix.patch](../patches/keyboard-possible-fix.patch));
- let the keyboard's power-on test take its real time, as 86Box already does
  (100 ms) after a reset command.

Both affect many machines and were tried on the Model 80 only. The patch leaves AT
controllers and the reset of the whole controller as they are.
