; CARTTEST - runs test scripts on the National Instruments MC-GPIB card and the
; serial ports of a Mopar Diagnostic System, and measures the PS/2 itself.
;
; Reads CART1.DAT, CART2.DAT ... and writes CART1.OUT, CART2.OUT ...  Each
; script is loaded completely before it runs.  Nothing is written but the .OUT
; files on the diskette.
;
; While it runs, the GPIB card is told to use no interrupt and no DMA, through
; its POS register 3, so that a test cannot disturb the PC.  The old value is put
; back at the end, and the PC sets it again at every start in any case.
;
; Build: nasm -f bin -o CARTTEST.COM carttest.asm
        org     100h
        cpu     286
OUTSZ   equ     32768
ID_GPIB equ     5333h

start:  mov     sp, stack_top
        mov     bx, PARAS
        mov     ah, 4ah
        int     21h
        mov     dx, m_hello
        call    print
        mov     ax, 0c400h
        int     15h
        mov     [posbase], dx
        mov     dx, m_nops2
        jc      fatal
        mov     ax, ID_GPIB
        call    find
        mov     al, [slot]
        mov     [gslot], al
        or      al, al
        mov     dx, m_nocard
        jz      .say
        mov     si, pos                 ; keep what the PC had set
        mov     di, gpos
        mov     cx, 4
        push    ds
        pop     es
        cld
        rep     movsw
        mov     ah, [pos+2]
        and     ah, 0feh
        xor     al, al
        mov     [iobase], ax
        mov     dl, 3
        mov     ah, 1fh                 ; no interrupt, no DMA
        call    setpos
        mov     dx, m_card
.say:   call    print
        mov     bx, OUTSZ/16            ; result buffer
        mov     ah, 48h
        int     21h
        mov     dx, m_memory
        jc      fatal
        mov     [outseg], ax
        mov     bx, 0ffffh              ; script buffer: all that is left
        mov     ah, 48h
        int     21h
        mov     [inparas], bx
        mov     ah, 48h
        int     21h
        mov     dx, m_memory
        jc      fatal
        mov     [inseg], ax
        mov     ax, 2524h               ; report disk errors to the program
        mov     dx, int24
        int     21h
        mov     ax, 2e01h               ; verify disk writes
        xor     dl, dl
        int     21h
        mov     dx, m_go
        call    print
        mov     ah, 0
        int     16h
        cmp     al, 27
        je      quit
        mov     si, 80h                 ; "CARTTEST 4" starts at part 4
        lodsb
        mov     cl, al
        xor     ch, ch
        jcxz    part
.arg:   lodsb
        cmp     al, '1'
        jb      .skip
        cmp     al, '9'
        ja      .skip
        mov     [f_in+4], al
        mov     [f_out+4], al
.skip:  loop    .arg

part:   call    load                    ; CF = no such part: finished
        jc      alldone
        call    create
        mov     word [outlen], 0
        mov     ax, [inseg]
        mov     [inptr+2], ax
        mov     word [inptr], 0
        mov     si, sig
        mov     cx, siglen
.sig:   lodsb
        call    putb
        loop    .sig
        mov     [mark], sp
next:   call    getb
        cmp     al, 22
        ja      damaged
        xor     ah, ah
        mov     bx, ax
        shl     bx, 1
        call    [table+bx]
        jmp     next
table:  dw      endpart, c_text, c_out, c_in, c_outw, c_inw, c_dump, c_delay
        dw      c_short, c_watch, c_outwatch, c_peek, c_pin, c_pout, c_kbd
        dw      c_find, c_setpos, c_sense
        dw      c_card, c_base, c_poke, c_slots, c_speed

endpart:
        mov     sp, [mark]
        call    flush
        mov     ah, 3eh
        mov     bx, [h_out]
        int     21h
        mov     ax, 1500                ; short beep: part saved
        mov     cx, 2
        call    tone
        mov     dx, m_saved
        call    print
        inc     byte [f_in+4]
        inc     byte [f_out+4]
        jmp     part
alldone:
        mov     cx, 3                   ; three high beeps: finished
.hi:    push    cx
        mov     ax, 2000
        mov     cx, 4
        call    tone
        mov     ax, 4
        call    ticks
        pop     cx
        loop    .hi
        mov     dx, m_done
        call    print
quit:   call    restore
        mov     ax, 4c00h
        int     21h
damaged:
        mov     dx, m_bad
fatal:  call    print
        mov     ax, 200
        mov     cx, 18
        call    tone
        call    restore
        mov     ax, 4c01h
        int     21h

; give the GPIB card its settings back
restore:
        mov     al, [gslot]
        or      al, al
        jz      .ret
        mov     [slot], al
        mov     dl, 3
        mov     ah, [gpos+3]
        call    setpos
.ret:   ret

; 1: print text.  length byte, characters
c_text: call    getb
        mov     cl, al
        xor     ch, ch
.next:  call    getb
        mov     dl, al
        mov     ah, 2
        push    cx
        int     21h
        pop     cx
        loop    .next
        ret

; 2: write a card register.  offset byte, value byte
c_out:  call    port
        call    getb
        out     dx, al
        ret

; 3: read a card register.  offset byte -> value byte
c_in:   call    port
        in      al, dx
        jmp     putb

; 4: write two registers with one 16-bit access.  offset byte, value word
c_outw: call    port
        call    getw
        out     dx, ax
        ret

; 5: read two registers with one 16-bit access.  offset byte -> value word
c_inw:  call    port
        in      ax, dx
        jmp     putw

; 6: read consecutive I/O ports of the card, one byte each.
;    offset word, count word -> the bytes
c_dump: call    getw
        add     ax, [iobase]
        mov     dx, ax
        call    getw
        mov     cx, ax
.next:  in      al, dx
        call    putb
        inc     dx
        loop    .next
        ret

; 7: delay.  timer ticks byte
c_delay:
        call    getb
        xor     ah, ah
        jmp     ticks

; 8: short delay.  number of memory refresh intervals (15 microseconds), word
c_short:
        call    getw
        mov     cx, ax
.next:  call    interval
        loop    .next
        ret

; 9: record how a card register changes.  offset byte, intervals word, most
;    changes byte -> first value, then (interval word, new value byte) for each
;    change, then FFFFh and the last value
c_watch:
        call    port
        mov     si, dx                  ; SI = port
        mov     byte [first], 0
        jmp     watch

; 10: write a card register and then as 9.  offset, value, then as 9
c_outwatch:
        call    port
        mov     bx, dx
        call    getb
        mov     [firstval], al
        mov     [firstport], bx
        mov     byte [first], 1
        call    port
        mov     si, dx
watch:  call    getw
        mov     bp, ax                  ; BP = intervals left
        call    getb
        mov     bh, al                  ; BH = changes left
        xor     cx, cx                  ; CX = intervals since the start
        cli
        call    interval                ; start on an edge
        cmp     byte [first], 0
        je      .go
        mov     dx, [firstport]
        mov     al, [firstval]
        out     dx, al
.go:    mov     dx, si
        in      al, dx
        mov     bl, al                  ; BL = value now
        call    putb
.loop:  in      al, dx
        cmp     al, bl
        jne     .new
.time:  in      al, 61h
        and     al, 10h
        cmp     al, [refresh]
        je      .loop
        mov     [refresh], al
        inc     cx
        dec     bp
        jnz     .loop
.end:   sti
        mov     ax, 0ffffh
        call    putw
        mov     al, bl
        jmp     putb
.new:   mov     bl, al
        mov     ax, cx
        call    putw
        mov     al, bl
        call    putb
        dec     bh
        jnz     .time
        jmp     .end

; 11: copy PC memory to the results.  segment, offset, length words
c_peek: call    getw
        push    ax
        call    getw
        mov     si, ax
        call    getw
        mov     cx, ax
        pop     es
.next:  mov     al, [es:si]
        inc     si
        call    putb
        loop    .next
        ret

; 12: read any I/O port.  port word -> value byte
c_pin:  call    getw
        mov     dx, ax
        in      al, dx
        jmp     putb

; 13: write any I/O port.  port word, value byte
c_pout: call    getw
        mov     dx, ax
        call    getb
        out     dx, al
        ret

; 14: does a byte that the keyboard could not send survive?  The keyboard is
;     reset, which makes it test itself and then send AAh.
;     mode byte: bit 0 = switch the keyboard interface off while it tests
;                bit 1 = and give the controller its self-test command (AAh)
;                bit 2 = switch it off 50 ms later, when the test has begun
;                bit 3 = with bit 2: 500 ms later, when it has ended
;     -> command byte of the controller,
;        answer to the reset (FFh if none), after how many intervals (word),
;        controller status 1.5 s later,
;        answer to the self-test (0 if not done), after how many intervals (word),
;        then up to 4 bytes received within 2 s, each with its time:
;        value, intervals (low word, high byte); FFh where there was none
c_kbd:  call    getb
        mov     [mode], al
        cli
        call    drain
        mov     al, 20h                 ; read the command byte
        call    kcmd
        call    kget
        mov     [saved], al
        call    putb
        call    kopen
        call    drain
        mov     al, 0ffh                ; keyboard: reset
        call    kdata
        call    kget
        push    cx
        call    putb
        pop     ax
        call    putw
        test    byte [mode], 1
        jz      .open
        test    byte [mode], 4          ; first let its test begin (50 ms), or
        jz      .now                    ; let it end (500 ms)
        mov     cx, 3300
        call    pause
        test    byte [mode], 8
        jz      .now
        mov     cx, 30000
        call    pause
.now:   mov     al, 0adh                ; switch the interface off
        call    kcmd
        mov     cx, 50000
        call    pause
        mov     cx, 50000
        call    pause
        in      al, 64h
        call    putb
        xor     al, al
        xor     cx, cx
        test    byte [mode], 2
        jz      .noself
        mov     al, 0aah
        call    kcmd
        call    kget
.noself:
        push    cx
        call    putb
        pop     ax
        call    putw
        call    kopen
        jmp     .listen
.open:  mov     cx, 4
.none:  xor     al, al
        call    putb
        loop    .none
.listen:
        mov     bl, 4                   ; places left
        xor     cx, cx
        xor     bh, bh                  ; BH:CX = intervals
.wait:  in      al, 64h
        test    al, 1
        jz      .no
        in      al, 60h
        or      bl, bl
        jz      .no
        call    putb
        mov     ax, cx
        call    putw
        mov     al, bh
        call    putb
        dec     bl
.no:    call    interval
        inc     cx
        jnz     .wait
        inc     bh
        cmp     bh, 2
        jb      .wait
.pad:   or      bl, bl
        jz      .done
        mov     ax, 0ffffh
        call    putw
        mov     ax, 0ffffh
        call    putw
        dec     bl
        jmp     .pad
.done:  mov     al, 60h                 ; put the command byte back
        call    kcmd
        mov     al, [saved]
        call    kdata
        mov     al, 0aeh
        call    kcmd
        sti
        ret

; keyboard on, mouse off, no interrupts, the rest as it was
kopen:  mov     al, 60h
        call    kcmd
        mov     al, [saved]
        and     al, 0ech
        or      al, 20h
        jmp     kdata
kcmd:   call    kready
        out     64h, al
        jmp     kready
kdata:  call    kready
        out     60h, al
kready: push    ax                      ; wait until the controller takes a byte
        push    cx
        mov     cx, 0ffffh
.wait:  in      al, 64h
        test    al, 2
        loopnz  .wait
        pop     cx
        pop     ax
        ret
drain:  mov     cx, 700                 ; throw away what is waiting (10 ms)
.next:  in      al, 64h
        test    al, 1
        jz      .no
        in      al, 60h
.no:    call    interval
        loop    .next
        ret
kget:   xor     cx, cx                  ; -> AL = byte or FFh, CX = intervals
.wait:  in      al, 64h
        test    al, 1
        jnz     .got
        call    interval
        inc     cx
        jnz     .wait
        dec     cx
        mov     al, 0ffh
        ret
.got:   in      al, 60h
        ret

; 15: find a card by its ID.  ID word -> slot (0 = not there), 8 POS bytes
c_find: call    getw
        call    find
        mov     al, [slot]
        call    putb
        mov     si, pos
        mov     cx, 8
.next:  lodsb
        call    putb
        loop    .next
        ret

; 16: write a POS register of the card found last.  number, value bytes
;     -> what it reads as afterwards.  Not done if no card was found.
c_setpos:
        call    getb
        mov     dl, al
        call    getb
        mov     ah, al
        call    setpos
        jmp     putb

; 17: from which color on does the VGA report a monitor?  Bit 4 of port 3C2h
;     compares the picture's voltage with a fixed one.  The whole screen gets
;     gray levels 0-63 for a moment each.
;     -> for each: all readings ORed, all readings ANDed
c_sense:
        cli
        mov     dx, 3c7h                ; keep color 0
        xor     al, al
        out     dx, al
        mov     dx, 3c9h
        in      al, dx
        mov     bl, al
        in      al, dx
        mov     bh, al
        in      al, dx
        push    ax
        push    bx
        xor     bl, bl
.level: mov     bh, bl
        call    .color
        mov     cx, 1300                ; more than one frame
        mov     ah, 0
        mov     bh, 0ffh
        mov     dx, 3c2h
.read:  in      al, dx
        or      ah, al
        and     bh, al
        call    interval
        loop    .read
        mov     al, ah
        call    putb
        mov     al, bh
        call    putb
        inc     bl
        cmp     bl, 64
        jb      .level
        pop     bx
        mov     dx, 3c8h
        xor     al, al
        out     dx, al
        inc     dx
        mov     al, bl
        out     dx, al
        mov     al, bh
        out     dx, al
        pop     ax
        out     dx, al
        sti
        ret
.color: mov     dx, 3c8h
        xor     al, al
        out     dx, al
        inc     dx
        mov     al, bl
        out     dx, al
        out     dx, al
        out     dx, al
        ret

; 18: end the part here if there is no GPIB card.  -> its slot, its original
;     POS bytes
c_card: mov     al, [gslot]
        call    putb
        mov     si, gpos
        mov     cx, 8
.next:  lodsb
        call    putb
        loop    .next
        cmp     byte [gslot], 0
        jne     .ret
        jmp     endpart
.ret:   ret

; 19: the I/O address that the register commands add their offset to.  word;
;     0 = the GPIB card again
c_base: call    getw
        or      ax, ax
        jnz     .set
        mov     ah, [gpos+2]
        and     ah, 0feh
        xor     al, al
.set:   mov     [iobase], ax
        ret

; 20: write the 16 bytes at 0040:00F0, which IBM reserved for programs to use
;     freely.  16 bytes
c_poke: push    40h
        pop     es
        mov     di, 0f0h
        mov     cx, 16
.next:  call    getb
        mov     [es:di], al
        inc     di
        loop    .next
        ret

; 21: the 8 POS registers of the cards in all 8 slots -> 64 bytes
c_slots:
        mov     bl, 1
.slot:  mov     ax, 0c401h
        push    bx
        int     15h
        pop     bx
        mov     dx, [posbase]
        mov     cx, 8
.pos:   in      al, dx
        call    putb
        inc     dx
        loop    .pos
        inc     bl
        cmp     bl, 8
        jbe     .slot
        jmp     leave

; 22: how long the PC takes for simple work.  number of the loop
;     -> how far channel 0 of the timer has counted down, word.  It counts in
;     twos, 1.193182 million times a second
c_speed:
        call    getb
        xor     ah, ah
        shl     ax, 1
        mov     si, ax
        mov     bx, [loops+si]
        push    ds
        push    40h
        pop     es
        cld
        cli
        call    interval
        call    interval
        mov     al, 0
        out     43h, al
        in      al, 40h
        mov     ah, al
        in      al, 40h
        xchg    al, ah
        push    ax
        call    bx
        mov     al, 0
        out     43h, al
        in      al, 40h
        mov     ah, al
        in      al, 40h
        xchg    al, ah
        pop     bx
        sub     bx, ax
        sti
        pop     ds
        mov     ax, bx
        jmp     putw
loops:  dw      l_none, l_loop, l_add, l_mul, l_div, l_read, l_write, l_rom, l_vread, l_vwrite, l_in61, l_in3da, l_shift, l_jump
l_none: ret
l_loop: mov     cx, 2000
.a:     loop    .a
        ret
l_add:  mov     cx, 500
.a:
%rep 16
        add     ax, dx
%endrep
        loop    .a
        ret
l_mul:  mov     cx, 100
.a:     mov     ax, 0a5a5h
        mul     ax
        mov     ax, 0a5a5h
        mul     ax
        loop    .a
        ret
l_div:  mov     cx, 100
.a:     xor     dx, dx
        mov     ax, 0a5a5h
        mov     bx, 1234
        div     bx
        loop    .a
        ret
l_read: xor     si, si
        mov     cx, 4000
        push    ds
        push    1000h
        pop     ds
        rep     lodsw
        pop     ds
        ret
l_write:
        mov     es, [outseg]            ; far end of the result buffer
        mov     di, 4000h
        mov     cx, 2000
        rep     stosw
        ret
l_rom:  xor     si, si
        mov     cx, 4000
        push    ds
        push    0f000h
        pop     ds
        rep     lodsw
        pop     ds
        ret
l_vread:
        mov     si, 1000h
        mov     cx, 1000
        push    ds
        push    0b800h
        pop     ds
        rep     lodsw
        pop     ds
        ret
l_vwrite:
        push    0b800h
        pop     es
        mov     di, 1000h               ; second page: not visible
        mov     cx, 1000
        mov     ax, 0720h
        rep     stosw
        ret
l_in61: mov     cx, 1000
.a:     in      al, 61h
        loop    .a
        ret
l_in3da:
        mov     dx, 3dah
        mov     cx, 1000
.a:     in      al, dx
        loop    .a
        ret
l_shift:
        mov     cx, 500
.a:     shl     ax, 7
        ror     dx, 3
        loop    .a
        ret
l_jump: mov     cx, 1000
.a:     jmp     short .b
        nop
.b:     push    ax
        pop     ax
        loop    .a
        ret

port:   call    getb                    ; offset byte of the script -> DX = port
        xor     ah, ah
        add     ax, [iobase]
        mov     dx, ax
        ret

; wait for the next memory refresh (every 15.1 microseconds on every PS/2)
interval:
        push    ax
.wait:  in      al, 61h
        and     al, 10h
        cmp     al, [refresh]
        je      .wait
        mov     [refresh], al
        pop     ax
        ret
pause:  call    interval
        loop    pause
        ret

; look for a card in slots 1-8.  AX = ID -> [slot] (0 = none), [pos]
find:   mov     [wanted], ax
        mov     bl, 1
.slot:  mov     ax, 0c401h
        push    bx
        int     15h
        pop     bx
        mov     dx, [posbase]
        mov     di, pos
        mov     cx, 8
.pos:   in      al, dx
        mov     [di], al
        inc     dx
        inc     di
        loop    .pos
        mov     ax, [pos]
        cmp     ax, [wanted]
        je      .hit
        inc     bl
        cmp     bl, 8
        jbe     .slot
        xor     bl, bl
.hit:   mov     [slot], bl
leave:  mov     ax, 0c402h
        mov     bl, 1
        int     15h
        ret

; write POS register DL of the card in [slot] with AH -> AL = what it reads as
setpos: mov     al, 0ffh
        cmp     byte [slot], 0
        je      .ret
        push    dx
        push    ax
        mov     ax, 0c401h
        mov     bl, [slot]
        int     15h
        pop     ax
        pop     dx
        xor     dh, dh
        add     dx, [posbase]
        mov     al, ah
        out     dx, al
        jmp     short $+2
        in      al, dx
        push    ax
        call    leave
        pop     ax
.ret:   ret

ticks:  push    es                      ; wait AX timer ticks
        push    cx
        push    si
        push    40h
        pop     es
        mov     cx, ax
        mov     si, [es:6ch]
.again: mov     ax, [es:6ch]
        sub     ax, si
        cmp     ax, cx
        jbe     .again
        pop     si
        pop     cx
        pop     es
        ret

tone:   push    cx                      ; AX = pitch in Hz, CX = ticks
        mov     bx, ax
        mov     dx, 12h
        mov     ax, 34ddh
        div     bx
        mov     bx, ax
        mov     al, 0b6h
        out     43h, al
        mov     al, bl
        out     42h, al
        mov     al, bh
        out     42h, al
        in      al, 61h
        or      al, 3
        out     61h, al
        pop     ax
        call    ticks
        in      al, 61h
        and     al, 0fch
        out     61h, al
        ret

print:  mov     ah, 9
        int     21h
        ret

; the script is one block of memory; all registers but AX are preserved
getb:   push    es
        push    bx
        les     bx, [inptr]
        mov     al, [es:bx]
        inc     bx
        cmp     bx, 16
        jb      .keep
        xor     bx, bx
        inc     word [inptr+2]
.keep:  mov     [inptr], bx
        pop     bx
        pop     es
        ret
getw:   call    getb
        push    ax
        call    getb
        mov     ah, al
        push    bp
        mov     bp, sp
        mov     al, [bp+2]
        pop     bp
        add     sp, 2
        ret

putw:   push    ax
        call    putb
        pop     ax
        mov     al, ah
putb:   push    es
        push    bx
        mov     es, [outseg]
        mov     bx, [outlen]
        mov     [es:bx], al
        inc     bx
        mov     [outlen], bx
        cmp     bx, OUTSZ
        pop     bx
        pop     es
        jb      .done
        call    flush
.done:  ret

; disk errors come back as carry instead of a question nobody can see
int24:  mov     al, 3
        iret

; after an error: a few silent retries, then a warble and wait for a key
trouble:
        inc     byte [tries]
        cmp     byte [tries], 6
        jb      .again
        mov     byte [tries], 0
        mov     cx, 4
.warble:
        push    cx
        mov     ax, 1200
        mov     cx, 1
        call    tone
        mov     ax, 500
        mov     cx, 1
        call    tone
        pop     cx
        loop    .warble
        mov     dx, m_disk
        call    print
        mov     ah, 1                   ; ignore keys pressed earlier
.drain: int     16h
        jz      .key
        mov     ah, 0
        int     16h
        mov     ah, 1
        jmp     .drain
.key:   mov     ah, 0
        int     16h
.again: mov     ah, 0dh                 ; disk reset
        int     21h
        ret

; read the next script into memory and check it.  CF set: no more scripts
load:   mov     byte [tries], 0
.open:  mov     ax, 3d00h
        mov     dx, f_in
        int     21h
        jnc     .opened
        cmp     ax, 2                   ; file not found
        je      .none
        call    trouble
        jmp     .open
.none:  stc
        ret
.opened:
        mov     [h_in], ax
        mov     ax, [inseg]
        mov     [inptr+2], ax
.read:  mov     ax, [inptr+2]
        mov     bx, [inseg]
        add     bx, [inparas]
        sub     bx, ax
        cmp     bx, 400h                ; room for another 16 KB?
        mov     dx, m_memory
        jb      fatal
        mov     bx, [h_in]
        mov     cx, 4000h
        push    ds
        mov     ds, ax
        xor     dx, dx
        mov     ah, 3fh
        int     21h
        pop     ds
        jc      .retry
        mov     cx, ax
        shr     ax, 4
        add     [inptr+2], ax
        cmp     cx, 4000h
        je      .read
        call    closein
        ; file length = whole 16-byte paragraphs.  The last word is a checksum
        ; that makes the sum of all words zero.
        mov     ax, [inptr+2]
        sub     ax, [inseg]
        mov     [scriptparas], ax
        mov     cx, ax
        jcxz    .bad
        mov     dx, [inseg]
        xor     bx, bx
        push    ds
.para:  mov     ds, dx
        xor     si, si
%rep 8
        lodsw
        add     bx, ax
%endrep
        inc     dx
        loop    .para
        pop     ds
        or      bx, bx
        jnz     .bad
        clc
        ret
.retry: call    closein
.bad:   call    trouble
        jmp     .open
closein:
        mov     ah, 3eh
        mov     bx, [h_in]
        int     21h
        ret

create: mov     byte [tries], 0
        mov     word [outpos], 0
        mov     word [outpos+2], 0
.again: mov     ah, 3ch
        xor     cx, cx
        mov     dx, f_out
        int     21h
        jnc     .ok
        call    trouble
        jmp     .again
.ok:    mov     [h_out], ax
        ret

flush:  pusha
        push    es
        mov     byte [tries], 0
.again: mov     ax, 4200h               ; back to where this block belongs
        mov     bx, [h_out]
        mov     dx, [outpos]
        mov     cx, [outpos+2]
        int     21h
        jc      .bad
        mov     cx, [outlen]
        jcxz    .done
        push    ds
        mov     ds, [outseg]
        xor     dx, dx
        mov     ah, 40h
        int     21h
        pop     ds
        jc      .bad
        cmp     ax, [outlen]
        jne     .bad
        mov     ah, 68h                 ; record the new length on disk
        int     21h
        jc      .bad
        mov     ax, [outlen]
        add     [outpos], ax
        adc     word [outpos+2], 0
        mov     word [outlen], 0
.done:  pop     es
        popa
        ret
.bad:   call    trouble
        jmp     .again


sig     db      'CARTTEST'
gslot   db      0
gpos    times 8 db 0
siglen  equ     $ - sig
slot    db      0
pos     times 8 db 0
wanted  dw      0
posbase dw      0
iobase  dw      0
refresh db      0
first   db      0
firstval db     0
firstport dw    0
mode    db      0
saved   db      0
h_in    dw      0
h_out   dw      0
inseg   dw      0
inparas dw      0
scriptparas dw  0
inptr   dw      0, 0
outseg  dw      0
outlen  dw      0
outpos  dw      0, 0
mark    dw      0
tries   db      0
f_in    db      'CART1.DAT', 0
f_out   db      'CART1.OUT', 0
m_hello db      'Cart test: GPIB card, serial ports, PC', 13, 10, '$'
m_nops2 db      'This needs an IBM PS/2 with Micro Channel.', 13, 10, '$'
m_nocard db     '*** No MC-GPIB card was found. The other tests can still run. ***', 13, 10, '$'
m_card  db      'MC-GPIB card found.', 13, 10, '$'
m_memory db     'Not enough free memory.', 13, 10, '$'
m_bad   db      'A test file is damaged.', 13, 10, '$'
m_go    db      'Unplug the cables of the vehicle testers and the phone line first.', 13, 10
        db      'Press any key to start, or Esc to cancel. Then leave the', 13, 10
        db      'keyboard alone until three high beeps.', 13, 10, '$'
m_saved db      '  saved', 13, 10, '$'
m_disk  db      'Diskette error. Press a key to try again.', 13, 10, '$'
m_done  db      13, 10, 'Finished. Take the diskette out.', 13, 10, '$'
imgend:
PARAS   equ     (imgend - start + 100h + 1024 + 32) / 16 + 1
        absolute $
        alignb  2
        resb    1024
stack_top:
