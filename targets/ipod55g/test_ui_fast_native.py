"""5.5G background clears and property delivery through the native callers."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from unicorn import UC_HOOK_CODE
from unicorn import arm_const as arm

from build import compose
from image import load_stock
from test_disc_popup_native import Popup, WIDGET_TASK
from test_disc_render_native import Raster, CONTEXT, RECT, SCREEN
from test_render_native import Pixels, DST
from research_clock import REG, STACK, RETURN

DATA = 0x10080000


class UIWork(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stock = load_stock(Path('iPod_25.1.3.ipsw'))
        cls.stock = stock.osos
        with TemporaryDirectory() as directory:
            cls.image, cls.symbols, _ = compose(stock, Path(directory))

    def test_opening_refresh_keeps_first_bitmaps_lists_and_timers(self):
        from research_actions import Machine, STACK as top
        if getattr(self, 'revision', 47) < 47:
            self.skipTest('before Music refresh coalescing')
        m = Machine(self.image)
        m.cpu.mem_map(0x60005000, 4096)
        ui, mgr, display, vt, msg = (DATA+i*0x1000 for i in range(5))
        m.write(ui, vt, msg+512)
        m.write(msg+512, 0x67677c, 1, msg+768)
        m.write(ui+0x20, mgr)
        m.write(ui+0x3c, 6708)
        m.write(mgr, vt, msg+256)
        m.write(mgr+0x14, 6708, 0)
        m.write(display, vt)
        m.write(vt+8, vt+0x100)
        m.write(vt+0x54, vt+0x104)
        m.write(vt+0x84, vt+0x108)
        m.write(msg, 0x666728, 0x10, msg+24)
        m.write(msg+24, 0, 0x63800026, 0, 0)
        calls = []
        identity = [2, 1]
        m.hook(vt+0x100, lambda: 1)
        m.hook(vt+0x104, lambda: calls.append((m.reg(1), m.reg(2))) or 0)
        m.hook(vt+0x108, lambda: 0)
        m.hook(0x194700, lambda: display)
        m.hook(0x1965b4, lambda: 0)
        m.hook(0x21d088, lambda: m.cpu.reg_write(arm.UC_ARM_REG_R1, identity[1]) or identity[0])
        m.hook(0x21e47c, lambda: 0)
        m.hook(0x151694, lambda: calls.append(('timer', m.reg(0))) or 0)
        m.hook(0x1c1f5c, lambda: 0)

        def dispatch(kind):
            sp = top+0x300
            m.write(sp+60, 0x16b0a4)
            m.write(sp+20, kind)
            m.cpu.reg_write(arm.UC_ARM_REG_SP, sp)
            before = m.cpu.reg_read(arm.UC_ARM_REG_CPSR)
            m.cpu.emu_start(0x15174c, 0x151750, count=200)
            self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_PC), 0x151750)
            self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_SP), sp)
            self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_CPSR), before)
            self.assertEqual(m.reg(1), kind)

        def select():
            dispatch(0x6b557020)
            m.write(0x60005010, 0xffff0000)
            m.hook(0x1ea6f8, lambda: self.assertEqual(m.reg(0), ui) or 0)
            m.cpu.reg_write(arm.UC_ARM_REG_SP, top)
            m.cpu.reg_write(arm.UC_ARM_REG_R0, ui)
            m.cpu.emu_start(0x1ebe88, 0x1ebe8c, count=200)
            self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_PC), 0x1ebe8c)
            del m.hooks[0x1ea6f8]

        def refresh(ms, paint=True, direct=False):
            dispatch(0x4d736753)
            m.write(0x60005010, 0xffff0000+1000*ms)
            calls.clear()
            if direct:
                m.call(0x1ea6f8, ui)
            else:
                m.call(0x1eeb54, ui, msg)
            bitmaps = [(0x424d6170, k) for k in (0x63ce, 0x63cf)]
            self.assertEqual(calls, bitmaps*paint+[(0x5656616c, 0x6381), ('timer', ui+0x490)], ms)

        refresh(0)
        refresh(24)
        select()
        refresh(40)
        refresh(66, False)  # counter wrap
        dispatch(0x4d736753)  # other MsgS target
        refresh(194)
        refresh(220, False)
        refresh(248, False)
        identity[1] += 1
        refresh(260)
        m.write(mgr+4, msg+260)
        refresh(270)
        refresh(280, direct=True)
        refresh(290)
        refresh(380)
        dispatch(0x77557064)
        refresh(390)
        refresh(400)
        select()
        refresh(480)
        refresh(501)
        select()
        refresh(60)
        m.write(msg+516, 2)
        refresh(80)
        m.write(msg+520, msg+784)
        refresh(100)
        m.write(mgr+0x14, 6709)
        m.write(ui+0x3c, 6709)
        refresh(120)
        refresh(140, False)
        m.write(mgr+4, 0)
        refresh(160)
        refresh(180)
        m.write(mgr+4, msg+260)
        refresh(200)
        dispatch(0x74696d65)
        refresh(220)
        refresh(240, False)
        dispatch(0x6b44776e)
        refresh(260)
        refresh(280)

    def test_fill_tails_masks_and_original_loop_guards(self):
        before, after = Pixels(self.stock), Pixels(self.image)
        after.cpu.hook_add(UC_HOOK_CODE, after.fallback, begin=0x121268, end=0x121268)

        def run(m, dst, last, pitch):
            m.cpu.mem_write(dst - 4, b'\x5a\xa5' * 680)
            regs = [0x6f230921, 17, 22, 33, dst, 2, 0xffff0000, 0xffff, last, 99, pitch-4*last]
            for reg, value in zip(REG, regs):
                m.cpu.reg_write(reg, value & 0xffffffff)
            m.write(STACK, *range(3, 12), RETURN)
            m.cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
            m.stock_loop = False
            m.cpu.emu_start(0x121200, RETURN, count=5000)
            self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_PC), RETURN)
            self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_SP), STACK+40)
            return [m.cpu.reg_read(r) for r in REG], m.cpu.mem_read(dst-4, 1360)

        cases = [(DST, last, 640, last < 17) for last in range(1, 160)]
        cases += [(DST, 85, 608, True), (0x11ffff00, 159, 640, True),
                  (0x20000010, 159, 640, True), (0x14020010, 159, 640, False)]
        for dst, last, pitch, fallback in cases:
            with self.subTest(dst=hex(dst), last=last, pitch=pitch):
                self.assertEqual(run(before, dst, last, pitch), run(after, dst, last, pitch))
                self.assertEqual(after.stock_loop, fallback)

    def test_clipped_fill_and_full_screen_budget(self):
        def draw(image):
            m = Raster(image)
            for at in (0xa09b0, 0xa0bcc, 0xa0c00, 0xd6aac):
                m.hook(at, lambda: 0)
            count = 0

            def step(*args):
                nonlocal count
                count += 1

            m.cpu.hook_add(UC_HOOK_CODE, step)
            for rect, clip in ((SCREEN, SCREEN), (SCREEN, (24, 1, 240, 319)),
                               ((24, 0, 48, 308), SCREEN), ((2, 9, 4, 39), SCREEN),
                               ((21, 17, 22, 18), SCREEN), ((20, 19, 21, 31), (0, 0, 2, 2))):
                m.blank()
                m.write(RECT, *rect)
                m.write(CONTEXT + 0x34, *clip)
                m.write(CONTEXT + 0x15, 0xff33cc55)
                count = 0
                result = m.call(0x211918, CONTEXT, RECT)
                yield result, m.pixels(), count

        for i, (a, b) in enumerate(zip(draw(self.stock), draw(self.image), strict=True)):
            self.assertEqual(a[:2], b[:2])
            if i < 3:
                self.assertLess(b[2], a[2] // 3)

    def test_broadcast_preserves_every_listener_and_registration(self):
        def notify(image):
            m = Popup(image)
            v = m.read(m.provider + 4)
            self.assertEqual(m.read(v), 0x67677c)
            widgets = [DATA + 0x1000 + i*0x200 for i in range(6)]
            for i, obj in enumerate(widgets):
                m.write(obj, 0x677290, 0, 0, WIDGET_TASK)
                m.write(obj + 0x1c, 0x6010 + i, 0x800)
            m.write(v + 4, len(widgets), DATA)
            m.write(DATA, *widgets)
            count = 0
            visits = []

            def step(cpu, pc, size, context):
                nonlocal count
                count += 1
                if pc == 0x23b704:
                    visits.append((m.reg(0), bytes(cpu.mem_read(m.reg(1)+4, 12))))

            m.cpu.hook_add(UC_HOOK_CODE, step)
            result = m.call(0x21f37c, m.provider, 0x53747220, 0x6a6a)
            self.assertEqual([a for a, _ in visits], widgets)
            self.assertEqual(m.read(v + 12), 0)
            return result, visits, m.cpu.mem_read(DATA, 0x2000), count

        a, b = notify(self.stock), notify(self.image)
        self.assertEqual(a[:3], b[:3])
        self.assertLess(b[3], a[3] * 3 // 4)
        if 'discs_fast_active_event' in self.symbols:
            # Six ordinary listeners, including iterator and dispatch.
            self.assertLess(b[3], 750)
        if getattr(self, 'revision', 43) >= 43:
            self.assertLess(b[3], 640)
        if 'ipod55g_dispatch_cell' in self.symbols:
            self.assertLess(b[3], 590)

    def test_linked_listener_start_and_end_match_nested_native_walks(self):
        if getattr(self, 'revision', 43) < 43:
            self.skipTest('package predates r43')
        from research_actions import Machine
        def walk(image, start, advance):
            m = Machine(image)
            v, cells, first, nested, cell = (DATA + n for n in (0, 64, 128, 160, 192))
            m.write(cells, 24, 42, 76)
            for n in (0, 1, 3):
                m.write(v, 0x67677c, n, cells, 0)
                m.write(cell, 0x12345678)
                for it in (first, nested):
                    m.write(it, *([0xabababab]*5))
                    self.assertEqual(m.call(start, it, v, -2), it)
                    yield bytes(m.cpu.mem_read(v, 196))
                for it in (nested, first):
                    for _ in range(n+2):
                        ok = m.call(advance, it, cell)
                        yield ok, bytes(m.cpu.mem_read(v, 196))
                    m.call(0x17cde4, it)
                    yield bytes(m.cpu.mem_read(v, 196))
                self.assertEqual(m.read(v+12), 0)
            # A listener removed all entries just before the end sentinel.
            m.write(v+4, 0)
            m.write(first, v, 0, 0, -3, 0)
            yield m.call(advance, first, cell), bytes(m.cpu.mem_read(v, 196))

        self.assertEqual(list(walk(self.stock, 0x17cda4, 0x17cc8c)),
                         list(walk(self.image, self.symbols['ipod55g_listener_start'],
                                   self.symbols['ipod55g_listener_next'])))

    def test_list_properties_preserve_primary_visibility_and_wildcard_delivery(self):
        if 'ipod55g_list_event' not in self.symbols:
            self.skipTest('package predates r39')
        from research_actions import Machine
        view, event, vtable, callback = DATA, DATA+0x400, DATA+0x800, DATA+0xc00
        primary, other = 0x8001, 0xffff
        def exercise(image):
            m = Machine(image)
            m.write(view, vtable)
            m.write(view+0x18, 0x53747220, primary)
            m.write(vtable+0xc8, callback)
            m.write(vtable+0x9c, callback+4)
            calls, result = [], []
            m.hook(callback, lambda: calls.append(('primary', m.reg(0))) or 0)
            m.hook(callback+4, lambda: calls.append(('visible', m.reg(0), m.reg(1))) or 0)
            m.hook(0x21f254, lambda: 0x1234)
            m.hook(0x13d7c0, lambda: 42)
            for flags in (0, 0x800, 0x20000000, 0x20000800):
                m.write(view+0x20, flags)
                for enabled in (0, 2):
                    m.write(view+0x74, enabled)
                    for secondary in (primary, other):
                        m.write(view+0x9c, secondary)
                        for key in (0, primary, other):
                            for kind, name in ((13, 0x53747220), (13, 0x2a2a2a2a),
                                               (13, 0x56566973), (13, 0), (3, 0)):
                                m.write(event, 0, kind, name, 0xabcd0000 | key)
                                calls.clear()
                                value = m.call(0x23b704, view, event)
                                result.append((value, tuple(calls), bytes(m.cpu.mem_read(view, 0x200))))
            return result
        native = exercise(self.stock)
        self.assertEqual(exercise(self.image), native)
        self.assertEqual({c[0] for _, calls, _ in native for c in calls}, {'primary', 'visible'})

    def test_unrelated_list_property_has_no_side_effects_and_shortens_the_miss(self):
        if 'ipod55g_list_event' not in self.symbols:
            self.skipTest('package predates r39')
        from research_actions import Machine
        from unicorn import UC_HOOK_MEM_WRITE
        m = Machine(self.image)
        m.write(DATA+0x1c, 0x6381, 0x20000800)
        m.write(DATA+0x74, 2)
        m.write(DATA+0x9c, 0x6020)
        m.write(DATA+0x404, 13, 0x564d6178, 0x6030)
        visits, writes = [], []
        m.cpu.hook_add(UC_HOOK_CODE, lambda cpu, pc, *args: visits.append(pc))
        m.cpu.hook_add(UC_HOOK_MEM_WRITE, lambda *args: writes.append(args[2]))
        self.assertEqual(m.call(0x23b704, DATA, DATA+0x400), 0)
        self.assertEqual(writes, [])
        self.assertLessEqual(len(visits), 16)

    def test_iterator_sentinels_and_listener_edits(self):
        def walk(image):
            m = Popup(image)
            v = m.read(m.provider + 4)
            iterator, cell = DATA + 128, DATA + 148
            m.write(DATA, 4, 5, 6, 7, 8, 9)
            addr = 0x14a378
            # Decode the packaged BL, including the unmodified stock target.
            target = addr + 8 + ((m.read(addr) & 0xffffff) * 4)
            expected = 0x17cc8c if image is self.stock else self.symbols['ipod55g_listener_next']
            self.assertEqual(target, expected)
            for k in (-5, -3, -2, -1, 0, 1, 2, 3, 4):
                m.write(v + 4, 3, DATA)
                m.write(iterator, v, 0, 0, k, 0, 99)
                yield m.call(target, iterator, cell), m.cpu.mem_read(iterator, 24)
            for edit, n in ((0x256240, 2), (0x25626c, 4)):
                m.write(v + 4, 3, DATA)
                m.call(0x17cda4, iterator, v, -2)
                self.assertEqual(m.read(v + 12), iterator)
                yield m.call(target, iterator, cell), m.cpu.mem_read(iterator, 24)
                # A callback resized the vector and moved the backing store.
                m.write(v + 4, n, DATA + 8)
                m.call(edit, v, 0)
                for _ in range(n+1):
                    ok = m.call(target, iterator, cell)
                    yield ok, m.cpu.mem_read(iterator, 24)
                    if not ok:
                        break
                self.assertFalse(ok)
                m.call(0x17cde4, iterator)
                self.assertEqual(m.read(v + 12), 0)

        self.assertEqual(list(walk(self.stock)), list(walk(self.image)))
