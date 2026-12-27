GPIB CARD TEST 2

Measures what the first test could not reach on the National Instruments
GPIB card, and what the keyboard does with a byte it cannot send yet. It
does not write to the hard disk or change any saved settings.
It takes about a minute.

1. Turn the MDS off. Unplug the cables of the vehicle testers (DRB II and
   DRB III) from the cart. Leave the keyboard plugged in.
2. Start it from the PC DOS 3.30 diskette, NOT the MDS install diskette.
3. At A> put this diskette in (not write-protected).
4. Type  GPIBTST2  and press Enter.
   It should say "MC-GPIB card found." If it says that no card was found,
   go on anyway.
5. Press a key, then leave the keyboard alone.

What you should notice:

  short beep and "saved" ... a part was saved (6 parts)
  three high beeps ......... finished
  warble ................... diskette error: press a key to try again

The keyboard lights may blink.

If nothing happens for 3 minutes, wait until the diskette light is off and
turn the computer off. Parts already saved are safe. To carry on after a part
that got stuck, start again as above and type the number of the next part
after the name. If part 4 got stuck:

  GPIBTST2 5

When it is finished, turn the computer off and on again before you use the
MDS. Then copy ALL the .OUT files from the diskette.
