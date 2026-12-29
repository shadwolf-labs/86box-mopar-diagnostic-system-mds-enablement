# How it works: notes for whoever takes this further

The [front page](../README.md) says what this is. The patches are made against
86Box `38bd9f43857f67e19530051c95c669c80ac30b4c` (master, 25 December 2026) and
also apply to `64c2e1b00` (29 December 2026), and build there with their tests passing. Apply them in order. In function
they are independent, so each could be its own pull request.

Tried as a Linux build (SDL window) and as a Windows build (Qt windows,
cross-compiled, run under Wine). An earlier version also ran on a real Windows PC.

## How it fits into 86Box

Each card is made of new files. Existing files only get the lines that list the
card and switch it on; no existing behavior changes.

**Image Adapter/A.** The model is the PS/55 Display Adapter (`vid_ps55da2.c`),
which is the same arrangement: an IBM Micro Channel card next to the machine's
VGA, with the only monitor connected to the card. It is a check box on the
Display page of the settings and `ibm_ia = 1` under `[Video]`, next to the
8514/A, XGA and PS/55 cards. There is one window, as there is one monitor.

This card also needs the VGA's picture as an input. It gets it with means that
86Box's VGA already offers to other cards (`ibm_ia_attach_vga` in
`vid_ibm_ia.c`): the VGA draws into a buffer of the card (`svga->monitor`, as
`vid_ibm_plasma.c` does while drawing), and `svga->override`, set from
`svga->line_callback`, keeps it from sending that to the window.

**Dual Async Adapter/A.** An entry in the list of serial boards. The ports are
86Box's own 16550s, so anything 86Box can connect to a COM port can be connected.

## How the code is divided

| File | Contents | Depends on 86Box? |
|---|---|---|
| `src/video/vid_ibm_ia_host.c`, `.h` | Card memory, POS, I/O registers, memory window | No |
| `src/video/vid_ibm_ia.c`, `.h` | **Start here: overview.** Connects the above to the 86Box bus, timer, interrupt, screen and settings | Yes |
| `tests/video/vid_ibm_ia_test.c`, `vid_ibm_dcp_test.c` | Automated tests | No |
| `src/video/vid_ibm_dcp.c`, `.h` | The processor | No |
| `src/device/serial_board_mca.c` | The Dual Async Adapter/A | Yes |
| `tests/device/serial_board_mca_test.c` | Its automated test | No |
| `src/video/vid_ibm_ia_pixel.c`, `.h` | Pixel hardware | No |

Existing files touched. Image Adapter: `86box.c`, `86box.h`, `config.c` (the
setting), `video.h`, `vid_table.c` (adding the card), the CMake lists, and the
settings page and machine overview in `src/qt`. Serial card: `serial.h`,
`serial_board_table.c`, `serial_ns8250.c` and the CMake lists.

## The GPIB card

`src/device/gpib_mca.c` ("what the card is" at the top) emulates the two chips of
the National Instruments MC-GPIB: a NAT4882 and a Turbo488. 86Box has nothing to
connect to its socket, but the real card can be controller, talker and listener
at once, so nearly everything can be measured and used without a second device.

It was compared with the card of a real Mopar Diagnostic System, by running the
same two test diskettes on it and in the emulator (`hardware-test/sixth-test` and
`seventh-test`). Of 3,248 answers, 3,229 are the same. The rest:

- 2 differ by a few microseconds;
- 17 are one DMA test that read the PC's ROM, which gives FFh on the real PC and
  the ROM's contents in 86Box. The card's status and byte count are the same.

A later test (`cart-test`) added the commands the card can send to itself, among them
"trigger", "device clear" and "serial poll": 303 of 303 answers are the same.

Not measured: an interrupt or DMA under IBM's or National Instruments' own software.
Everything that needs a second device on the bus is not emulated, as 86Box has none.

Without the card MDS works, but the menus react up to 1.6 seconds late, because two
of its background programs get errors and retry without pause. With it they
react in 0.2 to 0.3 seconds.

## The serial card

IBM's service manual for the machine (IBM 7785, page 12) assigns the two ports to
SERIAL 3 and 4. An earlier version, whose port code is the same, passed the test in the
advanced diagnostics of IBM's Model 70/80 reference diskette 1.12, without a wrap
plug. The configuration program of the same diskette showed it with the right
settings and no conflicts. The effect of its
POS register was checked on the real card.

The cart test of 27 December 2026 (`hardware-test/cart-test`, parts 2 and 3) compared
both ports with the real card: 798 of 839 answers are the same. The other 41:

- 16 are the times at which the status register changes while a character is sent,
  mostly by less than 0.1 ms, and at the slowest speed tried by up to 0.26 ms.
- 3 name the slot the card was found in.
- 6: an interrupt that is already pending does not reach the interrupt line when
  OUT2 is switched on after it. On the real card it does, at all six addresses tried.
- 8: in loopback a character of 5 bits comes back with 8. On the real card, the
  built-in port and the modem it comes back with 5.
- 2: a break in loopback also reports a parity error, with parity switched off. The
  real card does not.
- 6 are what the receiver or status register holds before anything was received, or
  after a break.

Apart from the slot, all of this is in 86Box's own `serial_ns8250.c`, which this card
uses as it is.

## How to check it

1. `ctest -R 'IBMImageAdapter|serial_board_mca|gpib_mca'` in a build configured with
   tests. The expected values were read from a real card.
2. `reverse-engineering/build.sh` makes a shared library of the card, and
   `t3.py` then runs IBM's own driver against it (Python with `unicorn`,
   `numpy`, `Pillow`), draws through the driver and saves the screen as a
   picture. Paths at the top of the scripts need adjusting.
3. `cov2.py` traces the card's program and reports how well the instruction
   decoding holds together, next to two deliberately wrong controls.

## Before proposing this to 86Box (their CONTRIBUTING.md)

- **AI use must be disclosed** in the pull request. This code and these
  documents were written with Claude (Anthropic). Their rules do not demand a
  review by a person, but one should review and understand every line first.
- **Whoever submits a major addition is expected to maintain it.**
- Their form asks whether it was discussed with the core contributors first.
- One pull request per card is the natural way. The serial card is the smallest.
- The settings page gets a new check box, so a picture of it belongs in the request.
- Style: the files are formatted with 86Box's own `.clang-format` (version 18) and
  compile without warnings (gcc, `-Wall -Wextra`).
- Remove AI work products from the submission: only the patches belong in it.
- Hardware must behave like the real card, "rather than second-guessing from
  driver expectations". Registers known only from the driver are marked `DRV`
  in the source and should be confirmed on a real card.
- A dump of the card's BIOS ROM must be provided, to their ROM repository. It has been read completely
  from the real card (16 KB, `ibm_ia.bin`) but is not in this repository.
- The work must be functionally complete. The front page lists what is left.
- Some things known only from IBM's later drivers are not measured; the source
  calls each of them an inference.

## IBM material

There is no IBM code in this repository. Some tools need your own copy of
`IMGAIDOS.SYS` (172,632 bytes, SHA-256
`725e05bf1a3a896be232ee0f710d9b1f37a0543e331215a8133a71f760de0def`) or of the
card's ROM, and paths at the top of the scripts have to be adjusted.
`hardware-test/gen3.py` builds the third test from them; the data files it makes
then contain IBM's card program, so do not publish those.
