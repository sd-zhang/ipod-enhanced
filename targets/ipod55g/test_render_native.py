"""Compare 25.1.3 pixels, native exits and slide work against untouched stock."""
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory
import unittest

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as arm

from build import compose
from image import load_stock
from research_clock import REG, STACK, RETURN
from test_disc_render_native import Raster, SURFACE, FRAME, CONTEXT, RECT, SCREEN

SRC, DST = 0x10020000, 0x10022000
SAVED = tuple(0xabc00000 + i for i in range(8))
FULL = 0xffffffff


class Pixels:
    """Run inner loops through their real epilogues with canary saved registers."""
    def __init__(self, image):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.cpu.mem_map(0, 0x800000)
        self.cpu.mem_write(0, image)
        self.cpu.mem_map(0x10000000, 0x100000)
        self.cpu.mem_map(0x14020000, 0x1000)
        self.cpu.mem_map(0x11fff000, 0x2000)
        self.cpu.mem_map(0x20000000, 0x1000)
        self.stock_loop = False
        self.cpu.hook_add(UC_HOOK_CODE, self.fallback, begin=0x11db38, end=0x11db38)

    def fallback(self, *args):
        self.stock_loop = True

    def write(self, at, *values):
        self.cpu.mem_write(at, struct.pack(f'<{len(values)}I', *values))

    def execute(self, pc, frame=0, *, limit=500000, **regs):
        self.stock_loop = False
        self.cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
        self.cpu.reg_write(arm.UC_ARM_REG_LR, RETURN)
        if frame:
            self.write(STACK+frame, *SAVED, RETURN)
        for i, reg in enumerate(REG):
            self.cpu.reg_write(reg, regs.get(f'r{i}', SAVED[i-4] if 4 <= i < 12 else 0))
        self.cpu.emu_start(pc, RETURN, count=limit)
        assert self.cpu.reg_read(arm.UC_ARM_REG_PC) == RETURN
        assert self.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK + (frame + 36 if frame else 0)
        assert tuple(self.cpu.reg_read(reg) for reg in REG[4:12]) == SAVED
        return self.cpu.reg_read(REG[0])

    def copy(self, seed, words, rows=3, dst=DST, left=FULL, right=FULL, src_pitch=640, dst_pitch=640):
        self.cpu.mem_write(SRC-32, seed)
        self.write(STACK+16, dst_pitch-4*(words-1), src_pitch-4*words)
        result = self.execute(0x11db34, 0x1c, r4=rows, r7=left, r8=right,
                              r9=dst, r10=words-1, r11=SRC)
        return result, self.cpu.mem_read(SRC-32, len(seed))

    def glyph(self, coverage, background, ink, shift, offset, width, converter,
              *, entry=0x109d40, rows=2, src_pitch=128, pitch=640):
        self.cpu.mem_write(SRC, coverage)
        self.cpu.mem_write(DST-8, background)
        self.write(STACK+0x14, ink, shift, converter, pitch - 2*width)
        self.execute(entry, 0x24, r0=ink, r4=DST+offset, r5=rows, r6=SRC, r10=width, r11=src_pitch)
        assert self.cpu.mem_read(SRC, len(coverage)) == coverage
        return self.cpu.mem_read(DST-8, len(background))


def slide_machine(image, direction, top=24):
    """Two real surfaces. Supply the clock, display services and timer teardown."""
    m = Raster(image)
    del m.hooks[0xf0]
    trans = 0x10017000
    for at in (0xd6a64, 0xd6afc, 0x130090, 0x218be4, 0x1300f4, 0x13d524, 0x21ac04, 0x202100):
        m.hook(at, lambda: 0)  # Locks, events, display and timer teardown.
    m.now = 150000
    m.hook(0xa0b10, lambda: m.now)
    m.cpu.mem_write(trans+0x134, bytes(m.cpu.mem_read(CONTEXT, 0x44)))
    m.write(trans+0x168, *SCREEN)
    m.write(RECT, *SCREEN)
    rng = random.Random(34)
    for i, off in enumerate((0x180, 0x1d4)):
        surf, src = SURFACE+0x100*(i+1), 0x10210000+i*0x30000
        m.call(0x13b970, surf, RECT, src, 640, 0, 0x565, 0, 0)
        m.call(0x210638, trans+off)
        m.call(0x211a70, trans+off, surf)
        m.write(trans+off+0x34, *SCREEN)
        m.cpu.mem_write(src, rng.randbytes(153600))
    for off in (0x58, 0xe8, 0x10c, 0xf8):
        m.write(trans+off, top, 0, 240, 320)
    m.write(trans+0x11c, top, direction*320, 240, 320+direction*320)
    m.write(trans+0xa4, int(direction == 1), -direction, 320, 1, 0, 300)
    m.write(trans+0xe4, 0x10010000)
    m.write(trans+0x108, 0x10014000)
    m.blank()
    return m, trans


def slide(image, direction):
    """Count just the stock eased slide step."""
    m, trans = slide_machine(image, direction)
    instructions = 0

    def count(*args):
        nonlocal instructions
        instructions += 1

    m.cpu.hook_add(UC_HOOK_CODE, count)
    m.cpu.reg_write(REG[0], trans)
    m.cpu.reg_write(REG[1], 0)
    m.cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
    m.cpu.reg_write(arm.UC_ARM_REG_LR, RETURN)
    m.cpu.emu_start(0x2028fc, RETURN, count=400000)
    assert m.cpu.reg_read(arm.UC_ARM_REG_PC) == RETURN
    assert m.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK
    return m.cpu.mem_read(FRAME, 153600), m.read(trans+0x21c), instructions


class RenderNative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stock = load_stock(Path('iPod_25.1.3.ipsw'))
        cls.stock = stock.osos
        with TemporaryDirectory() as directory:
            cls.image, cls.symbols, _ = compose(stock, Path(directory))

    def setUp(self):
        self.old, self.new = Pixels(self.stock), Pixels(self.image)

    def test_full_rows_block_tails_and_stock_fallbacks(self):
        seed = random.Random(23).randbytes(0x2900)
        extended = 'ipod55g_copy_shifted' in self.symbols
        for words in range(2, 161):
            self.assertEqual(self.old.copy(seed, words), self.new.copy(seed, words))
            self.assertEqual(self.new.stock_loop, words < 8 and not extended)
        for args in (dict(dst=SRC), dict(dst=SRC+4), dict(dst=SRC-4), dict(dst=SRC+640),
                     dict(left=0xffff), dict(right=0xffff0000), dict(src_pitch=636),
                     dict(dst_pitch=644), dict(rows=0)):
            self.assertEqual(self.old.copy(seed, 64, **args), self.new.copy(seed, 64, **args))
            supported = extended and bool({'left', 'right', 'src_pitch'} & args.keys())
            self.assertEqual(self.new.stock_loop, args.get('rows') != 0 and not supported)

    def test_alias_crossing_and_non_ram_destinations_keep_original_accesses(self):
        for dest in (0x14020000, 0x11fffffc, 0x20000000):
            self.new.copy(bytes(0x2900), 32, rows=1, dst=dest)
            self.assertTrue(self.new.stock_loop)

    def test_glyph_coverage_clips_odd_tails_and_converter_fallback(self):
        rng = random.Random(55)
        background = rng.randbytes(1320)
        coverage = bytes(range(256)) + b'\x00'
        for ink in (0, 0xffff, 0x8410, 0x57e2):
            for shift in (0, 4):
                for offset, width in ((0, 256), (2, 253), (0, 7), (2, 2)):
                    args = coverage, background, ink, shift, offset, width, 0x1213a0
                    self.assertEqual(self.old.glyph(*args), self.new.glyph(*args))
        args = coverage, background, 0x4488, 4, 2, 251, 0x1213a4
        self.assertEqual(self.old.glyph(*args), self.new.glyph(*args))

    def test_black_text_edges_and_mixed_backgrounds(self):
        if getattr(self, 'revision', 43) < 43:
            self.skipTest('package predates r43')
        rng = random.Random(43)
        coverage = bytes(range(256)) + rng.randbytes(256)
        white = b'\xff' * 1320
        for shift in (0, 4):
            for offset in (0, 2):
                for width in (1, 2, 3, 4, 5, 8, 13, 32, 127, 255, 318):
                    for at in (None, 0, 1, width // 2, width - 1):
                        bg = bytearray(white)
                        if at is not None:
                            start = 8 + offset + at * 2
                            bg[start:start+2] = b'\x21\x84'
                        args = coverage, bytes(bg), 0, shift, offset, width, 0x1213a0
                        kw = dict(entry=0x109840, src_pitch=160)
                        self.assertEqual(self.old.glyph(*args, **kw), self.new.glyph(*args, **kw),
                                         (shift, offset, width, at))
        for ink, converter, pitch, rows in ((0xffff, 0x1213a0, 640, 2), (0, 0x1213a4, 640, 2),
                                           (0, 0x1213a0, 636, 2), (0, 0x1213a0, 640, 0)):
            args = coverage, white, ink, 4, 0, 16, converter
            kw = dict(entry=0x109840, pitch=pitch, rows=rows)
            self.assertEqual(self.old.glyph(*args, **kw), self.new.glyph(*args, **kw))

    def test_transparent_glyph_leaves_all_destination_words_untouched(self):
        if getattr(self, 'revision', 43) < 43:
            self.skipTest('package predates r43')
        from unicorn import UC_HOOK_MEM_WRITE
        writes = []
        self.new.cpu.hook_add(UC_HOOK_MEM_WRITE, lambda *args: writes.append(args[2]),
                              begin=DST, end=DST+1279)
        for offset in (0, 2):
            for shift in (0, 4):
                self.new.glyph(bytes(256), b'\xff' * 1320, 0, shift, offset, 14, 0x1213a0,
                               entry=0x109840)
        self.assertEqual(writes, [])

    def test_black_text_every_coverage_pair_and_work_budget(self):
        if getattr(self, 'revision', 43) < 43:
            self.skipTest('package predates r43')
        args = bytes(range(256)) + b'\0', b'\xff' * 1320, 0, 4, 0, 256, 0x1213a0
        reference = self.old.glyph(*args, entry=0x109840)
        costs = []
        for entry in (0x109d40, 0x109840):
            count = 0
            def visit(*_):
                nonlocal count
                count += 1
            hook = self.new.cpu.hook_add(UC_HOOK_CODE, visit)
            self.assertEqual(reference, self.new.glyph(*args, entry=entry))
            self.new.cpu.hook_del(hook)
            costs.append(count)
        self.assertLess(costs[1], costs[0] * 0.65)

    def test_color_unpack_and_in_place_alpha_including_aliases(self):
        rng = random.Random(18)
        for fmt in (0x565, 0x2565, 0x555, 0x1444, 0x1888, 4):
            for value in (0, 1, 0x7fff, 0x8000, 0xffff, 0x12345678, FULL):
                for m in (self.old, self.new):
                    m.cpu.mem_write(DST, b'!'*12)
                    self.assertEqual(m.execute(0x11dfa8, r0=value, r1=fmt, r2=DST+3), DST+3)
                self.assertEqual(self.old.cpu.mem_read(DST, 12), self.new.cpu.mem_read(DST, 12))
        for opacity in range(256):
            seed = rng.randbytes(20)
            for offset in (-4, -1, 0, 1, 4):
                for m in (self.old, self.new):
                    m.cpu.mem_write(DST, seed)
                    self.assertEqual(m.execute(0x21f0c8, r0=DST+7, r1=DST+7+offset, r2=opacity), DST+7)
                self.assertEqual(self.old.cpu.mem_read(DST, 20), self.new.cpu.mem_read(DST, 20))

    def test_both_slide_directions_preserve_title_and_reduce_work(self):
        for direction in (1, -1):
            before, displacement, cost = slide(self.stock, direction)
            after, actual, work = slide(self.image, direction)
            self.assertEqual(after, before)
            self.assertEqual(actual, displacement)
            self.assertNotEqual(actual, 0)
            self.assertEqual(after[:24*640], b'\x5a\xa5' * (24*320))
            self.assertLess(work, cost // 2)

    def test_slide_work_includes_narrow_edges_and_uneven_splits(self):
        if getattr(self, 'revision', 42) < 42:
            self.skipTest('package predates r42')
        for direction in (-1, 1):
            m, t = slide_machine(self.image, direction)
            instructions = 0

            def count(*args):
                nonlocal instructions
                instructions += 1

            m.cpu.hook_add(UC_HOOK_CODE, count)
            for ms in (0, 15, 30, 44, 60, 103, 150, 210, 270, 285):
                with self.subTest(direction=direction, ms=ms):
                    m.now = ms * 1000
                    instructions = 0
                    m.call(0x2028fc, t, 0)
                    self.assertLess(instructions, 13000)
                    self.assertEqual(m.cpu.mem_read(FRAME, 24*640), b'\x5a\xa5' * (24*320))

    def test_single_column_matches_stock_on_masks_pitch_and_overlap(self):
        if getattr(self, 'revision', 42) < 42:
            self.skipTest('package predates r42')
        seed = random.Random(42).randbytes(0x3400)

        def run(m, dst, mask, pitch, rows):
            m.cpu.mem_write(SRC-32, seed)
            m.write(STACK+12, FULL ^ mask, 0, pitch)
            result = m.execute(0x11d990, 0x1c, r0=1, r4=rows, r7=mask,
                               r9=dst, r10=640, r11=SRC)
            return result, m.cpu.mem_read(SRC-32, len(seed))

        for dst in (DST, SRC, SRC+640, SRC-4):
            for mask in (FULL, 0xffff, 0xffff0000):
                for pitch in (636, 640):
                    for rows in (0, 1, 5):
                        args = dst, mask, pitch, rows
                        self.assertEqual(run(self.new, *args), run(self.old, *args))

    def test_repaint_between_start_and_first_timer_uses_native_position(self):
        if 'ipod55g_slide_repaint' not in self.symbols: self.skipTest('package predates r41')
        for direction, usec in ((1, 44468), (-1, 42935)):
            with self.subTest(direction=direction):
                m, t = slide_machine(self.image, direction)
                m.now = 0
                m.call(0x2028fc, t, 1)
                # A window update before the timer can repaint the active slide.
                table, accessor = 0x10019000, 0x10019200
                m.write(t, table)
                m.write(table+0x5c, accessor)
                m.hook(accessor, lambda: m.read(t+0x150)+4)
                m.write(t+0x20, 0x800)
                m.write(RECT, *SCREEN)
                m.now = usec
                m.blank()
                instructions = 0

                def count(*args):
                    nonlocal instructions
                    instructions += 1

                hook = m.cpu.hook_add(UC_HOOK_CODE, count)
                m.call(0x202ee4, t, 0, RECT)
                m.cpu.hook_del(hook)
                # Less work than the stationary 320 x 216 repaint in r40.
                self.assertLess(instructions, 20000)
                repaint = m.read(t+0x21c), bytes(m.cpu.mem_read(FRAME, 153600))
                self.assertEqual(repaint[0], (direction * 304) & FULL)
                m.blank()
                m.call(0x2028fc, t, 0)
                self.assertEqual(repaint[0], m.read(t+0x21c))
                self.assertEqual(repaint[1], bytes(m.cpu.mem_read(FRAME, 153600)))

    def test_slide_repaint_preserves_other_modes_and_timer_ownership(self):
        if 'ipod55g_slide_repaint' not in self.symbols: self.skipTest('package predates r41')
        m, t = slide_machine(self.image, 1)
        m.now = 0
        m.call(0x2028fc, t, 1)
        target = self.symbols['ipod55g_slide_repaint']
        calls = []
        for at in (0x202d0c, 0x2028fc, 0x202100, 0x151694, 0x13d524):
            m.hook(at, lambda at=at: calls.append((at, m.reg(0))))
        state = lambda: bytes(m.cpu.mem_read(t, 0x228))
        start = state()
        def repaint():
            calls.clear()
            m.call(target, t)
            self.assertEqual(calls, [(0x202d0c, t)])
        for off, value in ((0xe4, 0), (0x108, 0), (0x178, 1), (0x132, 1),
                           (0xa4, 2), (0xa4, 0x101), (0xa4, 0x201), (0xa8, 1),
                           (0xac, 300), (0xb8, 200), (0x168, 25), (0x170, 230),
                           (0x16c, 10), (0x174, 310), (0xfc, 4), (0x110, 4),
                           (0x120, 300), (0x1d0, 319), (0x21c, 322), (0x224, 630)):
            with self.subTest(offset=off, value=value):
                m.cpu.mem_write(t, start)
                m.write(t+off, value)
                m.now = 44000
                before = state()
                repaint()
                self.assertEqual(state(), before)
        m.cpu.mem_write(t, start)
        for m.now in (0, 299999, 300000, 310000, FULL):
            repaint()
            self.assertEqual(state(), start)
        # The SoC counter wraps during this slide. A second update at the
        # same or an older position must repaint without winding backwards.
        m.write(t+0xb4, (-20000) & FULL)
        m.now = 24468
        repaint()
        self.assertEqual(m.read(t+0x21c), 304)
        advanced = state()
        for m.now in (24468, 12000):
            repaint()
            self.assertEqual(state(), advanced)
