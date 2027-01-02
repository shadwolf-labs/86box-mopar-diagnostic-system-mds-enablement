; IATST11 - runs test scripts on an IBM PS/2 Image Adapter/A.
;
; Reads PART1.DAT, PART2.DAT ... and writes PART1.OUT, PART2.OUT ...  Each
; script is loaded completely before it runs, so the diskette is idle while
; the card is being tested.  Card memory is accessed as 16-bit words, as IBM's
; driver does; only the "byte" commands, which exist to compare the two,
; use single bytes.  No other files, disks or settings are changed.
; New in this version: commands 43 and 44.
;
; Build: nasm -f bin -o IATST16.COM iatst16.asm
        org     100h
        cpu     286
OUTSZ   equ     32768

start:  mov     sp, stack_top
        mov     bx, PARAS
        mov     ah, 4ah
        int     21h
        mov     dx, m_hello
        call    print
        call    find_card
        mov     dx, m_nocard
        jc      fatal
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
        call    progress                ; where did the last run get to?
        cmp     word [lastid], 0ffffh
        je      alldone.again
        mov     dx, m_go
        call    print
        mov     cx, 5                   ; a few seconds to press Esc
.wait:  push    cx
        mov     ax, 18
        call    ticks
        pop     cx
        mov     ah, 1
        int     16h
        jz      .none
        mov     ah, 0
        int     16h
        cmp     al, 27
        je      quit
.none:  loop    .wait
        call    create                  ; one file for each run

part:   call    load                    ; CF = no such part: finished
        jc      alldone
        mov     word [outlen], 0
        mov     word [misses], 0
        mov     byte [stopped], 0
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
        cmp     al, 44
        ja      damaged
        xor     ah, ah
        mov     bx, ax
        shl     bx, 1
        call    [table+bx]
        jmp     next
table:  dw      c_end, c_text, c_out, c_wait, c_waitctl, c_write, c_dump
        dw      c_rom, c_in, c_fill, c_delay, c_skip, c_pattern, c_paint
        dw      c_bwrite, c_bdump, c_romid, c_gate, c_program, c_reload, c_recover
        dw      c_romcheck, c_rle, c_video, c_timed
        dw      c_rombank, c_signature, c_frames
        dw      c_noise, c_ports, c_bios, c_line
        dw      c_save
        dw      c_rawread, c_rawwrite, c_memory, c_masks
        dw      c_watch, c_trace, c_guard, c_port, c_dac
        dw      c_speed, c_ask, c_size

endpart:
        mov     sp, [mark]
        call    flush
        mov     ax, 1500                ; short beep: a part is done
        mov     cx, 2
        call    tone
        inc     byte [f_in+4]
        jmp     part
alldone:
        mov     ah, 3eh
        mov     bx, [h_out]
        int     21h
        mov     word [lastid], 0ffffh
        call    savestep
.again: mov     dx, m_done
        call    print
.beeps: mov     cx, 3                   ; three high beeps, every ten seconds
.hi:    push    cx
        mov     ax, 2000
        mov     cx, 4
        call    tone
        mov     ax, 4
        call    ticks
        pop     cx
        loop    .hi
        mov     ax, 180
        call    ticks
        jmp     .beeps
finish: call    print
quit:   mov     ax, 4c00h
        int     21h
damaged:
        mov     dx, m_bad
fatal:  call    print
        mov     ax, 200
        mov     cx, 18
        call    tone
        mov     ax, 4c01h
        int     21h

c_end:  jmp     endpart

; 1: print text.  length byte, characters
c_text: call    getb
        mov     cl, al
        xor     ch, ch
        jcxz    .done
.next:  call    getb
        mov     dl, al
        mov     ah, 2
        push    cx
        int     21h
        pop     cx
        loop    .next
.done:  ret

; 2: write a card register.  offset byte, value word
c_out:  call    getb
        call    port
        call    getw
        out     dx, ax
        ret

; 3: wait until status bit 0 is set.  timeout in ticks -> 0, or 1 on timeout.
;    250 timeouts in a row end the part; the next part still runs.
c_wait: call    getb
        mov     cl, al
        xor     ch, ch
        mov     al, 08h
        call    port
        mov     bx, 0101h
        call    poll
        or      al, al
        jnz     .miss
        mov     word [misses], 0
        ret
.miss:  inc     word [misses]
        cmp     word [misses], 250
        jb      .ret
        jmp     endpart
.ret:   ret

; 4: wait until control bit 3 is clear.  timeout -> 0, or 1 on timeout
c_waitctl:
        call    getb
        mov     cl, al
        xor     ch, ch
        mov     al, 0ch
        call    port
        mov     bx, 0008h
poll:   push    es
        push    40h
        pop     es
        mov     si, [es:6ch]
.again: in      ax, dx
        and     al, bl
        cmp     al, bh
        je      .ok
        mov     ax, [es:6ch]
        sub     ax, si
        cmp     ax, cx
        jbe     .again
        mov     al, 1
        jmp     .out
.ok:    xor     al, al
.out:   pop     es
        jmp     putb

; 5: write card memory.  mode, page, offset, length (even), data
c_write:
        call    window
        shr     cx, 1
        jcxz    .done
.next:  call    getw
        stosw
        loop    .next
.done:  ret

; 6: copy card memory to the results.  mode, page, offset, length (even)
c_dump: call    window
.words: shr     cx, 1
.next:  mov     ax, [es:di]
        add     di, 2
        call    putw
        loop    .next
        ret

; 7: copy the lower half of the card's window (ROM).  as 6
c_rom:  call    window
        mov     ax, es
        sub     ax, 100h
        mov     es, ax
        jmp     c_dump.words

; 8: read a card register.  offset byte -> value word
c_in:   call    getb
        call    port
        in      ax, dx
        jmp     putw

; 9: fill card memory.  mode, page, offset, length (even), value byte
c_fill: call    window
        call    getb
        mov     ah, al
        shr     cx, 1
        rep     stosw
        ret

; 10: delay.  ticks byte
c_delay:
        call    getb
        xor     ah, ah
        jmp     ticks

; 11: skip part of the script unless PC memory at 70000h-70FFFh lies inside
;     the unused end of the script buffer.  length dword -> 1 if skipped
c_skip: call    getw
        mov     si, ax
        call    getw
        mov     di, ax
        mov     ax, [inseg]             ; first paragraph after the script
        add     ax, [scriptparas]
        cmp     ax, 7000h
        ja      .skip
        mov     ax, [inseg]
        add     ax, [inparas]
        cmp     ax, 7100h
        jb      .skip
        xor     al, al
        jmp     putb
.skip:  mov     al, 1
        call    putb
.more:  mov     ax, si
        or      ax, di
        jz      .done
        call    getb
        sub     si, 1
        sbb     di, 0
        jmp     .more
.done:  ret

; 12: remember a pattern of 768 bytes
c_pattern:
        mov     di, pattern
        mov     cx, 768
.next:  call    getb
        mov     [di], al
        inc     di
        loop    .next
        ret

; 13: write the pattern to card memory.  mode, page, offset, length (even)
c_paint:
        call    window
        mov     si, pattern
        shr     cx, 1
        rep     movsw
        ret

; 14: write card memory one byte at a time.  as 5
c_bwrite:
        call    window
.next:  call    getb
        stosb
        loop    .next
        ret

; 15: copy card memory to the results one byte at a time.  as 6
c_bdump:
        call    window
.next:  mov     al, [es:di]
        inc     di
        call    putb
        loop    .next
        ret

; 16: give six ROM bytes (100h-105h) to IBM's program the way its driver
;     does.  page word: where the program's data starts -> the six bytes
c_romid:
        xor     al, al
        call    port
        xor     ax, ax
        out     dx, ax
        mov     ax, [winseg]
        sub     ax, 100h
        mov     es, ax
        mov     si, 100h
        mov     di, romid
        mov     cx, 6
.read:  mov     al, [es:si]
        mov     [di], al
        inc     si
        inc     di
        call    putb
        loop    .read
        xor     al, al
        call    port
        mov     ax, 61h
        out     dx, ax
        mov     al, 06h
        call    port
        call    getw
        out     dx, ax
        mov     es, [winseg]
        mov     si, romid
        mov     di, 4
        mov     cx, 3
.write: lodsw
        xchg    al, ah
        stosw
        loop    .write
        ret

; 17: end the part here, and the run, if no wait has succeeded so far in it
;     since "misses" was last cleared.  Beeps twice if the card answered.
;     count byte: number of failed waits that means "no answer"
c_gate: call    getb
        xor     ah, ah
        cmp     [misses], ax
        jae     .silent
        mov     ax, 1000
        mov     cx, 3
        call    tone
        mov     ax, 2000
        mov     cx, 5
        jmp     tone
.silent:
        mov     byte [stopped], 1
        jmp     endpart

; 18: remember where a test program is in the script, without writing it.
;     as 5
c_program:
        mov     ax, [inptr]
        mov     [progptr], ax
        mov     ax, [inptr+2]
        mov     [progptr+2], ax
        call    getb
        call    getw
        call    getw
        call    getw
        mov     cx, ax
.next:  call    getb
        loop    .next
        ret

; 19: write the remembered program to the card
c_reload:
        push    word [inptr]
        push    word [inptr+2]
        mov     ax, [progptr]
        mov     [inptr], ax
        mov     ax, [progptr+2]
        mov     [inptr+2], ax
        call    c_write
        pop     word [inptr+2]
        pop     word [inptr]
        ret

; 20: if the last wait failed, halt and reset the processor, so that a hung
;     program cannot hold up the memory reads that follow
c_recover:
        cmp     word [misses], 0
        je      .ret
        mov     al, 0ch
        call    port
        mov     ax, 0ch
        out     dx, ax
        mov     al, 1eh
        call    port
        mov     ax, 1
        out     dx, ax
        xor     ax, ax
        call    ticks
        xor     ax, ax
        out     dx, ax
.ret:   ret

; 21: is the second half of the ROM in the upper half of the block?  The first
;     half calls routines there.  Count how many of them follow a "ret".
;     -> the count, 0-12
c_romcheck:
        mov     es, [winseg]
        mov     si, romcalls
        mov     cx, 12
        xor     bl, bl
.next:  lodsw
        mov     di, ax
        cmp     byte [es:di-1], 0c3h
        jne     .no
        inc     bl
.no:    loop    .next
        mov     al, bl
        push    bx
        call    putb
        pop     bx
        cmp     bl, 8
        jb      .ret
        cmp     byte [romok], 0
        jne     .ret
        mov     byte [romok], 1
        mov     dx, m_rom
        call    print
        mov     ax, 1000
        mov     cx, 2
        call    tone
        mov     ax, 1500
        mov     cx, 2
        call    tone
        mov     ax, 2000
        mov     cx, 5
        jmp     tone
.ret:   ret

; 22: copy card memory to the results as runs of equal words.  mode, page,
;     number of pages word, most runs word -> (value, length) words, then 0, 0
c_rle:  call    getb
        xor     ah, ah
        push    ax
        xor     al, al
        call    port
        pop     ax
        out     dx, ax
        call    getw
        mov     [rlepage], ax
        call    getw
        mov     [rleleft], ax
        call    getw
        mov     [rleruns], ax
        xor     cx, cx                  ; CX = length, BP = value of this run
        xor     bp, bp
.page:  mov     al, 06h
        call    port
        mov     ax, [rlepage]
        out     dx, ax
        mov     es, [winseg]
        xor     di, di
.word:  mov     ax, [es:di]
        cmp     ax, bp
        jne     .new
        cmp     cx, 0ffffh
        je      .new
        inc     cx
        jmp     .step
.new:   jcxz    .start
        push    ax
        mov     ax, bp
        call    putw
        mov     ax, cx
        call    putw
        pop     ax
        dec     word [rleruns]
        jz      .end
.start: mov     bp, ax
        mov     cx, 1
.step:  add     di, 2
        test    di, 0fffh
        jnz     .word
        inc     word [rlepage]
        dec     word [rleleft]
        jnz     .page
        jcxz    .end
        mov     ax, bp
        call    putw
        mov     ax, cx
        call    putw
.end:   xor     ax, ax
        call    putw
        xor     ax, ax
        jmp     putw

; 23: set a mode of the normal VGA and draw a test picture.  mode byte:
;     13h, 12h or 03h
c_video:
        call    getb
        push    ax
        xor     ah, ah
        int     10h
        pop     ax
        push    0a000h
        pop     es
        xor     di, di
        cld
        cmp     al, 13h
        je      .m13
        cmp     al, 12h
        je      .m12
        push    0b800h                  ; text: 16 rows of characters, all
        pop     es                      ; colors
        xor     bx, bx
.text:  mov     al, bl
        mov     ah, bl
        stosw
        inc     bx
        cmp     bx, 16*80
        jb      .text
        ret
.m13:   mov     bx, 200                 ; 40 bars of 8 pixels, colors 0-39,
.row:   mov     cx, 160                 ; lower half 16 more on each
.pix:   mov     ax, 160
        sub     ax, cx
        shr     ax, 2
        cmp     bx, 100
        ja      .top
        add     al, 100
.top:   mov     ah, al
        stosw
        loop    .pix
        dec     bx
        jnz     .row
        ret
.m12:   mov     bl, 1                   ; 40 bars of 16 pixels, colors 0-15
.plane: mov     dx, 3c4h
        mov     al, 2
        mov     ah, bl
        out     dx, ax
        xor     di, di
        mov     cx, 480*80
.byte:  mov     ax, di
        xor     dx, dx
        push    bx
        mov     bx, 80
        div     bx
        pop     bx
        shr     dx, 1
        test    dl, bl
        mov     al, 0
        jz      .put
        dec     al
.put:   stosb
        loop    .byte
        shl     bl, 1
        cmp     bl, 10h
        jne     .plane
        mov     dx, 3c4h
        mov     ax, 0f02h
        out     dx, ax
        ret

; 24: start the processor and time its answer in memory refresh intervals
;     (15.1 microseconds on every PS/2).  -> word, FFFFh after about 1 s
c_timed:
        cli
        mov     al, 0ch
        call    port
        mov     di, dx
        mov     al, 08h
        call    port
        in      al, 61h
        and     al, 10h
        mov     ah, al
.edge:  in      al, 61h                 ; start on an edge
        and     al, 10h
        cmp     al, ah
        je      .edge
        mov     bl, al
        push    dx
        mov     dx, di
        mov     ax, 8
        out     dx, ax
        pop     dx
        xor     cx, cx
.wait:  in      ax, dx
        test    al, 1
        jnz     .got
        in      al, 61h
        and     al, 10h
        cmp     al, bl
        je      .wait
        mov     bl, al
        inc     cx
        cmp     cx, 0ffffh
        jne     .wait
.got:   sti
        mov     ax, cx
        jmp     putw

; 25: copy the upper half of the block with a mode of 16 bits, and note whether
;     the bytes add up to 0.  mode word, bank byte (0 = only copy).  Beeps when
;     banks 1 and 2 have been read and add up to 0 together.
;     -> 4096 bytes, then 0 if all are the same, 1 if the sum is 0, else 2
c_rombank:
        call    getw
        push    ax
        xor     al, al
        call    port
        pop     ax
        out     dx, ax
        mov     es, [winseg]
        xor     di, di
        xor     bx, bx                  ; BL = sum, BH = bits that differ
        mov     cx, 4096
.next:  mov     al, [es:di]
        add     bl, al
        mov     ah, al
        xor     ah, [es:0]
        or      bh, ah
        inc     di
        call    putb
        loop    .next
        call    getb                    ; bank number
        mov     cl, al
        xor     al, al
        or      bh, bh                  ; all the same: nothing there
        jz      .put
        or      bl, bl
        mov     al, 1
        jz      .put
        inc     al
.put:   call    putb
        cmp     cl, 1
        jb      .ret
        cmp     cl, 2
        ja      .ret
        or      bh, bh
        jz      .ret
        add     [banksum], bl           ; the two together have to add up
        or      [banks], cl
        cmp     byte [banks], 3
        jne     .ret
        cmp     byte [banksum], 0
        jne     .ret
        cmp     byte [romok], 0
        jne     .ret
        mov     byte [romok], 1
        mov     dx, m_rom
        call    print
        mov     ax, 1000
        mov     cx, 2
        call    tone
        mov     ax, 1500
        mov     cx, 2
        call    tone
        mov     ax, 2000
        mov     cx, 5
        jmp     tone
.ret:   ret

; 26: the palette chip's checksum of one displayed frame, taken the way the
;     card's ROM does.  start address, high and low word -> red, green, blue, 1 if timed out
c_signature:
        mov     al, 28h
        call    port
        mov     ax, 18h
        out     dx, ax
        call    getw
        add     dx, 2
        out     dx, ax
        call    getw
        out     dx, ax
        mov     byte [late], 0
        call    blanking
        mov     ax, 1
        call    .switch
        call    blanking
        xor     ax, ax
        call    .switch
        mov     al, 20h
        call    port
        mov     cx, 3
.read:  in      ax, dx
        call    putb
        loop    .read
        mov     al, [late]
        jmp     putb
.switch:                                ; palette chip register 5 = AX
        push    ax
        mov     al, 22h
        call    port
        mov     ax, 5
        out     dx, ax
        pop     ax
        sub     dx, 2
        out     dx, ax
        ret

; wait for the next start of vertical blanking.  At most 4 timer ticks each
blanking:
        push    es
        push    40h
        pop     es
        mov     al, 28h
        call    port
        mov     bx, 2000h               ; first wait until it is over
.phase: mov     si, [es:6ch]
.again: in      ax, dx
        and     ax, 2000h
        cmp     ax, bx
        jne     .ok
        mov     ax, [es:6ch]
        sub     ax, si
        cmp     ax, 4
        jb      .again
        mov     byte [late], 1
.ok:    xor     bx, 2000h
        jz      .phase
        pop     es
        ret

; 27: time 16 frames of the card's display in memory refresh intervals.
;     -> word, FFFFh if there is no blanking
c_frames:
        mov     byte [late], 0
        call    blanking
        cmp     byte [late], 0
        mov     ax, 0ffffh
        jne     .out
        cli
        xor     cx, cx                  ; CX = intervals, SI = frames left
        mov     si, 16
        mov     bx, 2000h               ; BX = state waited out, DI = refresh
        in      al, 61h
        and     ax, 10h
        mov     di, ax
.loop:  in      al, 61h
        and     ax, 10h
        cmp     ax, di
        je      .same
        mov     di, ax
        inc     cx
        jz      .none
.same:  in      ax, dx
        and     ax, 2000h
        cmp     ax, bx
        je      .loop
        xor     bx, 2000h
        jz      .loop                   ; blanking is over: wait for the next
        dec     si
        jnz     .loop
        jmp     .done
.none:  mov     cx, 0ffffh
.done:  sti
        mov     ax, cx
.out:   jmp     putw

; 28: fill whole pages of card memory with noise that a script can repeat:
;     each word is the last one * 25173 + 13849, and the page number is added
;     at the start of every page.  mode byte, first page word,
;     number of pages word, first value word
c_noise:
        call    getb
        xor     ah, ah
        push    ax
        xor     al, al
        call    port
        pop     ax
        out     dx, ax
        call    getw
        mov     [rlepage], ax
        call    getw
        mov     [rleleft], ax
        call    getw
        mov     bx, ax                  ; BX = value
.page:  mov     al, 06h
        call    port
        mov     ax, [rlepage]
        out     dx, ax
        mov     es, [winseg]
        xor     di, di
        mov     cx, 800h
        mov     si, 25173
        add     bx, [rlepage]           ; or it would repeat every 128 KB
        cld
.word:  mov     ax, bx
        stosw
        mul     si
        add     ax, 13849
        mov     bx, ax
        loop    .word
        inc     word [rlepage]
        dec     word [rleleft]
        jnz     .page
        ret

; 29: accesses to the ports of the normal VGA, 3C0h-3DFh.  count byte, then for
;     each: 0 = write or 1 = read, low byte of the port, value.
;     A read -> its byte
c_ports:
        call    getb
        mov     cl, al
        xor     ch, ch
.next:  push    cx
        call    getb
        mov     bl, al
        call    getb
        cmp     al, 0c0h                ; nothing else is ever touched
        jb      damaged
        cmp     al, 0dfh
        ja      damaged
        mov     dl, al
        mov     dh, 3
        call    getb
        or      bl, bl
        jnz     .read
        out     dx, al
        jmp     .step
.read:  in      al, dx
        call    putb
.step:  pop     cx
        loop    .next
        ret

; 30: call the video BIOS.  AX, BX, CX, DX
c_bios: call    getw
        push    ax
        call    getw
        push    ax
        call    getw
        push    ax
        call    getw
        mov     dx, ax
        pop     cx
        pop     bx
        pop     ax
        pusha
        int     10h
        popa
        ret

; 31: read a card register 16 times while the picture is being displayed.
;     Waits for blanking to begin and end first.  offset byte -> 16 bytes, then
;     1 if there was no blanking
c_line: call    getb
        push    ax
        mov     byte [late], 0
        call    blanking
        mov     al, 28h
        call    port
        xor     cx, cx
.shown: in      ax, dx
        test    ax, 2000h
        loopnz  .shown
        pop     ax
        call    port
        mov     cx, 16
.next:  in      ax, dx
        call    putb
        loop    .next
        mov     al, [late]
        jmp     putb

; 32: write the results so far to the diskette, with a short click, so that they
;     survive if the next step hangs the PC
c_save: call    flush
        mov     ax, 700
        mov     cx, 0
        jmp     tone

; 33: read the card's 8 KB block with any setting of the window registers.
;     mode, first, last, page, offset (0-1FFFh), length (even).
;     first and last: 0 = lower half, 1 = upper half, 0FFh = register is 0
; 34: write it.  the same, then the data.
;     The lower half is normally the card's BIOS ROM, so nothing else may run
;     in between: interrupts are off, and the usual setting comes back.
c_rawread:
        call    rawwindow
        shr     cx, 1
.next:  mov     ax, [es:di]
        push    ax
        add     di, 2
        loop    .next
        call    usual
        mov     cx, [rawlen]            ; the words are on the stack, last on top
        mov     bp, sp
        add     bp, cx
        shr     cx, 1
.put:   sub     bp, 2
        mov     ax, [bp]
        call    putw
        loop    .put
        add     sp, [rawlen]
        ret
c_rawwrite:
        call    rawwindow
        shr     cx, 1
.next:  call    getw
        stosw
        loop    .next
usual:  push    dx                      ; the usual window again
        mov     ax, [winseg]
        mov     al, ah
        xor     ah, ah
        mov     dx, [iobase]
        add     dx, 2
        out     dx, ax
        add     dx, 2
        out     dx, ax
        sti
        pop     dx
        ret
rawwindow:
        call    getb
        mov     [rawmode], al
        call    getb
        call    .half
        mov     [rawfirst], ax
        call    getb
        call    .half
        mov     [rawlast], ax
        call    getw
        mov     [rawpage], ax
        call    getw
        mov     di, ax
        call    getw
        mov     cx, ax
        mov     [rawlen], ax
        mov     ax, [winseg]
        sub     ax, 100h
        mov     es, ax
        cld
        cli
        mov     dx, [iobase]
        mov     al, [rawmode]
        xor     ah, ah
        out     dx, ax
        add     dx, 2
        mov     ax, [rawfirst]
        out     dx, ax
        add     dx, 2
        mov     ax, [rawlast]
        out     dx, ax
        add     dx, 2
        mov     ax, [rawpage]
        out     dx, ax
        ret
.half:  xor     ah, ah
        cmp     al, 0ffh
        jne     .set
        xor     al, al
        ret
.set:   add     al, byte [winseg+1]
        dec     al
        ret

; 36: 1 = keep the PC from being interrupted by anything but the timer, the
;     keyboard and the diskette, so that the card may ask for interrupts.
;     0 = back to normal.
c_masks:
        call    getb
        cli
        or      al, al
        jz      .back
        in      al, 21h
        mov     [mask1], al
        or      al, 10111000b           ; not timer, keyboard, IRQ 2, diskette
        out     21h, al
        jmp     $+2
        in      al, 0a1h
        mov     [mask2], al
        mov     al, 0ffh
        out     0a1h, al
        sti
        ret
.back:  mov     al, [mask2]
        out     0a1h, al
        jmp     $+2
        mov     al, [mask1]
        out     21h, al
        sti
        ret

; one look at the card: status -> BX, register 0Eh -> CX, what the interrupt
; controllers have been asked for -> SI (low byte: IRQ 0-7, high byte: 8-15)
look:   push    ax
        push    dx
        mov     al, 08h
        call    port
        in      ax, dx
        mov     bx, ax
        add     dx, 6
        in      ax, dx
        mov     cx, ax
        mov     al, 0ah                 ; read the request registers
        out     20h, al
        jmp     $+2
        out     0a0h, al
        jmp     $+2
        in      al, 0a0h
        mov     ah, al
        jmp     $+2
        in      al, 20h
        and     al, 11111000b           ; not timer, keyboard, IRQ 2
        mov     si, ax
        pop     dx
        pop     ax
        ret

; 37: watch the card's status and the interrupt requests for a while.
;     ticks byte -> words: all status bits seen, status bits seen always, all
;     requests seen, how often bit 2 or 3 of the status was seen, the last 0Eh
c_watch:
        call    getb
        xor     ah, ah
        inc     ax
        mov     [w_left], ax
        xor     ax, ax
        mov     [w_or], ax
        mov     [w_irq], ax
        mov     [w_count], ax
        dec     ax
        mov     [w_and], ax
.next:  call    look
        or      [w_or], bx
        and     [w_and], bx
        or      [w_irq], si
        mov     [w_0e], cx
        test    bl, 00001100b
        jz      .time
        inc     word [w_count]
.time:  call    tickover
        jnz     .next
        mov     ax, [w_or]
        call    putw
        mov     ax, [w_and]
        call    putw
        mov     ax, [w_irq]
        call    putw
        mov     ax, [w_count]
        call    putw
        mov     ax, [w_0e]
        jmp     putw

; count down w_left when the timer tick changes; ZF = time is up
tickover:
        push    es
        push    40h
        pop     es
        mov     ax, [es:6ch]
        pop     es
        cmp     ax, [w_tick]
        mov     [w_tick], ax
        je      .same
        dec     word [w_left]
        ret
.same:  or      ax, 1
        ret

; 38: note every change of the same things.  records byte, ticks byte -> for
;     each change: looks since the one before, status, 0Eh, 10h, requests.  The
;     last record says how it ended; the rest is 0.
c_trace:
        call    getb
        xor     ah, ah
        mov     di, ax
        call    getb
        xor     ah, ah
        inc     ax
        mov     [w_left], ax
        xor     bp, bp                  ; looks
        call    look
        jmp     .note
.next:  call    look
        inc     bp
        cmp     bx, [w_or]
        jne     .note
        cmp     cx, [w_0e]
        jne     .note
        cmp     si, [w_irq]
        jne     .note
.time:  call    tickover
        jnz     .next
        call    .put
        jmp     .pad
.note:  call    .put
        mov     [w_or], bx
        mov     [w_0e], cx
        mov     [w_irq], si
        or      di, di
        jnz     .time
        ret
.pad:   or      di, di
        jz      .done
        mov     cx, 5
.zero:  xor     ax, ax
        call    putw
        loop    .zero
        dec     di
        jmp     .pad
.done:  ret
.put:   mov     ax, bp
        call    putw
        mov     ax, bx
        call    putw
        mov     ax, cx
        call    putw
        mov     al, 10h
        call    port
        in      ax, dx
        call    putw
        mov     ax, si
        call    putw
        xor     bp, bp
        dec     di
        ret

; 35: touch the PC's memory.  0 = write or 1 = read, segment, offset, value.
;     A read -> its byte
c_memory:
        call    getb
        mov     bl, al
        call    getw
        push    ax
        call    getw
        mov     di, ax
        call    getb
        pop     es
        or      bl, bl
        jnz     .read
        mov     [es:di], al
        ret
.read:  mov     al, [es:di]
        jmp     putb

; set up the memory window; ES:DI = address, CX = length
window: call    getb
        xor     ah, ah
        push    ax
        mov     al, 00h
        call    port
        pop     ax
        out     dx, ax
        mov     al, 02h
        call    port
        mov     ax, [winseg]
        mov     al, ah
        xor     ah, ah
        out     dx, ax
        add     dx, 2
        out     dx, ax
        mov     al, 06h
        call    port
        call    getw
        out     dx, ax
        call    getw
        mov     di, ax
        call    getw
        mov     cx, ax
        mov     es, [winseg]
        cld
        ret

port:   xor     ah, ah                  ; AL = register -> DX = port
        add     ax, [iobase]
        mov     dx, ax
        ret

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
; STEP.DAT: the number of the step that was begun last, and of runs so far.  If
; the PC froze, the next run leaves out everything up to that step.
progress:
        mov     ax, 3d00h
        mov     dx, f_step
        int     21h
        jc      .first
        mov     bx, ax
        mov     ah, 3fh
        mov     cx, 4
        mov     dx, lastid
        int     21h
        mov     ah, 3eh
        int     21h
.first: inc     word [runs]
        mov     al, [runs]
        cmp     al, 26
        jbe     .name
        mov     al, 26
.name:  add     al, 'A'-1
        mov     [f_out+4], al
        cmp     word [lastid], 0ffffh
        jne     savestep
        ret
savestep:
        pusha
        mov     byte [tries], 0
.again: mov     ah, 3ch
        xor     cx, cx
        mov     dx, f_step
        int     21h
        jc      .bad
        mov     bx, ax
        mov     ah, 40h
        mov     cx, 4
        mov     dx, lastid
        int     21h
        pushf
        mov     ah, 3eh
        int     21h
        popf
        jc      .bad
        popa
        ret
.bad:   call    trouble
        jmp     .again

; 39: a step that might freeze the PC.  number word, length of its script word.
;     Left out if it was begun in an earlier run.  Otherwise everything so far is
;     written to the diskette first, with the number.  -> 4747h, number
c_guard:
        call    getw
        mov     dx, ax
        call    getw
        cmp     dx, [lastid]
        ja      .run
        add     ax, [inptr]             ; skip it
        mov     bx, ax
        shr     ax, 4
        add     [inptr+2], ax
        and     bx, 15
        mov     [inptr], bx
        ret
.run:   mov     [lastid], dx
        mov     ax, 4747h
        call    putw
        mov     ax, dx
        call    putw
        call    flush
        call    savestep
        mov     ax, 700                 ; low click
        mov     cx, 0
        jmp     tone

; 40: a port of one of the other cards.  0 = write or 1 = read, + 2 for 16 bits,
;     port word, value word.  A read -> word
c_port: call    getb
        mov     bl, al
        call    getw
        mov     dx, ax
        call    getw
        cmp     dh, 0eh                 ; only 0E00h-0EFFh, the GPIB card
        jne     damaged
        test    bl, 1
        jnz     .in
        test    bl, 2
        jnz     .outw
        out     dx, al
        ret
.outw:  out     dx, ax
        ret
.in:    xor     ax, ax
        test    bl, 2
        jnz     .inw
        in      al, dx
        jmp     putw
.inw:   in      ax, dx
        jmp     putw

; 41: read the colors of the normal VGA.  read index, write index (0FFFFh: leave
;     it), words; then how many bytes to read, word -> the bytes
c_dac:  call    getw
        mov     dx, 3c7h
        out     dx, al
        jmp     $+2
        call    getw
        cmp     ax, 0ffffh
        je      .read
        mov     dx, 3c8h
        out     dx, al
        jmp     $+2
.read:  call    getw
        mov     cx, ax
        mov     dx, 3c9h
.next:  in      al, dx
        call    putb
        loop    .next
        ret

; 42: how often can the PC do something in 18 timer ticks (989 ms)?
;     kind byte -> count dword (0FFFFFFFFh: not possible).  Interrupts stay on.
;     0 nothing, 1 read the status register, 2 and 3 read the card's ROM by bytes
;     and words, 4 read normal memory by words, 5 call a single "return"
;     instruction that is somewhere in the card's ROM
c_speed:
        call    getb
        xor     bx, bx
        mov     bl, al
        shl     bx, 1
        mov     ax, [s_kinds+bx]
        mov     [s_what], ax
        xor     al, al                  ; ROM on, card memory off
        call    port
        xor     ax, ax
        out     dx, ax
        mov     ax, [winseg]
        sub     ax, 100h
        mov     [s_rom+2], ax
        mov     es, ax
        xor     di, di
        mov     cx, 1000h
        mov     al, 0cbh
        cld
        repne   scasb
        jne     .none
        dec     di
        mov     [s_rom], di
        jmp     .go
.none:  cmp     word [s_what], s_call
        jne     .go
        mov     ax, 0ffffh
        call    putw
        mov     ax, 0ffffh
        call    putw
        mov     ax, 0ffffh
        jmp     putw
.go:    push    bp
    mov     al, 08h
        call    port
        mov     [s_port], dx
        mov     word [s_count], 0
        mov     word [s_count+2], 0
        push    40h
        pop     es
        mov     ax, [es:6ch]
.edge:  cmp     ax, [es:6ch]
        je      .edge
        mov     bp, [es:6ch]
.again: call    [s_what]
        add     word [s_count], 1
        adc     word [s_count+2], 0
        push    40h
        pop     es
        mov     ax, [es:6ch]
        sub     ax, bp
        cmp     ax, 18
        jb      .again
        mov     ax, [s_count]
        call    putw
        mov     ax, [s_count+2]
        call    putw
        mov     ax, [s_rom]
        pop     bp
        jmp     putw
s_none: ret
s_stat: mov     dx, [s_port]
        mov     cx, 64
.next:  in      ax, dx
        loop    .next
        ret
s_romb: push    ds
        mov     ds, [s_rom+2]
        xor     si, si
        mov     cx, 64
        rep     lodsb
        pop     ds
        ret
s_romw: push    ds
        mov     ds, [s_rom+2]
        xor     si, si
        mov     cx, 64
        rep     lodsw
        pop     ds
        ret
s_ram:  xor     si, si
        mov     cx, 64
        rep     lodsw
        ret
s_call: mov     cx, 16
.next:  call    far [s_rom]
        loop    .next
        ret
s_kinds dw      s_none, s_stat, s_romb, s_romw, s_ram, s_call
s_what  dw      0
s_port  dw      0
s_rom   dw      0, 0
s_count dw      0, 0

; 43: ask whether a picture can be seen. count byte: so many beeps first;
;     seconds byte: how long to wait -> the key, or 0 if none was pressed
c_ask:  call    getb
        mov     cl, al
        xor     ch, ch
.beep:  push    cx
        mov     ax, 1000
        mov     cx, 3
        call    tone
        mov     ax, 4
        call    ticks
        pop     cx
        loop    .beep
.flush: mov     ah, 1
        int     16h
        jz      .empty
        mov     ah, 0
        int     16h
        jmp     .flush
.empty: call    getb
        mov     cl, al
        xor     ch, ch
.wait:  push    cx
        mov     ax, 9
        call    ticks
        mov     ah, 1
        int     16h
        jnz     .key
        mov     ax, 9
        call    ticks
        mov     ah, 1
        int     16h
        jnz     .key
        pop     cx
        loop    .wait
        xor     al, al
        jmp     putb
.key:   pop     cx
        mov     ah, 0
        int     16h
        call    putb
        mov     ax, 2400                ; heard you
        mov     cx, 1
        jmp     tone

; 44: how much memory the PC has: INT 12h, INT 15h AH=88h -> two words of KB
c_size: int     12h
        call    putw
        mov     ah, 88h
        int     15h
        jmp     putw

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

; look for POS ID 8DF0h-8DFFh in slots 1-8, the way IBM's driver does
find_card:
        mov     ax, 0c400h
        int     15h
        jc      .none
        mov     [posbase], dx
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
        and     ax, 0fff0h
        cmp     ax, 8df0h
        je      .hit
        inc     bl
        cmp     bl, 8
        jbe     .slot
        call    .leave
.none:  stc
        ret
.hit:   mov     [slot], bl
        call    .leave
        mov     al, [pos+3]
        and     ax, 3
        inc     ax
        shl     ax, 12
        add     ax, 0d00h
        mov     [iobase], ax
        mov     al, [pos+3]
        and     ax, 78h
        shr     ax, 2
        add     al, 0c1h
        mov     ah, al
        xor     al, al
        mov     [winseg], ax
        clc
        ret
.leave: mov     ax, 0c402h
        mov     bl, 1
        int     15h
        ret

sig     db      'IATST11', 0
slot    db      0
pos     times 8 db 0
siglen  equ     $ - sig
posbase dw      0
iobase  dw      0
winseg  dw      0
h_in    dw      0
h_out   dw      0
inseg   dw      0
inparas dw      0
scriptparas dw  0
inptr   dw      0, 0
progptr dw      0, 0
outseg  dw      0
outlen  dw      0
outpos  dw      0, 0
misses  dw      0
mark    dw      0
tries   db      0
stopped db      0
romok   db      0
banks   db      0
banksum db      0
late    db      0
rlepage dw      0
rawmode db      0
rawfirst dw     0
rawlast dw      0
rawpage dw      0
rawlen  dw      0
w_or  dw 0
w_and  dw 0
w_irq  dw 0
w_count  dw 0
w_0e  dw 0
w_left  dw 0
w_tick  dw 0
mask1:  db 0
mask2:  db 0
rleleft dw      0
rleruns dw      0
; offsets into the second half of the ROM
romcalls dw     0131h, 0466h, 0576h, 061fh, 075bh, 081ah
        dw      08c0h, 08f4h, 09d5h, 09ffh, 0a32h, 0a54h
m_rom   db      13, 10, '*** The rest of the ROM was read. ***', 13, 10, '$'
romid   times 6 db 0
f_in    db      'PART1.DAT', 0
f_out   db      'RUN_A.OUT', 0
f_step  db      'STEP.DAT', 0
lastid  dw      0
runs    dw      0
m_hello db      'IBM Image Adapter/A - CARD TEST 10', 13, 10, '$'
m_nocard db     'No Image Adapter/A was found.', 13, 10, '$'
m_memory db     'Not enough free memory.', 13, 10, '$'
m_bad   db      'A test file is damaged.', 13, 10, '$'
m_go    db      'Card found. The test starts by itself in 5 seconds.', 13, 10
        db      'The picture will freeze and go black. That is normal. Listen instead:', 13, 10
        db      '  low clicks .............. it is working', 13, 10
        db      '  short beep .............. a part is done', 13, 10
        db      '  three high beeps, again and again ..... FINISHED', 13, 10
        db      '  SILENCE FOR 2 MINUTES ... turn the computer off and on again,', 13, 10
        db      '                            with this diskette in. It goes on by itself.', 13, 10, '$'
m_disk  db      'Diskette error. Press a key to try again.', 13, 10, '$'
m_done  db      13, 10, 'Finished.', 13, 10, '$'
m_silent db     13, 10, 'Finished early: the card did not answer.', 13, 10, '$'
imgend:
PARAS   equ     (imgend - start + 100h + 768 + 1024 + 32) / 16 + 1
        absolute $
        alignb  2
pattern resb    768
        resb    1024
stack_top:
