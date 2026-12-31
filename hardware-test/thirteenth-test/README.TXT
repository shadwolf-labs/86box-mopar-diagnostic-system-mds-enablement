DISPLAY CARD TEST 5

A diskette that starts the computer by itself. (DOS, IBM's driver, and the last
part, which contains IBM's program for the card, are not in this folder.)

DRVLOG starts IBM's DOS driver 2.10 and writes down every access it makes to the
card's ports. This time the driver also finds its files, which it wants on C:.

IATST11 then does the numbered steps:

  1  which registers set bit 3 of the status register, the processor's signal 12,
     bit 7 of three registers of the GPIB card, the VGA's palette
  2  what an instruction leaves behind for the next one
  3  setting the program address with 0Eh, 10h and 12h
  4  the end of the list of test 4
  5  puts the card back

Run on 31 December 2026: complete, 2,935 results, nothing froze. The driver ran to
its end: its 912 recorded steps are the same in the emulator. The monitor stayed
black. The recording is not here, because it ends with a copy of card memory.
