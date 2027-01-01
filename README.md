# IBM Image Adapter/A and two more PS/2 cards for 86Box

**This project makes [86Box](https://github.com/86Box/86Box) emulate three Micro Channel cards of the
IBM PS/2 that it does not have yet:**

| Card | What it is | State |
|---|---|---|
| **IBM PS/2 Image Adapter/A** | High-resolution display card with its own processor, up to 1600x1200 | Works, compared with a real card |
| **IBM Dual Async Adapter/A** | Two serial ports, at any of the addresses SERIAL 1 to 8 | Works, compared with a real card; its ports passed IBM's diagnostic diskette |
| **National Instruments MC-GPIB** | IEEE 488 instrument bus, used by test equipment | Works, compared with a real card; there is nothing in 86Box to plug into it |

They are three separate patches. Each adds new files and only lists itself in
the existing ones; nothing 86Box already does is changed.

> **Where this stands (31 December 2026).** The MDS runs. IBM's own display drivers
> for DOS, Windows 3.1 and OS/2 1.3 now run too: the palette signal that stopped
> them was measured on the real card on 29 December and is now understood. The Image
> Adapter/A gives the same answer as my real card in 3,524 of 3,535 cases of the
> largest test (99.6%).
>
> What is still open is small and listed under [what is left](#what-is-left).

## Why this exists

I have a Mopar Diagnostic System (MDS): the cart Chrysler dealers used in the
1990s to diagnose cars, an IBM PS/2 Model 80 with a large monochrome monitor. I
wanted its software to run in an emulator. It could not, because it draws
through an Image Adapter/A and nothing emulated that card. It also relies on the
other two.

So instead of changing the software, the cards were emulated. The MDS software
and IBM's driver run **unmodified**, from copies of my machine's own disk and CDs.

## The MDS running in 86Box

### Starting

| The PS/2 counts its memory (VGA picture, passed through the card) | The MDS starts, in the card's own 1600x1200 picture |
|---|---|
| ![The PS/2 counts its memory (VGA picture, passed through the card)](screenshots/01-memory-test.png) | ![The MDS starts, in the card's own 1600x1200 picture](screenshots/02-starting-cd-rom-manager.png) |

### Main menu

![Main menu](screenshots/03-main-menu.png)

### Some of its menus

| Diagnostics | Technical Information Library |
|---|---|
| ![Diagnostics](screenshots/04-diagnostic-menu.png) | ![Technical Information Library](screenshots/05-technical-information-library.png) |

| Library: finding a document | Library: choosing a model year |
|---|---|
| ![Library: finding a document](screenshots/06-library-select-document.png) | ![Library: choosing a model year](screenshots/07-library-model-year.png) |

| System support | System training |
|---|---|
| ![System support](screenshots/08-system-support.png) | ![System training](screenshots/09-system-training.png) |

The library's viewer for scanned service bulletins works too. It is not shown
here because the bulletins are Chrysler's documents.

## The Image Adapter/A is useful for more than the MDS

IBM made it for document imaging and other high-resolution work, and
[its ImagePlus planning guide](https://www.ibm.com/support/libraryserver_os390/BOOKS/EMA10207/32.2.2.3?DT=19951215203827)
asks for this card to view images. There were
[drivers for DOS, Windows 3.x, OS/2 and AIX](https://www.ardent-tool.com/video/Image.html).

As far as I know this is the first emulation of it. IBM did publish two Technical
References for the card, **S15F-2162** (1990) and **S71G-3708** (Image and Image-I
Adapter/A), but I have not found a copy of either. Everything here was worked out
from the card itself, see the [hardware notes](docs/hardware-notes.md). **If you
have one of these manuals, please open an issue.** It could settle what is left.

**What works so far:**

| Software | |
|---|---|
| The MDS, with the DOS driver it came with (AI 1.03) | Works |
| IBM's later DOS driver, version 2.10 | Works, as on the real cart |
| Windows 3.1 with IBM's display driver 2.10 | Works: starts, shows its desktop, **as on the real cart** |
| OS/2 1.3 with IBM's display driver 2.01 | Works: starts, shows its desktop |
| AIX PS/2 1.3 with IBM's display driver 1.2.1 | Starts up to the login prompt, **with wrong colors** ([why](#what-is-left)) |
| Windows 3.1, OS/2 1.3 and AIX on the VGA picture, passed through the card | Works |
| OS/2 2.x and AutoCAD drivers | Not tried |

Windows 3.1 with IBM's driver on the real cart, started from a disk image that had been
made in the emulator (31 December 2026):

![Windows 3.1 on the real cart](screenshots/real-cart-windows-31.jpg)

The same in the emulator, on a color monitor:

![Windows 3.1 with IBM's driver for the card](screenshots/windows-31.png)

OS/2 1.3 with IBM's driver, at 1600x1200 on the MDS's kind of monochrome monitor (picture reduced):

![OS/2 1.3 with IBM's driver for the card](screenshots/os2-13.png)

If you have software for this card, please try it and open an issue here with
what happens.

## How true to the real cards is it?

Test programs were run on the cards in my cart and then in the emulator, and the
answers compared:

| | Same as the real card |
|---|---|
| **Image Adapter/A, largest test (28 December 2026)** | **3,524 of 3,535** |
| - memory window and program memory | 261 of 261 |
| - calculations, loads, stores and jumps | 2,727 of 2,733 |
| - long random series of instructions | 162 of 165 |
| - random drawings | 129 of 130 |
| - palette flags and picture checksums | 245 of 246 |
| - undocumented instructions (not in the total) | 123 of 123 |
| **Image Adapter/A, earlier tests** | |
| - self-test in the card's own ROM | passes |
| - drawing commands, mixes and pixel sizes | 485 of 485 |
| - multiply and divide | 216 of 216 |
| - single processor instructions | 1,926 of 1,952 |
| - speed of 99 small programs | 97 within 2% |
| - conditions 8 to 12 and 14, after many instructions (29 December 2026) | 2,016 of 2,016 |
| - drawing with 1-bit pixels (29 and 30 December 2026) | 496 of 496 |
| - what IBM's DOS driver 2.10 does to the ports as it starts (31 December 2026) | 912 of 912 |
| **MC-GPIB** | |
| - earlier tests, all answers | 3,229 of 3,248 |
| - the cart test of 27 December 2026 | 303 of 303 |
| **Dual Async Adapter/A** | |
| - the cart test of 27 December 2026 | 798 of 839 |

The 11 cases left in the largest display card test were repeated on 31 December, most of
them many times. Two, a drawing and a checksum, were bad readings: every repetition
agrees with the emulator. In six a condition is sometimes read too late after a load.
Three of these came back, always equally often, so this follows the card's timing and
is no defect; the other three did not come back. Of the three random series one is
explained.

Another 115 random series are not in the total, because they start a multiplication or
division while another is running. The emulated card matches 83 of them.

Of the serial card's 41 differences, 16 are small differences in timing and 3 only
name the slot the card is in. The rest come from 86Box's own serial port, which the
card uses unchanged: an interrupt that is lost when it is switched on in an unusual
order, short characters in loopback, and some status values after a break or a
reset. See [how-it-works.md](docs/how-it-works.md#the-serial-card).

These numbers cover what was tested, and the largest test was aimed at the weak
spots. They do not mean that 99.6% of everything the card can do is right.

The differences are explained in [hardware-notes.md](docs/hardware-notes.md) and
[how-it-works.md](docs/how-it-works.md). The test programs, with source, are in
[`hardware-test/`](hardware-test), with the results of the GPIB card and of nine
of the display card tests.

### What is left

1. **A multiplication and a division that overlap**, or a signed and an unsigned one. The
   card then finishes the first with the method of the second. No software is known to
   do this. Two of the same kind are right, and so is any that starts after the other is
   finished.
2. **Small things that no software is known to use:** one signal of the processor
   (condition 12), a wrong value that an instruction sees right after another that
   exchanges a register with itself, a condition that is read late once in a while
   after a load, the watch on the PC's memory, and a few ports whose use freezes the
   real computer.
3. **AIX's colors need a change in 86Box's VGA**, not in the card. See below.

**AIX's colors.** AIX reads its colors back from the VGA and loads them into the card one
place off. The real VGA of a Model 80 does this to it as well. But 86Box's VGA then
gives the wrong color first, which makes the background green. With a VGA that
answers like the real one (all 1,566 answers of AIX's conversation are the same), the
login prompt is blue on almost black. That the text is blue instead of green seems to
be AIX's own mistake; AIX itself has not been run on the real cart.
[The details](docs/hardware-notes.md#the-palette-of-the-real-vga) are measured. This is
86Box's own code, so it is not part of the patches here.

**Not emulated:** the printer and scanner daughtercard of the Image Adapter/A,
and its versions with 2 MB of video memory. **Not tested:** anything connected to the serial ports, and
the parts of the MDS that talk to a vehicle.

## A bug in 86Box found on the way (fixed)

**Fixed in 86Box on 27 December 2026**, a few hours after it was reported
([issue 10543](https://github.com/86Box/86Box/issues/10543),
[commit be2d85a](https://github.com/86Box/86Box/commit/be2d85a25ca11793f4fab00f7b381cfb90e69c51)).
Thank you, OBattler! Versions from before that day still have it.

With the cards working, the MDS still took far longer to start than the real
cart. The cause was not in the cards: 86Box loses the "I'm fine" message of the
keyboard at power-on, and several PS/2 and PS/1 machines then wait for it. On a
Model 80 that is about 21 seconds at every start.

It was found through this project, by comparing with the real machine. See the
[bug report](docs/keyboard-bug-report.md) and a
[fix for older versions](patches/keyboard-possible-fix.patch). It affected 86Box without
any of these cards.

## Using it

You need to build 86Box yourself; there is no ready-made program here.

```
git clone https://github.com/86Box/86Box
cd 86Box
git checkout 4bbe8866b93c824476b58e91ab1c013d1bb15973
git apply 1-ibm-image-adapter.patch
git apply 2-ibm-dual-async-adapter.patch
git apply 3-ni-mc-gpib.patch
```

That is 86Box as of 31 December 2026. Then build it as
[86Box's documentation](https://86box.readthedocs.io/) describes.

The Image Adapter/A needs a copy of its ROM (16 KB) as
`roms/video/ibm_ia/ibm_ia.bin`. In the settings, choose a PS/2 with Micro Channel;
the card is a check box on the Display page, the serial card is in the list of
serial boards, and the GPIB card is under Other peripherals. As on a real PS/2,
the cards then have to be set up once with IBM's reference diskette.
[`docs/example-86box.cfg`](docs/example-86box.cfg) shows the settings used for the MDS.

## What is in here

| | |
|---|---|
| [`patches/`](patches) | The three cards, and the keyboard fix for older versions |
| [`source/`](source) | The new files of the three patches, for reading. Start with [`vid_ibm_ia.c`](source/src/video/vid_ibm_ia.c) |
| [`docs/how-it-works.md`](docs/how-it-works.md) | Handover notes: how the cards fit into 86Box, how to check them, what to do before proposing them |
| [`docs/hardware-notes.md`](docs/hardware-notes.md) | What is known about the Image Adapter/A |
| [`docs/keyboard-bug-report.md`](docs/keyboard-bug-report.md) | The 86Box bug |
| [`hardware-test/`](hardware-test) | Test programs for the real cards |
| [`reverse-engineering/`](reverse-engineering) | The tools used to work the card out |

**Not included:** ROMs, IBM's drivers, and the MDS software. They belong to IBM and
Chrysler, so please do not ask for them here.

## Status, and an invitation

I am not a skilled programmer. The code and documents were written with Claude, an AI by
Anthropic; I supplied the idea, the hardware and the measurements from it. It has
**not yet been reviewed by a human programmer**. 86Box accepts code written with AI
if that is disclosed, but expects whoever submits it to maintain it. That needs
somebody who understands it, so it has not been submitted to them.

If you want to review it, improve it or bring it into 86Box, please do. See
[where this stands](#ibm-image-adaptera-and-two-more-ps2-cards-for-86box) at the top:
the last measurements are expected within days. You do
not need to ask me, but please do credit me.

## License

GNU General Public License, version 2 or later, like 86Box. See [LICENSE](LICENSE).

This project is not connected with 86Box, IBM, Chrysler, Stellantis or National
Instruments. Their names are used to say what the hardware and software are.
