# Image Adapter/A: hardware notes

A summary for reviewers. The source files hold the detail, next to the code
that depends on it, and say where each fact comes from.

## Sources

| Name | What |
|---|---|
| ADF | IBM's adapter description files `@8DF0.ADF`, `@8DF4.ADF` |
| DCP | A. Gay, "A VLSI display controller and processor", COMPEURO 89 |
| DRV | What IBM's driver IMGAIDOS.SYS (AI 1.03), its card program and the card's ROM rely on |
| CARD | Measured in December 2026 on the card of a Mopar Diagnostic System (PS/2 Model 80) |

Also: R. J. Bowater, "The IBM Image Adapter/A", COMPEURO 89, and
ardent-tool.com/video/Image.html (photos and part list).

## The card measured

- ID 8DF4h, POS 2B 58: I/O 1D00h, ROM D6000h, window D7000h.
- 1 MB VRAM, 1 MB work DRAM (the eighth megabyte), 512 KB instruction RAM.
- Monitor ID 7, black and white, 1600x1200 interlaced or 1024x768.
- ROM U44: 16 KB in four banks, "Version 3.00 Date 14-06-90".
  SHA-256 `a474020742fd9f541d9cb8ea5318433b22a18d4573554c38992d013828996032`

## How well the emulation agrees

| Check | Result |
|---|---|
| Self-test in the card's own ROM, in 86Box | Passes, no error shown |
| 12 drawings by IBM's card program | All identical |
| Drawing commands, 8 bits per pixel | 241 of 241 |
| Mixes, color compare, other pixel sizes | 236 of 244 |
| Single processor instructions | 1,920 of 1,952 |
| Multiply and divide | 202 of 216 |
| Checksums of the displayed picture | 37 of 39, but only 3 different values among them; also the six in the ROM |
| Frame rates | 8 modes, within 0.1% |
| Instruction and memory timing | within 3%; long drawing commands within 10%, the shortest 35% slow |

| Memory window, every setting of mode bits 2 to 6 | 135 of 135 |
| Speed of 99 small programs | 97 within 2%, the other two 2% and a little more |
| Monitor comparison (palette chip register 6) | 27 of 27 colors |

The differences:

- Pictures full of different colors give other checksums than the card, by a
  rule that was not found. Only the ROM's self-test uses the checksum, and it
  passes.
- 2 checksums (`sig.1024x768`, `sig.1600x1200`) are of memory the test had not
  filled, so the two pictures differ.
- 8 drawing commands (70-73, 7A, 7B, 7E, 7F) make the real card hang. The
  emulated card ignores them.
- 14 results are signed 64-bit divisions (29xx) whose quotient does not fit in
  32 bits; the card leaves other values. The 32 single instructions are 29xx
  and 2Dxx in an early test that did not record the RL register they also use.

IBM's program uses none of these.

## Not emulated

- The daughtercard for printers and scanners, the extended memory window of
  the ADF, and cards with 2 MB of VRAM.

## What IBM's later drivers taught (version 2.10)

These drivers use parts of the card that the MDS never touches. The following
was worked out from the accesses they make to the card, and **has not been
measured on a real card**, except where it says so:

- The memory window can be 8 KB instead of 4 KB: registers 02h and 04h hold its
  first and last 4 KB page. It then covers the ROM.
- Without mode bit 5 the bytes of each word are exchanged in instruction RAM
  too, as was measured for card memory.
- The display status has more bits than vertical blanking (13). Horizontal
  blanking (14) and sync (11) were measured. Vertical sync (12) is an inference.
- Instruction A4 jumps to the address in a register, as A6 calls it.
- The card can watch ports of the PC. The program has it watch the VGA palette
  (3C8h and 3C9h); a write sets flag 19 and bit 2 of the status register, and
  the driver then passes the new colors on.
- A reset clears the status register.

With these, the driver starts and shows the DOS screen. Its Windows display
driver then loads a second program into the card at address 0, over the one that
is running, and everything stops. The program that is running gave that address,
so something that it relies on is still emulated wrongly. That is as far as this
has got.

The drivers for OS/2 1.3 (version 2.01) and AIX (version 1.2.1) were tried
too:

- **AIX stops at the same step as Windows.** The first program it adds, for the
  VGA picture, is given address 4400h. The second, "XWindowsLink", is given
  address 0, and card memory that overlaps the first one's. So the program that
  is running loses track of the memory it has handed out.
- **OS/2 stops earlier, at the palette interrupt.** Here the interrupt comes as
  soon as the program sets flag 19 itself, while the driver is still waiting for
  an answer. In experiments where only a real write to the palette raises it,
  OS/2 gets further. AIX and the DOS driver do start with the interrupt as it is
  now. Which is right has to be measured on a real card, so the emulation was
  not changed.

IBM's license for these drivers forbids disassembling them, so please look only
at what they do to the card. For the record, what was looked at here beyond
that: the instruction words the emulator did not know, a count of the kinds of
instruction used, the emulated processor's registers at the points where it
stopped, and when it changed its flags 16-20. The program was not disassembled.

## What the Mopar Diagnostic System needs

- The card in slot 6 (its CONFIG.SYS has `/6:H`) with monitor ID 7.
- Two SCSI CD-ROM drives at IDs 0 and 1, both discs inserted. Without drives
  IBMCDROM.SYS overwrites memory.
- An IBM Dual Async Adapter/A at SERIAL 3 (3220h, tester DRB II) and SERIAL 4
  (3228h, wake-up box). `serial_board_mca.c` explains what uses them. In the
  real machine the internal modem is SERIAL 1 and the built-in port SERIAL 2.
- For quick menus, a National Instruments MC-GPIB card; see how-it-works.md. In the
  real machine it is in slot 3, at 0E00h, interrupt 3, arbitration level 0.
- With the monitor on the Image Adapter, the VGA of the real machine reports "no
  cable": bit 4 of port 3C2h changes at gray level 7 of 63.

Tested unmodified, from copies of the real machine's disk and CDs: start-up,
main menu, Technical Information Library, and a scanned two-page bulletin.
Other sections, and anything connected to the serial ports, are untested.

## How the picture checksum was found

The palette chip adds up the displayed colors in a 24-bit register, which the
ROM's self-test compares with fixed values. Three readings of constant
pictures were compared with every 24-bit polynomial in two circuit forms,
twelve byte and bit orders, and two assumptions about the picture. One
combination fitted: x^24 + x^7 + x^2 + x + 1 with all ones as the start value.
The six values in the ROM, not used in the search, agree with it.
