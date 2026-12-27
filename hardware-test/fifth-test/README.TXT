IBM IMAGE ADAPTER/A HARDWARE TEST 5

Reads the other two quarters of the card's ROM and measures its display
timing. Does not write to the hard disk or change any settings. Takes about
one or two minutes.

1. Turn the MDS off. Unplug any vehicle cables.
2. Start it from the PC DOS 3.30 diskette, NOT the MDS install diskette.
3. At A> put this diskette in (not write-protected).
4. Type  IATEST5  and press Enter, then press a key when asked.

What you should notice:

  three rising beeps .... THE REST OF THE ROM WAS READ
                          (within the first half minute)
  short beep ............ a part was saved (3 parts)
  three high beeps ...... finished
  warble ................ diskette error: press a key to retry

The screen shows shades, noise or nothing for a while, may jump between
sizes, and then goes back to normal.

If you hear nothing at all for 10 minutes, wait until the diskette light is
off and turn the computer off. Parts already saved are safe. To carry on
after a part that got stuck, start again as above and type the number of the
next part after the name. If part 2 got stuck:

  IATEST5 3

Afterwards copy PART1.OUT, PART2.OUT and PART3.OUT.
