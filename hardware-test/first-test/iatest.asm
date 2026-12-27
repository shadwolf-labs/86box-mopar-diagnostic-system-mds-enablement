; IATEST - runs a test script on an IBM PS/2 Image Adapter/A.
;
; Reads IATEST.DAT and writes IATEST.OUT, both in the current directory.
; The script is a list of simple commands (see "table" below) that write to
; and read from the card.  Nothing else in the PC is changed: no files other
; than IATEST.OUT, no hard disk, no setup data.
;
; Build: nasm -f bin -o IATEST.COM iatest.asm
        org     100h
        cpu     286
BUFSZ   equ     4096

start:  mov     sp, stack_top
        mov     bx, PARAS               ; give back memory above the program
        mov     ah, 4ah
        int     21h
        mov     dx, m_hello
        call    print
        call    find_card
        jnc     .found
        mov     dx, m_nocard
        jmp     fail
.found: mov     dx, m_open
        push    dx
        mov     ax, 3d00h
        mov     dx, f_in
        int     21h
        pop     dx
        jc      fail
        mov     [h_in], ax
        mov     ah, 3ch
        xor     cx, cx
        mov     dx, f_out
        int     21h
        mov     dx, m_create
        jc      fail
        mov     [h_out], ax
        mov     dx, m_go
        call    print
        mov     ah, 0                   ; wait for a key; Esc stops
        int     16h
        cmp     al, 27
        je      quit
        mov     si, sig                 ; signature, slot, POS bytes
        mov     cx, siglen
.sig:   lodsb
        call    putb
        loop    .sig

next:   call    getb
        cmp     al, 13
        ja      badcmd
        xor     ah, ah
        mov     bx, ax
        shl     bx, 1
        call    [table+bx]
        jmp     next
table:  dw      c_end, c_text, c_out, c_wait, c_waitctl, c_write, c_dump
        dw      c_rom, c_in, c_fill, c_delay, c_skip, c_pattern, c_paint

c_end:  call    flush
        mov     ah, 3eh
        mov     bx, [h_out]
        int     21h
        mov     cx, 3                   ; three beeps
.beep:  push    cx
        mov     ax, 0e07h
        xor     bx, bx
        int     10h
        mov     ax, 9
        call    ticks
        pop     cx
        loop    .beep
        mov     dx, m_done
        call    print
quit:   mov     ax, 4c00h
        int     21h
badcmd: mov     dx, m_bad
fail:   call    print
        mov     ax, 0e07h
        int     10h
        mov     ax, 4c01h
        int     21h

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

; 3: wait until status bit 0 is set.  timeout in ticks -> 0, or 1 on timeout
c_wait: call    getb
        mov     cl, al
        xor     ch, ch
        mov     al, 08h
        call    port
        mov     bl, 1                   ; bit to test
        mov     bh, 1                   ; value wanted
        jmp     poll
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

; 5: write card memory.  mode, page, offset, length, data
c_write:
        call    window
        jcxz    .done
.next:  call    getb
        stosb
        loop    .next
.done:  ret

; 6: copy card memory to the results.  mode, page, offset, length
c_dump: call    window
.next:  mov     al, [es:di]
        inc     di
        call    putb
        loop    .next
        ret

; 7: copy the lower half of the card's window (ROM).  mode, page, offset, length
c_rom:  call    window
        mov     ax, es
        sub     ax, 100h
        mov     es, ax
        jmp     c_dump.next

; 8: read a card register.  offset byte -> value word
c_in:   call    getb
        call    port
        in      ax, dx
        push    ax
        call    putb
        pop     ax
        mov     al, ah
        jmp     putb

; 9: fill card memory.  mode, page, offset, length, value byte
c_fill: call    window
        call    getb
        rep     stosb
        ret

; 10: delay.  ticks byte
c_delay:
        call    getb
        xor     ah, ah
        jmp     ticks

; 11: skip part of the script unless 70000h-7FFFFh is free PC memory.
;     length dword -> 1 if skipped
c_skip: call    getw
        mov     si, ax
        call    getw
        mov     di, ax
        mov     ah, 48h                 ; largest free block
        mov     bx, 0ffffh
        int     21h
        mov     ah, 48h
        int     21h                     ; allocate it: AX = segment
        jc      .skip
        cmp     ax, 7000h
        ja      .skip
        add     ax, bx
        cmp     ax, 8000h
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

; 13: write the pattern to card memory.  mode, page, offset, length
c_paint:
        call    window
        mov     si, pattern
        rep     movsb
        ret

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
        call    getw
        push    ax
        mov     al, 06h
        call    port
        pop     ax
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
        push    40h
        pop     es
        mov     cx, ax
        mov     si, [es:6ch]
.again: mov     ax, [es:6ch]
        sub     ax, si
        cmp     ax, cx
        jbe     .again
        pop     es
        ret

print:  mov     ah, 9
        int     21h
        ret

; buffered file access; all registers but AX are preserved
getb:   push    bx
        mov     bx, [inpos]
        cmp     bx, [inlen]
        jb      .have
        push    cx
        push    dx
        mov     ah, 3fh
        mov     bx, [h_in]
        mov     cx, BUFSZ
        mov     dx, inbuf
        int     21h
        mov     dx, m_read
        jc      fail
        or      ax, ax
        jz      fail
        mov     [inlen], ax
        pop     dx
        pop     cx
        xor     bx, bx
.have:  mov     al, [inbuf+bx]
        inc     bx
        mov     [inpos], bx
        pop     bx
        ret
getw:   call    getb
        push    ax
        call    getb
        mov     ah, al
        pop     bx
        mov     al, bl
        ret
putb:   push    bx
        mov     bx, [outlen]
        mov     [outbuf+bx], al
        inc     bx
        mov     [outlen], bx
        cmp     bx, BUFSZ
        pop     bx
        jb      .done
        call    flush
.done:  ret
flush:  pusha
        mov     ah, 40h
        mov     bx, [h_out]
        mov     cx, [outlen]
        jcxz    .done
        mov     dx, outbuf
        int     21h
        mov     dx, m_write
        jc      fail
        cmp     ax, cx
        jne     fail
        mov     word [outlen], 0
        mov     ah, 68h                 ; DOS 3.3: record the file size now,
        int     21h                     ; so a crash keeps what was saved
.done:  popa
        ret

; look for POS ID 8DF0h-8DFFh in slots 1-8, the way IBM's driver does
find_card:
        mov     ax, 0c400h              ; DX = POS base
        int     15h
        jc      .none
        mov     [posbase], dx
        mov     bl, 1
.slot:  mov     ax, 0c401h              ; enable slot BL for setup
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

sig     db      'IATEST1', 0
slot    db      0
pos     times 8 db 0
siglen  equ     $ - sig
posbase dw      0
iobase  dw      0
winseg  dw      0
h_in    dw      0
h_out   dw      0
inpos   dw      0
inlen   dw      0
outlen  dw      0
f_in    db      'IATEST.DAT', 0
f_out   db      'IATEST.OUT', 0
m_hello db      'IBM Image Adapter/A test', 13, 10, '$'
m_nocard db     'No Image Adapter/A was found.', 13, 10, '$'
m_open  db      'Cannot open IATEST.DAT.', 13, 10, '$'
m_create db     'Cannot create IATEST.OUT. Is the diskette write-protected?', 13, 10, '$'
m_go    db      'Card found.', 13, 10
        db      'The screen will go blank or show patterns. That is expected.', 13, 10
        db      'Wait for three beeps, then turn the computer off.', 13, 10
        db      'Press any key to start, or Esc to cancel.', 13, 10, '$'
m_done  db      13, 10, 'Finished.', 13, 10, '$'
m_bad   db      'IATEST.DAT is damaged.', 13, 10, '$'
m_read  db      'Error reading IATEST.DAT.', 13, 10, '$'
m_write db      'Error writing IATEST.OUT. Is the diskette full?', 13, 10, '$'
imgend:
PARAS   equ     (imgend - start + 100h + 2*BUFSZ + 768 + 1024 + 32) / 16 + 1
        absolute $
        alignb  2
inbuf   resb    BUFSZ
outbuf  resb    BUFSZ
pattern resb    768
        resb    1024
stack_top:
