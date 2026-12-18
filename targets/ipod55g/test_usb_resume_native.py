"""5.5G USB session tests. Native queue creation, ordering, cue and seek.

Supply the platform, heap, synthetic track tables, file capabilities and
UI notifications. Emulate the two sides of USB with separate machines.
"""
from pathlib import Path
import tempfile
import unittest

from build import compose
from image import load_stock
from research_actions import Machine, PREFS, QUERY, REG, STACK, UI, arm
from test_actions_native import HEADER, ORDER, PLAYING, QUEUE, SHUFFLE, seed
from test_actions_query_native import DB

PLAYER = 0x10038000
ART = 0x10882b70
PROVIDER = 0x1008b000


class USBResume(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            cls.image, cls.symbols, _ = compose(load_stock(Path('iPod_25.1.3.ipsw')), Path(tmp))

    def machine(self):
        m = Machine(self.image)
        seed(m)
        m.write(0x1081d9cc, PLAYING)
        m.write(PLAYING, 0x66cad4, QUEUE, QUERY)
        m.write(QUERY+0xcf8, DB)
        m.write(PREFS+4, PLAYER)
        m.write(PLAYER, PREFS)
        m.write(QUEUE+12, DB)
        m.write(DB+4, 0x74646174, 0x10050000)
        m.cpu.mem_write(DB+0x18, b'\x04')
        m.write(0x10821478, 20000)
        m.write(m.read(0x21e448), UI)
        for address in (0xc9a84, 0xc9b58, 0x1ea03c, 0xb4fac, 0xb4fe4):
            m.hook(address, lambda: 0)
        return m

    @staticmethod
    def track(m, at, number):
        m.write(at, DB)
        m.write(at+0x58, 300000)
        # All IDs have the same low word. A truncated comparison cannot match.
        m.write(at+0x108, 1, number)

    def capture(self, shuffle=False, paused=False):
        m = self.machine()
        entries = []
        for i, number in enumerate((1, 2, 3, 1, 4)):
            track = 0x10060000+number*512
            self.track(m, track, number)
            entry = 0x10068000+i*64
            m.write(entry, QUEUE, HEADER, 0, 0, 70+i, 0, 0, 0, track)
            entries.append(entry)
        m.write(HEADER+48, len(entries)<<16)
        m.write(ORDER+12, len(entries), *entries)
        m.write(SHUFFLE+12, len(entries), *(entries[i] for i in (2, 0, 3, 4, 1)))
        m.cpu.mem_write(QUEUE+0xec, bytes([int(shuffle)]))
        m.write(PLAYING+20, 2)
        m.write(PLAYER+0x2a4, entries[3 if shuffle else 2])
        m.write(PLAYER+0x2768, int(not paused))
        m.write(PLAYER+0x2778, 157000)
        m.write(PLAYER+0x2998, 300000)
        m.call(self.symbols['usb_before_stop'], QUERY)
        m.call(self.symbols['usb_disk'], QUERY)
        return bytes(m.cpu.mem_read(0x10700000, 0x100000))

    def finish(self, m):
        # Execute the stock MusicUI tail, including the real manager getter,
        # provider enable and asynchronous request construction.
        m.write(0x1081e0a0, 1)
        m.hook(0x29dff4, lambda: 1)
        m.write(ART+0x3c, 0x675db4, 1, PROVIDER-32)
        m.write(PROVIDER-32, PROVIDER-16)
        m.write(PROVIDER-16, PROVIDER, 0x100000, 1)
        m.write(PROVIDER, 0x6732a4)
        m.hook(0xd1e70, lambda: m.signals.append(m.reg(0)) or 0)
        m.hook(0x1f15b0, lambda: 0)
        m.hook(0x25a974, m.allocate)

        def enqueue():
            self.assertEqual(m.reg(0), ART+16)
            self.assertEqual(m.cpu.mem_read(ART+0x54, 1), b'\x01')
            self.assertEqual(m.cpu.mem_read(PROVIDER+0x70, 1), b'\x01')
            req = m.reg(1)
            m.pending.append(req)
            self.assertEqual(m.cpu.mem_read(req+8, 1), b'\x01')
            m.covers.append((m.read(req), m.read(req+4)))
            return 0

        m.hook(0x28d238, enqueue)
        for addr in (0x130090, 0x218be4):
            m.hook(addr, lambda: 0)
        m.hook(0x1300f4, lambda: m.messages.append(m.reg(1)) or 0x1008d000)
        m.hook(0x13d6d4, lambda: self.assertEqual(m.reg(1), ART))
        m.cpu.reg_write(REG[4], UI)
        m.cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
        m.cpu.emu_start(0x1ed320, 0x1ed330, count=300000)
        self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_PC), 0x1ed330)
        self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_SP), STACK)

    def restore(self, snapshot, library, imported=True, setting=0):
        m = self.machine()
        m.cpu.mem_write(0x10700000, snapshot)
        m.cpu.mem_write(PREFS+0x20, bytes([setting]))
        m.write(PLAYING+4, 0)
        m.write(PLAYING+20, -1)
        m.cpu.mem_write(PREFS+3, b'\x01')
        m.cpu.mem_write(UI+0x489, b'\x01')
        for i, number in enumerate(library):
            at = 0x10070000+i*512
            self.track(m, at, number)
            m.call(0xc97c4, at)

        # Queue storage and native listener setup follow the Songs fixture.
        for addr in (0xa3a44, 0x16799c, 0x1669f8, 0x1679b0, 0xb35cc, 0x947f8, 0xb3e5c,
                     0xa4fc0, 0xa8264, 0x148e18, 0x25ab48):
            m.hook(addr, lambda: 0)
        m.hook(0xa00d0, lambda: 5)
        m.cursor = 0x10048000

        def handle():
            ptr = m.cursor
            m.cursor += 0x120
            self.assertLess(m.reg(0), 256)
            m.write(ptr, ptr+32)
            return ptr

        m.hook(0xa8114, handle)
        for addr in (0xa8180, 0xa8178):
            m.hook(addr, m.allocate)
        m.call(0xb29b0, QUERY, 0)
        m.call(0xcc7a8, QUERY)
        self.assertEqual(m.call(0x941d8, DB+0x48), 0)
        self.assertEqual(m.call(0x94184, DB+0x7c, 0x102290, DB), 0)
        self.assertEqual(m.call(0x94184, QUERY+0xca4, 0x110110, QUERY), 0)

        for addr in (0xb9c70, 0xa1d50, 0xa1d78, 0xa1d3c, 0xad098, 0xad6b0, 0xfb894, 0xb7858,
                     0x9fc70, 0x92710, 0xe1cf0, 0x116d84, 0x2a8a44, 0x2a9310, 0x2a87e8,
                     0x95fb0, 0x92750, 0xbabb8, 0x92838, 0xbb0f4, 0xe1834, 0xb03ac, 0x1018d8):
            m.hook(addr, lambda: 0)
        m.hook(0x24672c, lambda: 0x10075000)
        m.hook(0xa8dc4, lambda: 0x10077000)
        m.hook(0xe17a0, lambda: m.write(m.reg(2), 8) or 0)
        m.hook(0xac6f4, lambda: self.fail('USB exit started playback'))
        if imported:
            m.call(self.symbols['usb_imported'])
        m.covers, m.messages, m.signals, m.pending = [], [], [], []
        self.finish(m)
        self.assertEqual(m.read(PLAYER+0x2768), 0)
        self.assertLess(m.cursor, 0x10050000)
        return m

    def check_queue(self, m, expected, row, elapsed):
        q = m.read(PLAYING+4)
        self.assertTrue(q)
        self.assertEqual(m.read(m.read(q+40)+48)>>16, len(expected))
        entries = [m.call(0x235a54, PLAYING, i) for i in range(len(expected))]
        self.assertEqual([m.read(m.read(e+32)+0x10c) for e in entries], expected)
        self.assertEqual(m.read(PLAYING+20), row)
        self.assertEqual(m.read(PLAYER+0x2a4), entries[row])
        self.assertEqual(m.call(0x9ba00, QUERY), 2)
        self.assertEqual(m.call(0x9bb30, QUERY), elapsed)
        self.assertEqual(m.events, [('refresh-add',)])
        self.assertEqual(m.covers, [(1, expected[row])])
        self.assertEqual(m.messages, [0x55000000])

    def test_stopped_cover_reaches_artwork_worker_once(self):
        m = self.restore(self.capture(paused=True), [4, 3, 1])
        self.assertEqual(m.signals, [PROVIDER+0x4c])
        # Supply the queued node to Apple's event handler. Leave the provider
        # dispatch, worker creation path and second request construction live.
        m.hook(0x28d220, lambda: int(not m.pending))
        m.hook(0x120db8, lambda: m.write(PROVIDER-48, 0, m.pending.pop()) or PROVIDER-48)
        m.hook(0x25a8f4, m.free)
        m.hook(0x11c808, lambda: 0)
        commands = []

        def command():
            self.assertEqual(m.reg(0), PROVIDER+0x20)
            req = m.reg(1)
            commands.append((m.read(req), m.read(req+4), m.read(req+8) & 255))
            return 0

        m.hook(0x28d3e8, command)
        m.call(0x1c00e8, ART)
        self.assertEqual(commands, [(1, 3, 1)])
        self.assertEqual(m.signals, [PROVIDER+0x4c]*2)
        self.finish(m)
        self.check_queue(m, [1, 3, 1, 4], 1, 157000)

    def test_reordered_library_addition_and_removal(self):
        m = self.restore(self.capture(), [4, 3, 5, 1])
        self.check_queue(m, [1, 3, 1, 4], 1, 157000)

    def test_deleted_or_ambiguous_current_advances(self):
        for ids in ([2, 4, 1], [2, 3, 4, 3, 1]):
            with self.subTest(ids=ids):
                self.check_queue(self.restore(self.capture(), ids), [1, 2, 1, 4], 2, 0)

    def test_shuffle_preserves_second_occurrence(self):
        m = self.restore(self.capture(shuffle=True, paused=True), [1, 4, 3])
        self.check_queue(m, [3, 1, 1, 4], 2, 157000)

    def test_queue_keeps_its_own_order_under_either_shuffle_setting(self):
        # 1966c0 turns shuffle on from the saved setting. Song Shuffle and
        # Album Shuffle must not discard a queue started in list order.
        for setting in (0, 1, 2):
            for shuffle, expected, row in ((False, [1, 3, 1, 4], 1), (True, [3, 1, 1, 4], 2)):
                with self.subTest(setting=setting, shuffle=shuffle):
                    m = self.restore(self.capture(shuffle=shuffle, paused=True), [4, 3, 1], setting=setting)
                    self.check_queue(m, expected, row, 157000)
                    q = m.read(PLAYING+4)
                    self.assertEqual(m.cpu.mem_read(q+0xec, 1)[0] & 1, int(shuffle))

    def test_no_wrap_or_retry_on_failed_import(self):
        for ids, imported in (([2], True), ([2, 3], False)):
            with self.subTest(imported=imported):
                m = self.restore(self.capture(), ids, imported)
                m.call(self.symbols['usb_imported'])
                self.finish(m)
                self.assertFalse(m.covers or m.messages)
                self.assertFalse(m.read(PLAYING+4))
                self.assertFalse(m.events)
