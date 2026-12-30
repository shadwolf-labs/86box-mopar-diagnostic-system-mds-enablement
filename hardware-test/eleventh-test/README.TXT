DISPLAY CARD TEST 3

A diskette that starts the computer by itself, with IBM's DOS driver 2.10 for
the card. (IBM's files and DOS are not in this folder.) It starts IATST10, which
has 6 parts and takes about ten minutes:

  1  what the PC can see of the card while IBM's card program runs
  2  which instruction words set bit 2 of the status register
  3  the same, for writes to the processor's own ports
  4  what a PC access to the VGA palette does
  5  conditions 8 to 15, the return stack, jumps through a register
  6  puts the card back

Run on 29 December 2026. The picture went black while DOS loaded the driver and
did not come back, but the tests ran. Part 1 is from a start with the driver;
the driver was not running properly then (see docs/hardware-notes.md). Parts 2
to 6 load their own programs into the card.
