DISPLAY CARD TEST 8, THE STROBE

A diskette that starts the computer by itself. (DOS and the last part, which
contains IBM's program for the card, are not in this folder.)

It measures how often, and for how long, the card's processor pauses. A probe shows
whether there was a pause between two instructions. It is repeated at a fixed
distance, like a strobe light on a turning wheel, and the distance is changed one
cycle at a time.

  1  96 distances, 512 probes each; three of them with 4,096 probes
  2  other instructions in the probe, and between probes
  3  other display modes, and the PC reading card memory or a register meanwhile
  4  loads after which a condition is sometimes read too late
  5  puts the normal picture back

Run on 31 December 2026: complete, 1,297 results, nothing froze. The emulator gives
all 49,152 probes of the 96 distances, if each starts at the right point of the
rhythm.
