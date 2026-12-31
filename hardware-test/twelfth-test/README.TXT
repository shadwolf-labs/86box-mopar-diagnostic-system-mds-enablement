DISPLAY CARD TEST 4

A diskette that starts the computer by itself. (DOS, IBM's driver, and the last
part, which contains IBM's program for the card, are not in this folder.)

DRVLOG starts IBM's DOS driver 2.10 the way DOS does and writes down every access
it makes to the card's ports. It keeps nothing of the driver itself.

IATST11 then does 305 numbered steps:

  1  the VGA's palette, the GPIB card, card memory after a reset, division by 0,
     the signals of the VGA, 1-bit pixels
  2  random series, one instruction longer each time
  3  checksums of pictures
  4  the PC's registers that no software uses
  5  the processor's ports
  6  puts the card back

If a step freezes the computer, the next start goes on after it.

Run on 30 December 2026. It froze at steps 164 (writing PC register 1Ah) and 291
(writing port 01h of the processor) and was stopped there for the night, with
21,570 of 22,308 results. The end of the list is in the next test.

The driver gave up early because this diskette lacked its files on drive C:. The
emulator does the same, at the same point, with a copy of the cart's hard disk.
The recording is not here, because it ends with a copy of card memory.
