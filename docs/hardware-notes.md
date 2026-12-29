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

IBM's Technical References for the card, S15F-2162 (1990) and S71G-3708, were not
available: no copy was found. They would be the first thing to compare this with.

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
| Mixes, color compare, other pixel sizes | 244 of 244 |
| Single processor instructions | 1,926 of 1,952 |
| Multiply and divide | 216 of 216 |
| **Test of 28 December 2026** (below) | 3,520 of 3,535 |
| Checksums of the displayed picture | 37 of 39, but only 3 different values among them; also the six in the ROM |
| Frame rates | 8 modes, within 0.1% |
| Instruction and memory timing | within 3%; long drawing commands within 10%, the shortest 35% slow |

| Memory window, every setting of mode bits 2 to 6 | 135 of 135 (earlier version; not repeated) |
| Speed of 99 small programs | 97 within 2%, the other two 2% and a little more |
| Monitor comparison (palette chip register 6) | 27 of 27 colors |

The differences:

- Pictures full of different colors give other checksums than the card, by a
  rule that was not found. Only the ROM's self-test uses the checksum, and it
  passes.
- 2 checksums (`sig.1024x768`, `sig.1600x1200`) are of memory the test had not
  filled, so the two pictures differ.
- The 26 single instructions are 29xx and 2Dxx (divide 64 by 32 bits) in an early
  test that starts one while the one before is still running.

IBM's program uses none of these.

### The test of 28 December 2026

| Part | Same as the real card |
|---|---|
| Memory window, 1 or 2 pages, all modes | 133 of 133 |
| Instruction RAM through the window | 128 of 128 |
| Flags while the PC writes the palette | 166 of 166 |
| Instructions on random values | 1,550 of 1,550 |
| Loads and stores, every form and alignment | 1,124 of 1,130 |
| Jumps, calls, loops | 53 of 53 |
| Random series of instructions | 159 of 165 |
| Random drawings | 128 of 130 |
| Checksums of pictures | 79 of 80 |
| Undocumented instruction words (not in the total) | 123 of 123 |

What differs:

- The 6 loads and stores differ only in one of the conditions 5 and 6 after a load
  with an offset or a 32-bit address, for one of ten values each. There the real
  card gives both or neither of the two, which exclude each other; as each condition
  is read in a run of its own, they seem to change from one run to the next.
- The six random series were not explained one by one. Most use conditions 5 or 6.
- One checksum does not agree with the card's own other checksums, which add up
  (it is linear); the emulated value does. One drawing reads back as if shifted.
  Both are taken to be bad readings.
- One drawing uses mix 21 with 1-bit pixels, by a rule not found.
- 115 more series start a multiplication or division while another is running.
  They are not in the total. 45 of them are the same.
- Not counted: samples of moving things, such as the exact number of passes of a
  loop that waits for the display, and what registers 0Eh and 10h read during
  the palette test.

What it taught, now in the source:

- The window covers the PC pages from register 02h up to and including 04h, and
  the page register belongs to the first of them.
- Shift rows 2 and 3 shift in bits of the operand of the shift before; rows 4 and
  5 rotate.
- 29xx and 2Dxx divide a pair of registers. The signed form works on 32 bits,
  which shows when the quotient does not fit.
- Conditions 0, 5 and 6 when a product or quotient is read at once are those of the
  operation: overflow, and whether the signs of its operands differ.
- B0-BE loop unless a condition holds; BF is the case that is always false. A1, A8
  and A9 are the same as A0. Words that do nothing are really ignored.
- The pattern register is also the character register. It turns around while it is
  used, so the next command goes on with the bit after the last.
- At 1 bit per pixel the card calculates and compares with pairs of pixels.
- Reading a memory bank that is not fitted returns the last halfword that crossed
  the bus.
- Drawing commands 70-73, 7A, 7B, 7E and 7F stop the processor. The card's memory
  then reads as 0 for the PC, even after one reset.
- Flags 17, 19 and 21 each interrupt the processor if the next higher flag and
  flag 16 are set. Flags 23 and 24 do not exist.

## Not emulated

- The daughtercard for printers and scanners, the extended memory window of
  the ADF, and cards with 2 MB of VRAM.

## What IBM's later drivers taught (version 2.10)

These drivers use parts of the card that the MDS never touches. The following
was worked out from the accesses they make to the card, and **had not been
measured on a real card** then; what has been since is marked:

- The memory window can be 8 KB instead of 4 KB. *Measured since.*
- Without mode bit 5 the bytes of each word are exchanged in instruction RAM
  too. *Measured since.*
- The display status has more bits than vertical blanking (13): horizontal
  sync (11), vertical sync (12), horizontal blanking (14) and the field of an
  interlaced picture (15). *Measured since.*
- Instruction A4 jumps to the address in a register, as A6 calls it.
- The card can watch ports of the PC. The program has it watch the VGA palette
  (3C8h and 3C9h). *Measured:* an access sets flag 19 of the processor, and nothing
  is raised at the PC while its interrupts are off. **Not measured:** what makes
  bit 2 of the PC's status register appear. The source now has it present while
  flags 19 and 17 are both set and the bit is enabled. That is a guess.
- A reset clears the status register. *Measured since.*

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
- **OS/2 stops earlier, at the palette interrupt.**

All three were tried again on 28 December 2026 with everything above corrected, and
stop in the same places. Several rules for the palette interrupt were tried. Each
helps one driver and stops another, so it has to be measured on a real card. A test
for that is ready.

IBM's license for these drivers forbids disassembling them, so please look only
at what they do to the card. For the record, what was looked at here beyond
that: the instruction words the emulator did not know, a count of the kinds of
instruction used, the emulated processor's registers at the points where it
stopped, when it changed its flags, and what it wrote to the drawing registers and
to the card memory through which it talks to the PC. The program was not
disassembled.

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
