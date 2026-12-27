"""Part 4: IBM's own card program.

IMGAIDOS.SYS (your copy) is run in a small PC emulation, and everything it
sends to the emulated card is recorded.  The real card gets the same
sequence, so its picture can be compared with the emulated one.  The driver
itself does not run on the real PC."""
import struct, sys
sys.path.insert(0, '/home/claude/ia/re')
P = struct.pack
STEPS = [
    ('rect', 32, P('<HHHH', 10, 4, 60, 20)), ('col2', 7, P('<I', 0x3c)), ('rect2', 32, P('<HHHH', 40, 12, 60, 30)),
    ('col3', 7, P('<I', 0xe7)), ('line_a', 0, P('<HHHH', 5, 5, 120, 30)), ('line_b', 0, P('<HHHH', 5, 60, 20, 2)), ('line_c', 0, P('<HHHH', 100, 50, 30, 45)),
    ('line_d', 0, P('<HHHH', 120, 3, 100, 61)), ('poly', 0, P('<HHHHHH', 70, 50, 90, 50, 90, 62)), ('line_h', 0, P('<HHHH', 3, 63, 33, 63)),
    ('type3', 11, P('<B', 3)), ('dots', 0, P('<HHHH', 2, 34, 125, 40)), ('type7', 11, P('<B', 7)),
    ('mix4', 9, P('<BB', 4, 4)), ('rect_xor', 32, P('<HHHH', 20, 8, 70, 40)), ('mix2', 9, P('<BB', 2, 2)),
    ('copy', 25, P('<HHHBBHHHH', 8, 40, 24, 0, 0, 10, 4, 85, 38)), ('area_clear', 6, b''),
]
def add(s, path, rom=None, limit=90):
    import boot
    rec, state = [], dict(mode=0, page=0)
    L = boot.L; real_out, real_win, real_word = L.ia_host_io_write, L.ia_host_window_write, L.ia_host_window_writew
    class Tap:
        def __getattr__(t, n): return getattr(L, n)
        def ia_host_io_write(t, ia, r, v):
            real_out(ia, r, v)
            if r == 0: state['mode'] = v
            if r == 6: state['page'] = v
            if r in (0, 2, 4, 6): return
            if r == 0xa: v &= 0xfffe                         # never let the card interrupt the PC
            rec.append(('o', r, v))
        def ia_host_window_write(t, ia, o, v):
            real_win(ia, o, v)
            a = state['page'] << 12 | o
            if rec and rec[-1][0] == 'w' and rec[-1][1] == state['mode'] and rec[-1][2]+len(rec[-1][3]) == a: rec[-1][3].append(v)
            else: rec.append(('w', state['mode'], a, bytearray([v])))
        def ia_host_window_writew(t, ia, o, v):
            t.ia_host_window_write(ia, o, v & 255); t.ia_host_window_write(ia, o+1, v >> 8)
            real_word(ia, o, v)                          # last, so instruction RAM gets the whole word
    import ai
    ai.drv = open(path, 'rb').read(); ai.L = Tap()
    p = ai.PC(mon=4, typ=2, vga=1, rom=rom)
    def flush(name):
        k = 0
        for i, e in enumerate(rec):
            if e[0] == 'w': s.write(e[1], e[2], bytes(e[3]))
            else:
                if e[1] == 0xc and e[2] & 11 and not e[2] & 4: s.inp('ibm.%s.before%d' % (name, k), 8)
                s.out(e[1], e[2])
                if e[1] == 0xc and e[2] & 8 and e[2] & 4: s.waitctl('ibm.%s.stop%d' % (name, k)); k += 1
                elif e[1] == 0xc and e[2]: s.wait('ibm.%s.w%d' % (name, k), limit); s.inp('ibm.%s.after%d' % (name, k), 0xc); k += 1
        rec.clear()
    s.text("IBM's card program\r\n")
    # this part lets the card write its state to PC memory at 70000h, so it
    # is skipped unless DOS confirms that 70000h-7FFFFh is free
    at = len(s.b); s.b += b'\x0b\0\0\0\0'; s.got('ibm.skipped', 1); start = len(s.b); before = s.n
    flush('load'); s.delay(36); s.dump('ibm.boot', 0x61, 0x7d8000, 0x100)
    def fn(name, f, b):
        try: p.ai(f, b)
        except ai.Stop: rec.clear(); print('emulated card could not finish', name)
        flush(name)
    fn('open', 8, P('<BBB', 0, 0, 0)); s.dump('ibm.open.state', 0x61, 0x7d8000, 0x100); s.dump('ibm.open.mode', 0x61, 0x7d8a00, 0x80); s.dump('ibm.open.scr', 0x61, 0x7da400, 0x200)
    fn('init', 48, P('<H', 0x7000)); fn('mode', 29, bytes(18)); s.dump('ibm.mode.reply', 0x61, 0x7ef000, 0x40); fn('col1', 7, P('<I', 0x5a))
    for name, f, b in STEPS:
        fn(name, f, b)
        if not name.startswith(('col', 'type', 'mix')):
            for y in range(64): s.dump('ibm.%s.y%d' % (name, y), 0x61, y*1024, 128)
    struct.pack_into('<I', s.b, at+1, len(s.b)-start); s.res.append(('ibm.end', 0)); s.skip = (before, s.n)
    s.text('\r\n')
