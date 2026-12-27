IBM IMAGE ADAPTER/A HARDWARE TEST 4

Reads the missing half of the card's ROM, then measures what is not yet
known about the card. Does not write to the hard disk or change any
settings. Takes about 5 minutes.

1. Turn the MDS off. Unplug any vehicle cables.
2. Start it from the PC DOS 3.30 diskette, NOT the MDS install diskette.
3. At A> put this diskette in (not write-protected).
4. Type  IATEST4  and press Enter, then press a key when asked.

What you should notice:

  three rising beeps .... THE MISSING HALF OF THE ROM WAS READ
                          (within the first minute)
  short beep ............ a part was saved (5 parts)
  two rising beeps ...... the card answered
  three high beeps ...... finished
  three long low tones .. the card never answered; finished
  warble ................ diskette error: press a key to retry

The screen freezes, goes black and may show garbage for most of the test.
Near the end it should show colored bars twice, then rows of characters.
A photo of the bars and of the characters would help.

If you hear nothing at all for 10 minutes, wait until the diskette light is
off and turn the computer off. Parts already saved are safe. To carry on
after a part that got stuck, start again as above and type the number of the
next part after the name. If part 3 got stuck:

  IATEST4 4

Afterwards copy ALL the .OUT files.
