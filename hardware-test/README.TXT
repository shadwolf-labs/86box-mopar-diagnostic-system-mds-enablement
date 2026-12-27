IBM IMAGE ADAPTER/A HARDWARE TEST 3

Does not write to the hard disk or change any settings.

1. Turn the MDS off. Unplug any vehicle cables.
2. Start it from the PC DOS 3.30 diskette, NOT the MDS install diskette.
3. At A> put this diskette in (not write-protected).
4. Type  IATEST3  and press Enter, then press a key when asked.

The picture will freeze and then go black. Listen instead:

  short beep ............ a part was saved (6 parts)
  two rising beeps ...... THE CARD ANSWERED
  three high beeps ...... finished
  three long low tones .. the card never answered; finished
  warble ................ diskette error: press a key to retry

It normally finishes by itself. If you hear nothing at all for 10 minutes,
wait until the diskette light is off and turn the computer off. Parts already
saved are safe. To carry on after a part that got stuck, start again as above
and type the number of the next part after the name. If part 3 got stuck:

  IATEST3 4

Afterwards copy ALL the .OUT files.
