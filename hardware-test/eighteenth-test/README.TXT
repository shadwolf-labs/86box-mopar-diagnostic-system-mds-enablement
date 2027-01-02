DISPLAY CARD TEST 10, LOADS, STORES AND THE PAUSE

A diskette that starts the computer by itself. (DOS and the last part, which
contains IBM's program for the card, are not in this folder.)

Every 131 cycles the card's memory pauses for 3. Test 9 had shown that this can change
what a load leaves behind, and that some programs then take a cycle more or less.
This finds out which, and why.

  1  a load or store, and then a jump: 441 combinations
  2  two loads or stores close together: 60 combinations
  3  which offsets show the odd moment of test 9, and which do not: 104 programs
  4  addresses that are stepped, addresses above 2 GB, and two more kinds of jump
  5  the one random series of test 5 that could not be explained, with one
     instruction after the other taken out: 42 programs
  6  puts the normal picture back

Most programs run 512 times, each time after a wait of random length, so that the pause
falls in every place. The time is taken with two multiplications: the second one
interrupts the first, and the product tells how many cycles lie between them, up to 13.

Run on 1 January 2027: complete, 2,870 results, nothing froze. The answers are in
docs/hardware-notes.md, from "Conditions after a load" on.
