DISPLAY CARD TEST 9, THE ODD MOMENT

A diskette that starts the computer by itself. (DOS and the last part, which
contains IBM's program for the card, are not in this folder.)

After a load or store with an address that is added up, the next conditional jump now
and then goes the wrong way. This finds out when.

  1  how long a few instructions take that were never timed: calls, returns, jumps,
     and the use of a value that was just loaded
  2  20 kinds of load and store, with 0 to 3 instructions before the jump, 1,536 passes
     each. Every pass starts with a probe that shows where the pause for memory refresh
     is, and with a wait of random length, so that every place comes up
  3  the loops of tests 7 and 8 again, with one thing changed at a time
  4  puts the normal picture back

Run on 1 January 2027: complete, 1,870 results, nothing froze. The answer is in
docs/hardware-notes.md, "Conditions after a load".
