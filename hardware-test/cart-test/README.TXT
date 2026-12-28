MDS CART TEST

Two tests, one after the other. Together they take about five minutes. They
do not write to the hard disk or change any saved settings.

1. Turn the MDS off. Unplug the cables of the vehicle testers (DRB II and
   DRB III) and the telephone line. Leave the keyboard plugged in.
2. Start it from the PC DOS 3.30 diskette, NOT the MDS install diskette.
3. At A> put this diskette in (not write-protected).
4. Type  TEST  and press Enter, then press a key when asked.
   FIRST TEST: the screen freezes, shows noise and colors or nothing, may
   jump between sizes, and comes back by itself. The monitor may click.
     short beep ............ a part was saved (5 parts)
     three high beeps ...... finished
5. The SECOND TEST asks for a key again. Press one, then leave the keyboard
   alone. It has 6 parts and also ends with three high beeps.
6. When it says that you can take the diskette out, you are done. Turn the
   computer off and on again before you use the MDS.
7. Copy ALL the .OUT files from the diskette (there are 11).

If something goes wrong:
  warble ................ diskette error: press a key to retry
  three long low tones .. the display card never answered. The second test
                          still follows.
  nothing for 10 minutes  wait until the diskette light is off and turn the
                          computer off. Parts already saved are safe.
                          Start again and type the number of the NEXT part:
                          after 2 short beeps part 3 got stuck, so type
                             IATEST6 4      in the first test
                             CARTTEST 4     in the second test
                          and afterwards CARTTEST, if it has not run yet.
