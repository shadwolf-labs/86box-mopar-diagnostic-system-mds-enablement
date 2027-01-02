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
| **Test of 28 December 2026** (below) | 3,525 of 3,535 |
| Loads and stores at every place of the refresh rhythm (1 January 2027) | 336 of 348 programs without any difference |
| Conditions 8 to 12 and 14 after many instructions (29 December 2026) | 2,016 of 2,016 |
| Drawing with 1-bit pixels, 16 mixes (29 December 2026) | 320 of 320 |
| The same on random pictures, 11 mixes (30 December 2026) | 176 of 176 |
| Checksums of the displayed picture | 205 of 210 and the six in the ROM; the 5 are bad readings (below) |
| Frame rates | 8 modes, within 0.1% |
| Memory window, every setting of mode bits 2 to 6 | 135 of 135 (earlier version; not repeated) |
| Speed of 99 small programs, most of them drawing runs, copies and text | all within 0.8%, 88 within 0.25% |
| Monitor comparison (palette chip register 6) | 27 of 27 colors |

The differences:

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
| Loads and stores, every form and alignment | 1,122 of 1,130 |
| Jumps, calls, loops | 53 of 53 |
| Random series of instructions | 165 of 165 |
| Random drawings | 129 of 130 |
| Checksums of pictures | 79 of 80 |
| Undocumented instruction words (not in the total) | 123 of 123 |

What differs:

- 8 loads and stores differ in one or two of the conditions 4 to 6, where a refresh fell in
  a different place; see "Conditions after a load".
- One checksum does not agree with the card's own other checksums, which add up
  (it is linear); the emulated value does. One drawing reads back as if shifted.
  Both are taken to be bad readings.
- 115 more series start a multiplication or division while another is running.
  They are not in the total. 107 of them are the same.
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
- At 1 bit per pixel the card compares pairs of pixels. How it calculates is below.
- Reading a memory bank that is not fitted returns the last halfword that crossed
  the bus.
- Drawing commands 70-73, 7A, 7B, 7E and 7F never finish. See the next section.
- Flags 17, 19 and 21 each interrupt the processor if the next higher flag and
  flag 16 are set. Flags 23 and 24 do not exist.

### The tests of 29 December 2026

Two more diskettes (`hardware-test/tenth-test` and `eleventh-test`). What they
taught, now in the source:

- **Bit 2 of the status register (value 4) means "divided by zero".** If the bit is
  enabled in register 0Ah, a division by zero stops the processor, sets the bit and
  interrupts the PC (IRQ 9). The PC clears it with 08h = 4 and lets the processor go
  on with 0Ch = 8. The same for 21xx, 25xx, 29xx and 2Dxx. IBM's later card
  programs divide by zero on purpose, to call the PC, for example when the VGA's
  colors have changed. This is the "palette signal" that was looked for; the
  earlier model, which made it from flags 17 and 19, was wrong and is gone.
- The PC is interrupted while a status bit and its enable bit are both set.
- Condition 8 is "lower" and condition 9 "higher" for numbers without a sign.
  Condition 10 is "message not taken by the PC yet", 11 is always true, 14 is
  never true, 12 kept one value for
  a whole test (true in this one), 13 and 15 are blanking and vertical sync of the VGA picture.
- Return addresses are kept in a ring of 128 entries. More calls than that
  overwrite the oldest.
- A4 and A6 both go to the address in a register; only A6 leaves a return address.
- A reset (1Eh) switches the card memory off for the PC. Bit 1 of register 26h
  switches it on again, with its contents unchanged. While it is off, reads give the
  last halfword that crossed the bus.
- Bit 7 of the code page selects a second half of the instruction RAM, which is
  not fitted.
- A drawing command that never finishes stops the processor only when it next
  accesses a drawing register.
- Writing to a port of the processor right after certain port accesses froze the
  real PC. The emulator does not imitate that.

### The test of 30 December 2026

`hardware-test/twelfth-test`. What it taught, now in the source:

- **1-bit pixels.** The card has no arithmetic for single bits. It takes the 4 pixels
  in the low half of a byte as one number, the next 2 as another, and the top 2 by
  themselves, where a sum comes out one too high. The mixes that halve move each of
  these down by a bit. Mixes 16 and 20 give the source, 24 and 27 give 1. This
  explains every pixel of 44 random pictures.
- **Registers 0Eh and 10h are the processor's program address**, bits 16 to 19 and
  0 to 15, in bytes. While the processor runs, writing either of them sets both, so it
  goes on from there. While it is halted, each sets only its own part. (Earlier it was thought that 0Eh was for debugging.)
- After a division by 0 the run bit of 0Ch reads 0. If the PC sets it again without
  clearing the status bit, the processor stops again two instructions later. The
  status bit is also set if it is not enabled; then nothing stops.
- Only bit 1 of register 26h switches the card memory on. Values written to 26h cross
  the memory's data lines, as those written to 24h do.
- PC registers from 24h up, other than 28h and 2Ah, read as 0.
- Four bits of the DS chip's register 15 change how the processor sees the VGA:
  10h inverts blanking, 20h inverts vertical sync, and without 40h or 80h blanking
  always reads 0 or 1.
- Most ports of the processor hold 16 bits; some hold fewer or cannot be read.
- Shift row 6 changes no register, but works out signed comparison again.
- 126 of 130 checksums agree, among them all 16 of pictures in 256 random colors. The
  other 4 are bad readings: each picture was read twice, and the other reading agrees. So
  the rule found earlier holds for all pictures, not only for those in one color.
- Not timed: the command for short sloping lines (76h). The emulator takes it to be as fast
  as a straight run.

**IBM's driver 2.10 on the real cart.** With the third diskette the picture had stayed
black. The driver loads files from the directory IBMIAA of drive C:, and the diskette
had them on A: only. In the emulator, with a copy of the cart's hard disk, it
stops at the same point: the 866 steps that were recorded are the same, except how
often it looked at the status register while it waited once. The value 9 in that
register, noted earlier as a riddle, came from the test itself, which had read
registers that do not exist.

### The tests of 31 December 2026

`hardware-test/thirteenth-test` and `fourteenth-test`. Both ran to their end.

- **Bit 3 of the status register** (value 8) is set when the PC reads any register from
  20h up, in use or not, while the processor runs. Reading below 20h, or while the
  processor is halted, does not set it. (Written here earlier: "reading registers
  that do not exist".)
- **OUT instructions set the conditions too.** For ports below 40h, "equal" and
  "negative" stay 0 and the signed comparisons follow the sign; port 44h behaves like a
  normal result.
- Ports 02h to 04h of the processor read 0.
- **Speed of the PC's accesses.** The real PC runs code from the card's ROM half as fast
  as the emulator did. This matters: the self-test at power-on runs from there and
  gives up after a fixed number of looks at the status register, and in the emulator
  it gave up before its memory test was over. The waits in `vid_ibm_ia.c` are now
  chosen from these measurements, and the self-test runs to its end and leaves the
  memory cleared, as on the real card. The PC is still faster than the real one in
  some of them, because the waiting of its instruction fetches cannot be copied
  exactly from within the card.
- Bit 7 of three registers of the GPIB card (0E30h, 0E32h, 0E34h) reads 0 for the
  first six or seven reads after a pause, then 1. This looks like a line that nothing
  drives, and is not emulated.

**IBM's driver 2.10** found its files this time and ran to its end. All 912 recorded
steps are the same in the emulator. The monitor stayed black, but only because of the
way the diskette started the driver. Loaded in the ordinary way, from the CONFIG.SYS of
a disk made in the emulator, it shows its picture on the real cart, and so does
Windows 3.1 (photos: `screenshots/real-cart-*.jpg`).

### The last test of 31 December 2026

`hardware-test/fifteenth-test`. It ran to its end.

**Overlapping multiplications and divisions** showed how the unit works. One circuit does
both, one bit per step and two steps per cycle; `vid_ibm_dcp.c` does the same steps.

- Each step shifts the two halves of the result and adds the operand, subtracts it, or
  does neither. To multiply it shifts right, and signed numbers use Booth's method. To
  divide it shifts left and subtracts or adds by the sign of the remainder, without
  restoring it. Negative numbers are divided as they are. A last step may correct the
  remainder.
- Reading the result waits for the end. The operands are read once, at the start.
- An operation that is started while another runs does not get its operands and takes no
  time. It only changes the kind of operation: whether a step adds anything follows at
  once, whether it adds or subtracts one step later.
- In the last cycle a 64-bit division does start, but the halves of its dividend come one
  place late: the first is left over from the operation before.

This gives the same result in 5,472 of the 5,515 cases in which the card gave the same
answer twice. In the other 245 the card's two answers differ, and in 242 of them one is
the emulated one: the card pauses for memory refresh, and where that falls is chance
(next section). With that in the emulator, about 95% of its answers are those of one run of
the card. Two runs of the card agree in 95.7%.

| Second one starts | Same as the real card |
|---|---|
| after the end of the first | 1,152 of 1,152 |
| before, same kind | 2,080 of 2,080 |
| before, signed and unsigned | 2,070 of 2,080 |
| before, multiplication and division | 3,265 of 3,328 |
| in the last cycles | 2,619 of 2,880 |

**The cases that had differed on 28 December.**

- The drawing (20 of 20) and the checksum (8 of 8) now agree: they were bad readings.
- Conditions 5 and 6 after a load: three of the six came back, each equally often in
  every run of 8,000, for example 182 times. An instruction in between can make it
  disappear or happen more often. In the next test they came back every 13th, 31st, 33rd
  or 53rd time. So memory refresh is behind it; see "Conditions after a load".
- The random series differ in the same way as before. One is right since overlapping
  operations are, one since the exchange below is, and one since 1 January 2027, see
  "Conditions when a product is read late".

**After an exchange of a register with itself** (58rr) the next instruction sees a wrong
value if it uses r: as the operand in bits 4 to 7 it is the instruction's own word,
twice; as the one in bits 0 to 3, also as an address, it is 0. The register itself is
unchanged. This is in the source: 134 of the 138 programs tried give the same as the real
card. The other four load from addresses whose contents the test did not record. A jump
to an address in such a register was not tried. No program is known to do any of this.

**Signals.** Condition 15 follows the vertical sync of the VGA with the polarity of its
mode: in modes of 350 and 480 lines it is true except during the pulse. This is in the
source. Condition 12 was true throughout; it has been true in two tests and false in
two, never changing within one.

**The watch on the PC's memory** compares only bits 0 to 15 of the address and sees every
access of the PC, not only those to the card. Not emulated; no software is known to use
it for memory.

### Memory refresh and the clock

`hardware-test/sixteenth-test`, also of 31 December 2026, and the speed of the 99
programs of the earlier tests.

- **Every 131 cycles the memory cannot be used for 3.** The rhythm is fixed: it did not
  slip in 4,096 probes, and the PC reading a register does not disturb it. It was the
  same in all display modes tried, with small delays that come on top.
- It stops the fetching of instruction words. A word is fetched during the first cycle
  of the word before, or after a jump during the last cycle of the jump, so a
  slow instruction can hide the pause.
- It also holds up the last cycle of a load or a store, and drawing, except for the
  first 4 cycles of a command (5 if it fetches source pixels). The processor goes on
  meanwhile, and the next load or store waits.
- A store, or reading a product or quotient, costs one more cycle if the pause begins in
  one certain cycle.
- **The processor runs at 8.375 MHz**, not at 8.33 as the 120 ns in the article suggest.
  The 131 cycles are then 15.64 microseconds, a usual refresh interval.

With these rules the emulator gives all 49,152 probes of 96 patterns, and the 99
programs take as long as on the card within 0.8%.

In the emulator the rhythm starts again whenever the processor is reset; on the card it
goes on.

### Conditions after a load

`hardware-test/seventeenth-test` and `eighteenth-test`, both of 1 January 2027.

Conditions 4 to 6 (carry, less, greater) after a load or store come from the address.

- With an offset, carry is the top bit of the address and "less" the opposite. Without an
  offset, carry is set and "less" is the top bit. The two forms that step the address set
  neither; they were only tried with addresses below 2 GB.
- **If a refresh begins in the cycle before the access starts, the plain sign and carry of
  the address sum stay instead.** The next conditional jump sees them, also with 3
  instructions in between. It is the same for bytes, halfwords and longwords, 16-bit and
  32-bit offsets and absolute addresses.
- It does not happen with 16-bit offsets of -3 and below, whatever the size. Why is not
  known. (The seventeenth test had only tried -4, where it looked like an exception of
  32-bit loads.)

### What a refresh costs around loads and stores

`hardware-test/eighteenth-test`, 716 programs, most of 512 passes. A load that a refresh holds
up is made in the first cycle after it. What comes with it:

- If 32 bits are loaded and the target of a jump would be fetched in that same cycle, the
  target waits one cycle.
- If the access before ended in the last cycle before the refresh, whatever is fetched in
  that cycle waits one more. After a load of fewer bits only the target of a jump does.
  Reading one of the card's ports counts as such an access as well.
- A 32-bit store whose end is held up is finished one cycle earlier if the next access has
  been waiting for it since the refresh began.
- A load that steps the address back first takes one more cycle if a refresh begins
  together with it. This was measured with 32 bits.
- A call and a return take one cycle more each than was thought, as every taken branch
  does. So does a jump to an address in a register (A4, A6). A load that steps the address
  back first also takes one more.

The first three rules were worked out from the eighteenth test alone. The older tests, which
had not been used, check them:

| Programs without any difference | At first | With the odd moment | Now |
|---|---|---|---|
| The seventh card test, loads repeated 8,000 times | 13 of 18 | 16 of 18 | 18 of 18 |
| The eighth card test, loads | 94 of 108 | 104 of 108 | 108 of 108 |
| The ninth card test, loops | 15 of 36 | 32 of 36 | 36 of 36 |
| The ninth card test, loads and stores | 15 of 348 | 298 of 348 | 336 of 348 |
| The tenth card test, the odd moment | | | 104 of 104 |
| The tenth card test, jumps and pairs of accesses | | | 478 of 501 |

Each program was compared from every place of the rhythm it could have started at, as the
real one is not known. What is left:

- The 12 of the ninth test use addresses above 2 GB. The result and the conditions are
  right, but the time is not: such an access takes more than 16 cycles on the card, and not
  always the same number. No software is known to use these addresses.
- The 23 of the tenth test take 12 cycles or more. They were timed with the multiplication
  unit, which cannot tell 14 cycles from 15, or 16 from more. They show nothing either way.

### Conditions when a product is read late

Conditions 0, 5 and 6 after reading a product or quotient are those of the operation. If
something else was calculated in between, they are not. After an addition, subtraction or
comparison, "less" is the one that left. After a shift it is the opposite of the sign of
what was shifted, and 0 after a shift by 0. There is no overflow in either case. This is
odd, but all 207 random series agree with it, among them the one that could not be
explained before (`eighteenth-test`, part 5, takes it apart instruction by instruction).

### The palette of the real VGA

Measured on the VGA of the Model 80 on 31 December 2026. 86Box's differed, which
only matters to software that does unusual things, as AIX does.

- Writing 3C7h fetches the color at that address for reading, and moves the address on
  by one. Writing 3C8h only sets the address; the fetched color stays. So 3C7h and then
  3C8h gives the fetched color first. 86Box gave the color before the address in
  3C8h, that is number 255 for address 0. Fixed on 1 January 2027.
- Reading the last part of a color fetches the next one. It also gives up a color that
  is half written.
- Reading and writing count their three parts separately.

A VGA with these rules gives the same answers as the real one in all 14 sequences
of the thirteenth test and in all 1,566 reads of AIX's conversation. 86Box as of 1 January
2027 gives 10 of the 14, and 4 before; the others stop in the middle of a color or read
after setting the write address only. No software is known to need them.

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
- Instruction A4 jumps to the address in a register, as A6 calls it. *Measured
  since.*
- Bit 1000h of the display control register also selects the card's own picture. The
  drivers use it for 640x480. Not measured.
- The card can watch ports of the PC. The program has it watch the VGA palette
  (3C8h and 3C9h). *Measured:* an access sets flag 19 of the processor. The program
  then calls the PC by dividing by zero (see above).
- A reset clears the status register. *Measured since.*

With these and the results of 29 December, the DOS driver, the Windows 3.1 driver
(2.10) and the OS/2 1.3 driver (2.01) run, unmodified. With a
color monitor (ID 14) they show 640x480. Both systems were also run with the large
monochrome monitor of the MDS (ID 7), OS/2 at 1600x1200.

**AIX** (driver 1.2.1) starts up to its login prompt. It
writes 0 to 3C7h, then 0 to 3C8h, and then reads 768 bytes from 3C9h. 86Box's VGA
answered that beginning with the last color, which made the background green. With
86Box as of 1 January 2027 it is black. A real VGA is one place off as well, but begins with the right color; see
[the palette of the real VGA](#the-palette-of-the-real-vga). AIX first asks port 3C7h whether the VGA is
being read or written. The opposite answer makes no difference to the colors.

IBM's license for these drivers forbids disassembling them, so please look only
at what they do to the card. For the record, what was looked at here beyond
that: the instruction words the emulator did not know, a count of the kinds of
instruction used, the emulated processor's registers at the points where it
stopped, when it changed its flags, and what it wrote to the drawing registers and
to the card memory through which it talks to the PC: the request number, a marker
and the colors it hands over; which of its signals the card's program asks for,
and at what address; and what the PC reads from ports and card memory after the
card's first answer; every access that AIX makes to the palette of the VGA; and which
registers, ports and card memory the self-test in the card's ROM uses, and how often.
The programs were not disassembled.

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
