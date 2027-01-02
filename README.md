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

> **Where this stands (1 January 2027).** The MDS runs. IBM's own display drivers
> for DOS, Windows 3.1 and OS/2 1.3 now run too: the palette signal that stopped
> them was measured on the real card on 29 December and is now understood. The Image
> Adapter/A gives the same answer as my real card in 3,525 of 3,535 cases of the
> largest test (99.7%).
>
> **The serial card is part of 86Box now.** Josh Rodd brought it over from here
> ([pull request 10781](https://github.com/86Box/86Box/pull/10781)); it is in the branch
> for the next version. Three bugs reported from this project were fixed in 86Box itself,
> see [below](#bugs-in-86box-found-on-the-way-fixed).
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
| AIX PS/2 1.3 with IBM's display driver 1.2.1 | Works: starts up to the login prompt ([its colors](#what-is-left)) |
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
| **Image Adapter/A, largest test (28 December 2026)** | **3,525 of 3,535** |
| - memory window and program memory | 261 of 261 |
| - calculations, loads, stores and jumps | 2,725 of 2,733 |
| - long random series of instructions | 165 of 165 |
| - random drawings | 129 of 130 |
| - palette flags and picture checksums | 245 of 246 |
| - undocumented instructions (not in the total) | 123 of 123 |
| **Image Adapter/A, earlier tests** | |
| - self-test in the card's own ROM | passes |
| - drawing commands, mixes and pixel sizes | 485 of 485 |
| - multiply and divide | 216 of 216 |
| - single processor instructions | 1,926 of 1,952 |
| - speed of 99 small programs | all within 0.8%, 88 within 0.25% |
| - pauses for memory refresh, 96 patterns of 512 probes, each started at the right point (31 December 2026) | 49,152 of 49,152 |
| - conditions 8 to 12 and 14, after many instructions (29 December 2026) | 2,016 of 2,016 |
| - drawing with 1-bit pixels (29 and 30 December 2026) | 496 of 496 |
| - multiplications and divisions that overlap (31 December 2026) | about 95%; the card agrees with itself in 95.7% |
| - loads and stores at every place of the refresh rhythm, 348 programs of 512 passes (1 January 2027) | all but the 12 programs above 2 GB |
| - jumps and pairs of accesses in the same rhythm (1 January 2027) | 478 of 501 programs; the other 23 take too long to be timed |
| - what IBM's DOS driver 2.10 does to the ports as it starts (31 December 2026) | 912 of 912 |
| **MC-GPIB** | |
| - earlier tests, all answers | 3,229 of 3,248 |
| - the cart test of 27 December 2026 | 303 of 303 |
| **Dual Async Adapter/A** | |
| - the cart test of 27 December 2026 | 814 of 839 |

Of the 10 cases left in the largest display card test, two, a drawing and a checksum,
were bad readings: every repetition agrees with the emulator. The other 8 are an oddity
of the card. Right after a load or store, a conditional jump now and then goes the wrong
way, if the card's memory paused at just that moment. The emulated card does this by the
same rule, but where the pause falls when a program starts is chance, so it does not
happen in the same cases. Two tests of 1 January 2027 in the table are about this.

Another 115 random series are not in the total, because they start a multiplication or
division while another is running. The emulated card matches 107 of them.

Of the serial card's 25 differences, 16 are small differences in timing and 3 only
name the slot the card is in. The rest are some values after a break or a reset, from
86Box's own serial port, which the card uses unchanged. See [how-it-works.md](docs/how-it-works.md#the-serial-card).

These numbers cover what was tested, and the largest test was aimed at the weak
spots. They do not mean that 99.7% of everything the card can do is right.

The differences are explained in [hardware-notes.md](docs/hardware-notes.md) and
[how-it-works.md](docs/how-it-works.md). The test programs, with source, are in
[`hardware-test/`](hardware-test), with the results of the GPIB card and of twelve
of the display card tests.

### What is left

1. **Small things that no software is known to use:** one signal of the processor
   (condition 12), the watch on the PC's memory, and a few ports whose use freezes the
   real computer.
2. **One speed that was never measured:** the command for short sloping lines. What it draws
   is right; how long it takes is assumed.

**AIX's colors.** AIX reads its colors back from the VGA and loads them into the card one
place off. The real VGA of a Model 80 does this to it as well. 86Box's VGA gave the wrong
color first, which made the background green. That was fixed in 86Box on 1 January 2027;
the login prompt is now blue on black. That the text is blue instead of green seems to
be AIX's own mistake; AIX itself has not been run on the real cart.
[The details](docs/hardware-notes.md#the-palette-of-the-real-vga) are measured.

**Not emulated:** the printer and scanner daughtercard of the Image Adapter/A,
and its versions with 2 MB of video memory. **Not tested:** anything connected to the serial ports, and
the parts of the MDS that talk to a vehicle.

## Bugs in 86Box found on the way (fixed)

All were found by comparing 86Box with the real machine. They affected it without any of
these cards.

**The serial port**, fixed on 1 January 2027
([issue 10828](https://github.com/86Box/86Box/issues/10828),
[pull request 10834](https://github.com/86Box/86Box/pull/10834)): an interrupt could be
lost, and two things were wrong in loopback. Thank you, BlueRain-debug!

**The colors of the VGA**, fixed on 1 January 2027
([issue 10830](https://github.com/86Box/86Box/issues/10830)): the wrong color was read
first after an unusual order of steps, as in AIX. Thank you, OBattler!

**The keyboard**, fixed on 27 December 2026, a few hours after it was reported
([issue 10543](https://github.com/86Box/86Box/issues/10543),
[commit be2d85a](https://github.com/86Box/86Box/commit/be2d85a25ca11793f4fab00f7b381cfb90e69c51)).
Thank you, OBattler! Versions from before these days still have them.

With the cards working, the MDS still took far longer to start than the real
cart. The cause was not in the cards: 86Box loses the "I'm fine" message of the
keyboard at power-on, and several PS/2 and PS/1 machines then wait for it. On a
Model 80 that is about 21 seconds at every start.

See the [bug report](docs/keyboard-bug-report.md) and a
[fix for older versions](patches/keyboard-possible-fix.patch).

## Using it

You need to build 86Box yourself; there is no ready-made program here.

```
git clone https://github.com/86Box/86Box
cd 86Box
git checkout 057d7bef23f5dbfac72c3400a0a22e49bb67952c
git apply 1-ibm-image-adapter.patch
git apply 2-ibm-dual-async-adapter.patch
git apply 3-ni-mc-gpib.patch
```

That is 86Box as of 2 January 2027. In the branch `version/next` leave out the second
patch, as the serial card is already there. Then build it as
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
