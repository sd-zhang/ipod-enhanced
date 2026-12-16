"""Exercise the native 25.1.3 bitmap dispatcher and compare with stock pixels."""
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory
import unittest

from unicorn import UC_HOOK_CODE
from unicorn import arm_const as arm

from build import compose
from image import load_stock, resources
from research_clock import REG, STACK
from test_disc_render_native import FRAME, CONTEXT, RECT, SURFACE, SCREEN
from test_render_native import Pixels, SRC, DST

SPRITE, BRUSH, OUT = SURFACE+0x100, 0x10018000, RECT+64
BACKGROUND = random.Random(35).randbytes(153600)


class BitmapSurface(Pixels):
    def __init__(self, image):
        super().__init__(image)
        # The native graphics constructor reads the global default font.
        self.cpu.mem_map(0x10800000, 0x200000)
        source, destination, size = struct.unpack_from('<3I', image, 0x8406c)
        self.cpu.mem_write(destination, image[source:source+size])
        self.maps = resources(image)['BMap']
        self.image = image

        def mutex(cpu, pc, size, context):
            cpu.reg_write(REG[0], 0)
            cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

        for at in (0xd6a64, 0xd6afc, 0xa09b0, 0xa0bcc, 0xa0c00):
            self.cpu.hook_add(UC_HOOK_CODE, mutex, begin=at, end=at)
        self.surface(CONTEXT, SURFACE, FRAME, 640, 0x565, SCREEN)

    def surface(self, context, surface, pixels, pitch, fmt, bounds):
        self.write(RECT, *bounds)
        self.write(STACK, 0, fmt, 0, 0)
        self.execute(0x13b970, r0=surface, r1=RECT, r2=pixels, r3=pitch)
        self.execute(0x210638, r0=context)
        self.execute(0x211a70, r0=context, r1=surface)
        self.write(context+0x34, *bounds)

    def paint(self, key, x, y, clip=SCREEN, measure=False):
        at, length = self.maps[key]
        fmt, pitch, depth, _, _, height, width, size = struct.unpack_from('<IHH5I', self.image, at)
        assert depth == 16 and length == size+28 and size == pitch*height
        self.surface(BRUSH, SPRITE, at+28, pitch, fmt, (0, 0, height, width))
        self.write(CONTEXT+0x34, *clip)
        self.cpu.mem_write(OUT, struct.pack('<4i', y, x, y+height, x+width))
        self.cpu.mem_write(FRAME-16, b'!'*16+BACKGROUND+b'!'*16)
        cost = 0

        def count(*args):
            nonlocal cost
            cost += 1

        if measure:
            hook = self.cpu.hook_add(UC_HOOK_CODE, count)
        try:
            self.execute(0x210114, r0=CONTEXT, r1=BRUSH, r2=RECT, r3=OUT, limit=6000000)
        finally:
            if measure:
                self.cpu.hook_del(hook)
        pixels = self.cpu.mem_read(FRAME-16, 153632)
        assert pixels[:16] == pixels[-16:] == b'!'*16
        assert self.cpu.mem_read(at, length) == self.image[at:at+length]
        return pixels[16:-16], cost


class _BitmapFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stock = load_stock(Path('iPod_25.1.3.ipsw'))
        cls.stock = stock.osos
        with TemporaryDirectory() as directory:
            cls.image, cls.symbols, _ = compose(stock, Path(directory))

    def setUp(self):
        self.old, self.new = BitmapSurface(self.stock), BitmapSurface(self.image)


class BitmapNative(_BitmapFixture):
    def compare_cost(self, key, x, y):
        before, old = self.old.paint(key, x, y, measure=True)
        after, new = self.new.paint(key, x, y, measure=True)
        self.assertTrue(before == after and before != BACKGROUND)
        self.assertLess(new, old // 2)

    def test_embedded_opaque_copy_avoids_per_word_loop(self):
        for key in (0x5f3b, 0x5f17, 0x5f4c):
            with self.subTest(key=hex(key)):
                self.compare_cost(key, 0, 0)

    def test_embedded_copy_declines_aliases_and_out_of_region_spans(self):
        p = self.new
        p.cpu.mem_map(0x14338000, 0x1000)
        for src, dst in ((0x338600, 0x14338600), (0x3385f0, DST), (0x4ac060, DST)):
            # Two rows of 16 words with a shorter source pitch.
            p.write(STACK+16, 640-60, 16)
            p.execute(0x11db34, 0x1c, r4=2, r7=0xffffffff, r8=0xffffffff,
                      r9=dst, r10=15, r11=src)
            self.assertTrue(p.stock_loop)

    def test_quick_scroll_background_avoids_per_pixel_conversion_calls(self):
        self.compare_cost(0x5f5d, 112, 91)

    def test_black_text_on_white_preserves_every_pair_at_lower_cost(self):
        coverage = bytes(range(256)) + b'\x00'
        white = b'\xff'*1320
        costs = []
        for m in (self.old, self.new):
            cost = 0

            def count(*args):
                nonlocal cost
                cost += 1

            hook = m.cpu.hook_add(UC_HOOK_CODE, count)
            result = m.glyph(coverage, white, 0, 4, 0, 256, 0x1213a0)
            m.cpu.hook_del(hook)
            costs.append((cost, result))
        self.assertEqual(costs[0][1], costs[1][1])
        self.assertLess(costs[1][0], costs[0][0] // 3)

    def test_colored_glyphs_and_mixed_backgrounds_keep_native_blending(self):
        coverage = bytes(range(256)) + b'\x00'
        for ink, pair in ((0, b'\xff\xff\xef\xff'), (0, b'\x00\x00\xff\xff'),
                          (1, b'\xff'*4), (0xffff, b'\x0d\x5b'*2)):
            for shift in (0, 4):
                args = coverage, pair*330, ink, shift, 2, 253, 0x1213a0
                self.assertEqual(self.old.glyph(*args), self.new.glyph(*args))

    def test_clipping_shifts_small_tails_and_offscreen_origins(self):
        for key in (0x5f3b, 0x5f17, 0x5f4c, 0x5f5d, 0x5ee4, 0x55bf):
            for x, clip in ((-9, (5, 0, 16, 280)), (6, (2, 8, 20, 38)), (317, SCREEN)):
                with self.subTest(key=hex(key), x=x):
                    before, _ = self.old.paint(key, x, 1, clip)
                    after, _ = self.new.paint(key, x, 1, clip)
                    # The clipped edge of a transparent sprite may be empty.
                    self.assertTrue(before == after)
                    if key == 0x55bf and x == 317:
                        self.assertTrue(after == BACKGROUND)

    def test_blend_preserves_color_rounding_and_padding(self):
        # All source alpha levels, dark/light and non-grey ink, varied backdrop.
        data = struct.pack('<256H', *(v << 12 | color for v in range(16)
                                       for color in range(0, 4096, 273)))
        rows = data + random.Random(4444).randbytes(512)
        for dest_format, converter in ((0x565, 0x1213a0), (0x555, 0x1213a0), (0x2565, 0x121618)):
            results = []
            for p in (self.old, self.new):
                p.cpu.mem_write(SRC, rows)
                p.cpu.mem_write(DST-8, BACKGROUND[:1032])
                # Native loop entry after clipping and ARGB4444 source check.
                p.write(STACK+8, dest_format, 0x1444, 2)
                result = p.execute(0x116768, 0x14, r4=DST, r5=SRC, r7=converter, r8=16,
                                   r9=31, r10=0x1213a0, r11=2)
                self.assertEqual(p.cpu.mem_read(SRC, 1024), rows)
                results.append((result, p.cpu.mem_read(DST-8, 1032)))
            self.assertEqual(*results)


class ArtworkNative(_BitmapFixture):
    """Stock artwork format selection, cached surface and native transfer."""

    def draw(self, p, size, x, mode, clip=SCREEN, measure=False):
        descriptor, handle = 0x1001c000, 0x1001c100
        pixels = random.Random(size).randbytes(size*size*2)
        p.cpu.mem_write(SRC-8, b'?'*8 + pixels + b'?'*8)
        p.cpu.mem_write(FRAME-8, b'!'*8 + BACKGROUND + b'!'*8)
        p.surface(BRUSH, SPRITE, SRC, 4, 0x565, (0, 0, 1, 1))
        fmt = p.execute(0x1be63c, r0=7 if size == 100 else 8)
        self.assertEqual(fmt, 1028 if size == 100 else 1029)
        p.write(handle, 0, SRC)
        p.write(descriptor, 0, handle, fmt, 0, 0, size, size)
        self.assertEqual(p.execute(0x205c84, r0=descriptor, r1=SPRITE), 1)
        p.execute(0x211a70, r0=BRUSH, r1=SPRITE)
        p.execute(0x210290, r0=CONTEXT, r1=mode)
        p.write(CONTEXT+0x34, *clip)
        p.write(RECT, 0, 0, size, size)
        p.write(OUT, 32, x, 32+size, x+size)
        cost = 0

        def count(*args):
            nonlocal cost
            cost += 1

        if measure:
            hook = p.cpu.hook_add(UC_HOOK_CODE, count)
        try:
            p.execute(0x210114, r0=CONTEXT, r1=BRUSH, r2=RECT, r3=OUT, limit=1000000)
        finally:
            if measure:
                p.cpu.hook_del(hook)
        self.assertTrue(p.cpu.mem_read(SRC-8, len(pixels)+16) == b'?'*8 + pixels + b'?'*8)
        frame = p.cpu.mem_read(FRAME-8, len(BACKGROUND)+16)
        self.assertEqual(frame[:8], b'!'*8)
        self.assertEqual(frame[-8:], b'!'*8)
        return frame[8:-8], cost

    def test_cached_covers_keep_background_and_cut_instruction_count(self):
        for size, mode in ((100, 1), (200, 1), (200, 0)):
            for x in (60, 61):
                with self.subTest(size=size, mode=mode, x=x):
                    old, before = self.draw(self.old, size, x, mode, measure=True)
                    new, after = self.draw(self.new, size, x, mode, measure=True)
                    self.assertTrue(old == new and old != BACKGROUND)
                    self.assertLess(after, before // 2)

    def test_clipped_covers_and_masked_embedded_bitmaps(self):
        for mode in (0, 1):
            for x in (60, 61):
                for clip in ((44, 0, 88, 320), (32, 63, 232, 249), (45, 90, 83, 92)):
                    args = 200, x, mode, clip
                    self.assertTrue(self.draw(self.old, *args) == self.draw(self.new, *args))
        for key in (0x56b8, 0x56bb, 0x5f48):
            for x in (-3, 0, 1, 307):
                self.assertTrue(self.old.paint(key, x, 1) == self.new.paint(key, x, 1))

    def test_invalid_spans_use_native_copy_without_dereferencing(self):
        p = self.new
        routes = []

        def stop(cpu, pc, size, data):
            routes.append(pc)
            cpu.emu_stop()

        for at in (0x11dbb4, 0x11dca0):
            p.cpu.hook_add(UC_HOOK_CODE, stop, begin=at, end=at)
        for src in (0xffffff00, 0x11fffffc, 0x14040000, FRAME+4):
            for shift in (0, 16):
                n = 50 if shift else 49
                p.write(STACK+16, 640-4*n, (200-4*(n+1)) & 0xffffffff)
                p.cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
                for index, value in enumerate((100, shift, 32-shift, 0xffffffff, 0xffffffff,
                                               FRAME, n, src), start=4):
                    p.cpu.reg_write(REG[index], value)
                p.cpu.emu_start(0x11db2c, 0, count=200)
                self.assertEqual(routes, [0x11dca0 if shift else 0x11dbb4])
                routes.clear()

    def test_artwork_combine_rejects_overlapping_buffers_and_aliases(self):
        p = self.new
        for shifted in (False, True):
            trap = 0xc5dcc if shifted else 0xc59e8
            seen = []
            hook = p.cpu.hook_add(UC_HOOK_CODE, lambda *args: seen.append(True), begin=trap, end=trap)
            for src in (SRC, SRC+4, 0x14020000, 0x11fffffc):
                if shifted:
                    p.write(STACK+16, 440, 0xfffffffc)
                    p.execute(0xc5abc, 0x1c, r0=2, r4=1, r5=16, r6=16, r7=50,
                              r8=0xffff, r9=0xffff0000, r10=SRC, r11=src)
                else:
                    p.execute(0xc5884, 0x1c, r0=0xffffffff, r4=1, r5=4, r6=444, r7=49,
                              r8=0xffffffff, r10=SRC, r11=src)
                self.assertTrue(seen)
                seen.clear()
            p.cpu.hook_del(hook)

    def test_adjacent_covers_accept_touching_ranges_and_reject_one_word_overlap(self):
        for shifted in (False, True):
            trap = 0xc5dcc if shifted else 0xc59e8
            visits = []
            hook = self.new.cpu.hook_add(UC_HOOK_CODE, lambda *args: visits.append(True),
                                         begin=trap, end=trap)
            # Two tightly packed rows. The shifted loop also reserves a
            # word on either side of the source and a partial output word.
            for overlap in (0, 4):
                for src, dst in ((SRC, SRC+400+8*shifted-overlap),
                                 (SRC+840+4*shifted-overlap, SRC)):
                    results = []
                    for p in (self.old, self.new):
                        p.cpu.mem_write(SRC, BACKGROUND[:1400])
                        if shifted:
                            p.write(STACK+16, 440, 0xfffffffc)
                            value = p.execute(0xc5abc, 0x1c, r0=2, r4=2, r5=16, r6=16, r7=50,
                                              r8=0xffff, r9=0xffff0000, r10=dst, r11=src)
                        else:
                            value = p.execute(0xc5884, 0x1c, r0=0xffffffff, r4=2, r5=4, r6=444,
                                              r7=49, r8=0xffffffff, r10=dst, r11=src)
                        results.append((value, p.cpu.mem_read(SRC, 1400)))
                    self.assertEqual(*results)
                    self.assertEqual(bool(visits), bool(overlap))
                    visits.clear()
            self.new.cpu.hook_del(hook)
