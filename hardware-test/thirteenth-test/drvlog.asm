; DRVLOG - loads a DOS device driver the way DOS does and writes down every access
; it makes to the ports of an IBM PS/2 Image Adapter/A while it starts, with the
; answers of the card.
;
; The driver runs one instruction at a time.  This program only looks whether the
; next instruction is an IN or OUT for one of the card's ports; it does not keep
; or show anything else of the driver.  At the end it saves the text that DOS has
; on the screen, and what can be seen of the card.
;
; Writes DRV.OUT: records of 6 bytes (tag, 0, times, value), a record of 0FFh, then
; fixed blocks; see "save".  Files that the driver opens on C: are taken from A:.  Tag: port - 1D00h, + 80h for OUT.
; Build: nasm -f bin -o DRVLOG.COM drvlog.asm
        org     100h
        cpu     386
IOBASE  equ     1d00h
LIMIT   equ     18*60*4                 ; give up after 4 minutes, in ticks

start:  mov     sp, stack_top
        mov     bx, (stack_top-$$+100h+15)/16
        mov     ah, 4ah
        int     21h
        mov     dx, m_hello
        call    print
        mov     ah, 3ch                 ; the results; if this hangs, the next start
        xor     cx, cx                  ; finds the file and does not try again
        mov     dx, f_out
        int     21h
        jc      fail
        mov     [h_out], ax
        mov     bx, ax
        mov     ah, 68h
        int     21h
        mov     bx, 4800h               ; 288 KB for the records
        mov     ah, 48h
        int     21h
        jc      fail
        mov     [logseg], ax
        mov     [firstseg], ax
        mov     bx, 2800h               ; 160 KB for the driver
        mov     ah, 48h
        int     21h
        jc      fail
        mov     [drvseg], ax
        mov     [loadat], ax            ; DOS loads it, as it does with DEVICE=
        mov     [loadat+2], ax
        mov     ax, 4b03h
        mov     dx, f_drv
        push    ds
        pop     es
        mov     bx, loadat
        int     21h
        jc      fail
        mov     sp, stack_top
        cld
        push    ds                      ; keep the interrupt vectors
        pop     es
        push    ds
        xor     ax, ax
        mov     ds, ax
        xor     si, si
        mov     di, vectors
        mov     cx, 512
        cld
        cli
        rep     movsw
        mov     word [1*4], step
        mov     [1*4+2], cs
        pop     ds
        sti
        in      al, 21h
        mov     [mask1], al
        in      al, 0a1h
        mov     [mask2], al
        mov     ax, [drvseg]            ; the request DOS makes of a new driver
        mov     [r_break+2], ax
        mov     word [r_break], 0
        add     word [r_break+2], 2800h
        mov     word [r_line], f_drv
        mov     [r_line+2], ds
        mov     es, ax
        mov     ax, [es:6]
        mov     [entry1], ax
        mov     ax, [es:8]
        mov     [entry2], ax
        mov     ax, es
        mov     [entry1+2], ax
        mov     [entry2+2], ax
        push    40h
        pop     es
        mov     ax, [es:6ch]
        mov     [begun], ax
        push    ds
        pop     es
        mov     bx, request
        call    far [entry1]
        mov     [spsave], sp
        pushf
        pop     ax
        or      ax, 100h
        push    ax
        popf                            ; from here on one at a time
        call    far [cs:entry2]
        jmp     short back
        nop
back:   mov     byte [cs:over], 1       ; "step" switches itself off now
        nop
        nop
        cld
        mov     ax, cs
        mov     ds, ax
        jmp     save

; after every instruction
step:   push    bp
        mov     bp, sp
        push    ax
        push    bx
        push    cx
        push    dx
        push    si
        push    ds
        push    es
        push    cs
        pop     ds
        inc     dword [r_steps]
        cmp     byte [over], 0
        jne     .off
        cmp     byte [pending], 0       ; the one before was an IN: AX is its answer
        je      .look
        mov     cl, [pending]
        mov     byte [pending], 0
        dec     cl
        mov     ax, [bp-2]
        cmp     byte [narrow], 0
        je      .wide
        xor     ah, ah
.wide:  call    record
.look:  les     bx, [bp+2]
        mov     cx, 3
.byte:  mov     al, [es:bx]
        inc     bx
        cmp     al, 66h
        je      .more
        cmp     al, 0f3h
        je      .more
        cmp     al, 2eh
        je      .more
        cmp     al, 26h
        jne     .op
.more:  loop    .byte
.op:    mov     ah, al
        and     ah, 0fch
        cmp     ah, 0ech                ; EC-EF: IN and OUT with the port in DX
        je      .port
        cmp     ah, 6ch                 ; 6C-6F: the same for strings
        je      .string
        cmp     al, 0cdh                ; INT?
        jne     .time
        mov     al, [es:bx]
        cmp     al, 21h                 ; it opens its files on C:, but this diskette
        jne     .notc                   ; has them: give DOS the name with A:
        cmp     byte [bp-1], 3dh
        jne     .notc
        push    ds
        mov     ds, [bp-12]
        mov     si, [bp-8]
        cmp     byte [si+1], ':'
        jne     .same
        mov     byte [si], 'A'
.same:  pop     ds
.notc:  xor     ah, ah
        shl     ax, 2
        mov     si, ax
        xor     ax, ax
        mov     es, ax
        mov     ax, [es:si]
        mov     [target], ax
        mov     ax, [es:si+2]
        mov     [target+2], ax
        add     word [bp+2], 2          ; where it returns to
        mov     dl, 0                   ; is it one that the driver itself answers?
        sub     ax, [drvseg]
        jb      .other
        cmp     ax, 2800h
        jae     .other
        mov     dl, 1
.other: mov     [own], dl
        pop     es
        pop     ds
        pop     si
        pop     dx
        pop     cx
        pop     bx
        pop     ax
        pop     bp
        cmp     byte [cs:own], 0
        je      .full
        push    word 0102h              ; flags: go on one instruction at a time
        push    word [cs:target+2]
        push    word [cs:target]
        iret
.full:  push    word 0202h              ; at full speed.  Some interrupts return with
        push    cs                      ; flags of their own, so they return to here
        push    word .returned
        push    word 0002h
        push    word [cs:target+2]
        push    word [cs:target]
        iret
.returned:
        pushf
        push    bp
        mov     bp, sp
        push    ax
        mov     ax, [bp+2]
        or      ax, 100h
        mov     [bp+8], ax
        pop     ax
        pop     bp
        lea     sp, [esp+2]
        iret
.time:  dec     word [ticker]
        jnz     .done
        push    40h
        pop     es
        mov     ax, [es:6ch]
        sub     ax, [begun]
        cmp     ax, LIMIT
        jb      .done
        mov     byte [over], 2          ; too long: leave the driver where it is
        jmp     abandon
.done:  pop     es
        pop     ds
        pop     si
        pop     dx
        pop     cx
        pop     bx
        pop     ax
        pop     bp
        iret
.off:   and     word [bp+6], 0feffh
        jmp     .done
.port:  mov     dx, [bp-8]
        sub     dx, IOBASE
        cmp     dx, 80h
        jae     .time
        mov     cl, dl
        test    al, 2
        jnz     .out
        and     al, 1
        xor     al, 1
        mov     [narrow], al
        inc     cl
        mov     [pending], cl
        jmp     .done
.out:   or      cl, 80h
        test    al, 1
        mov     ax, [bp-2]
        jnz     .word
        xor     ah, ah
.word:  call    record
        jmp     .done
.string:
        mov     dx, [bp-8]
        sub     dx, IOBASE
        cmp     dx, 80h
        jae     .time
        mov     cl, dl
        or      cl, 80h
        mov     ax, 0eeeeh
        call    record
        jmp     .done

; CL = tag, AX = value
record: push    es
        mov     es, [logseg]
        mov     bx, [logpos]
        cmp     word [used], 0
        je      .new
        cmp     cl, [es:bx-6]
        jne     .new
        cmp     ax, [es:bx-2]
        jne     .new
        cmp     word [es:bx-4], 0ffffh
        je      .new
        inc     word [es:bx-4]
        pop     es
        ret
.new:   cmp     word [used], 47e0h      ; nearly full
        jae     .full
        mov     [es:bx], cl
        mov     byte [es:bx+1], 0
        mov     word [es:bx+2], 1
        mov     [es:bx+4], ax
        add     bx, 6
        cmp     bx, 6*16                ; whole paragraphs, so that BX stays small
        jb      .keep
        ; keep the last record in reach
        sub     bx, 5*16
        add     word [logseg], 5*16/16
        add     word [used], 5
.keep:  mov     [logpos], bx
        cmp     word [used], 0
        jne     .full
        mov     word [used], 1
.full:  pop     es
        ret

abandon:
        mov     ax, cs
        mov     ds, ax
        mov     ss, ax
        mov     sp, [spsave]
        cld
        sti

; the driver is done
save:   cli
        ; the card's registers, 16 times
        mov     di, regs
        push    ds
        pop     es
        mov     cx, 16
.again: push    cx
        mov     dx, IOBASE
        mov     cx, 20
.reg:   in      ax, dx
        stosw
        add     dx, 2
        loop    .reg
        pop     cx
        loop    .again
        mov     dx, IOBASE+0ah          ; the driver no longer answers interrupts
        xor     ax, ax
        out     dx, ax
        ; the vectors as they were
        xor     ax, ax
        mov     es, ax
        mov     si, vectors
        xor     di, di
        mov     cx, 512
        rep     movsw
        mov     al, [mask2]
        out     0a1h, al
        mov     al, [mask1]
        out     21h, al
        mov     al, 20h                 ; in case the time was up in an interrupt
        out     0a0h, al
        out     20h, al
        sti
        mov     es, [logseg]            ; the end of the records
        mov     bx, [logpos]
        mov     word [es:bx], 0ffh
        mov     word [es:bx+2], 0
        mov     word [es:bx+4], 0
        add     bx, 6
        ; write the records
        mov     ax, [logseg]
        mov     cx, bx
        mov     bx, ax
        sub     bx, [firstseg]
        ; BX paragraphs + CX bytes from the first segment
        mov     dx, [firstseg]
.part:  cmp     bx, 800h
        jb      .last
        push    bx
        push    cx
        mov     cx, 8000h
        call    write
        pop     cx
        pop     bx
        add     dx, 800h
        sub     bx, 800h
        jmp     .part
.last:  shl     bx, 4
        add     cx, bx
        call    write
        ; the request, how it ended, the ticks it took
        push    40h
        pop     es
        mov     ax, [es:6ch]
        sub     ax, [begun]
        mov     [r_ticks], ax
        mov     al, [over]
        mov     [r_over], al
        mov     dx, ds
        push    ds
        push    cs
        pop     ds
        mov     cx, blockend-block
        mov     si, block
        mov     ah, 40h
        mov     bx, [h_out]
        mov     dx, block
        int     21h
        pop     ds
        mov     dx, 0b800h              ; the text on the screen
        mov     cx, 4000
        call    write
        mov     dx, IOBASE              ; card memory 700000h and 7FF000h, 4 KB each
        mov     ax, 61h
        out     dx, ax
        add     dx, 2
        mov     ax, 0d7h
        out     dx, ax
        add     dx, 2
        out     dx, ax
        add     dx, 2
        mov     ax, 700h
        out     dx, ax
        mov     dx, 0d700h
        mov     cx, 1000h
        call    write
        mov     dx, IOBASE+6
        mov     ax, 7ffh
        out     dx, ax
        mov     dx, 0d700h
        mov     cx, 1000h
        call    write
        mov     dx, IOBASE+0ah          ; no more interrupts, and halt
        xor     ax, ax
        out     dx, ax
        add     dx, 2
        mov     ax, 0ch
        out     dx, ax
        mov     ah, 3eh
        mov     bx, [h_out]
        int     21h
        mov     dx, m_done
        call    print
        mov     ax, 4c00h
        int     21h
fail:   mov     dx, m_fail
        call    print
        mov     ax, 4c01h
        int     21h
; DX:0, CX bytes; keeps DX.  Copied first: DOS may not write from the card
write:  pusha
        push    ds
        push    es
        mov     bx, cx
.more:  mov     cx, 1000h
        cmp     bx, cx
        jae     .go
        mov     cx, bx
.go:    push    cx
        push    cs
        pop     es
        mov     ds, dx
        xor     si, si
        mov     di, buffer
        push    cx
        shr     cx, 1
        rep     movsw
        pop     cx
        push    cs
        pop     ds
        push    bx
        push    dx
        mov     bx, [h_out]
        mov     dx, buffer
        mov     ah, 40h
        int     21h
        pop     dx
        pop     bx
        pop     cx
        add     dx, 100h
        sub     bx, cx
        jnz     .more
        pop     es
        pop     ds
        popa
        ret
print:  mov     ah, 9
        int     21h
        ret

over    db      0
pending db      0
narrow  db      0
mask1   db      0
mask2   db      0
ticker  dw      0
begun   dw      0
used    dw      0
logpos  dw      0
logseg  dw      0
drvseg  dw      0
spsave  dw      0
h_out   dw      0
loadat  dw      0, 0
target  dw      0, 0
own     db      0
entry1  dd      0
entry2  dd      0
f_out   db      'DRV.OUT', 0
f_drv   db      'A:\IBMIAA\IADOSRFS.SYS', 0, 13, 10, 0
m_hello db      'Step 1: how the newer driver talks to the card (up to 4 minutes)', 13, 10, '$'
m_done  db      'Done.', 13, 10, '$'
m_fail  db      'This step could not run.', 13, 10, '$'
block:
request db      26, 0, 0                ; length, unit, command 0 = start
        dw      0                       ; status
        times 8 db 0
        db      0                       ; units
r_break dd      0                       ; end of memory; the driver returns its own
r_line  dd      0                       ; its line of CONFIG.SYS
        db      0
        dw      0
r_ticks dw      0
r_over  db      0
r_steps dd      0
        align   2
regs    times 320 dw 0
blockend:
firstseg dw     0
vectors times 512 dw 0
buffer  times 4096 db 0
        times 1024 dw 0
stack_top:
