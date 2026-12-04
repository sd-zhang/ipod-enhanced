"""Track-handover diagnostics: hook transparency, event rules and the log file.

Each hooked native instruction executes in the stock image and in a --diag
image from identical register, flag and memory state; everything the native
code can observe afterwards must match. The clock and the three native file
calls are supplied. This does not show the hooks' effect on device timing.
"""
import struct
import tempfile
import unittest
from pathlib import Path

from unicorn import arm_const as arm
import about_version
from build import compose
from image import load_stock, repack
from verify_package import audit, audit_about_version
from research_actions import Machine, REG, STACK
import diag

MESSAGE, UI, PLAYER, HOLDER, STATE, THIS = 0x10050000, 0x10051000, 0x10052000, 0x10053000, 0x10054000, 0x10055000
STREAM, OWNER, SETTINGS = 0x10056000, 0x10057000, 0x10058000
LOG_BYTES = 16 + diag.RING * 16
FLAGS = 0xf0000000


class DiagNative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(prefix='ipod55g-diag-')
        stock = load_stock(Path('iPod_25.1.3.ipsw'))
        plain, diagnostic = Path(cls.directory.name)/'plain', Path(cls.directory.name)/'diag'
        plain.mkdir(); diagnostic.mkdir()
        cls.stock = stock
        cls.plain, cls.plain_symbols, cls.plain_elf = compose(stock, plain)
        cls.image, cls.symbols, cls.elf = compose(stock, diagnostic, diag=True)

    @classmethod
    def tearDownClass(cls): cls.directory.cleanup()

    def machine(self, image, time=None):
        m = Machine(image)
        m.clock = [1000000] if time is None else time
        m.files = []
        m.hook(0xa0b10, lambda: m.clock[0])

        def opened():
            spec = bytes(m.cpu.mem_read(m.reg(0), 32))
            m.files.append(['open', struct.unpack_from('<I', spec)[0], spec[4:].split(b'\0')[0],
                            m.reg(1), m.reg(2)])
            if getattr(m, 'open_fails', False): return 0xffffffce
            m.write(m.reg(3), 0x77)
            return 0
        def written():
            m.files.append(['write', m.reg(0), bytes(m.cpu.mem_read(m.reg(1), m.reg(2))), m.reg(3)])
            m.write(m.read(m.cpu.reg_read(arm.UC_ARM_REG_SP)), m.reg(2))
            return 0
        m.hook(0xa449c, opened); m.hook(0xa4d84, written)
        m.hook(0xa4400, lambda: m.files.append(['close', m.reg(0)]) or 0)
        # Objects the trampolines read.
        m.write(MESSAGE + 0x1c, 0); m.write(MESSAGE + 0x28, 2)
        m.write(UI + 0x1c, PLAYER); m.write(PLAYER + 0xca0, HOLDER); m.write(HOLDER + 4, STATE)
        m.cpu.mem_write(UI + 0x6dc, b'\x01'); m.cpu.mem_write(STATE + 0x233, b'\x01\x00')
        m.write(STATE + 0x2768, 1)
        m.write(THIS + 0xc, 0x12345678)
        m.cpu.mem_write(STREAM + 0x2b6, b'\x01\x00\x01\x00')        # +0x2b6 and +0x2b8 set
        m.write(STREAM + 0x2a4, 244505, 100, 300)
        m.write(OWNER, SETTINGS); m.cpu.mem_write(SETTINGS + 0x7e0, b'\x01\x00')
        m.write(STATE, SETTINGS)            # the player's first word, for the tick's disk-flag sample
        m.write(STREAM + 0x400 + 8, 0x48000, 4096); m.write(STREAM + 0x400 + 0x14, 0)   # a type-0 range node
        return m

    def events(self, m):
        raw = bytes(m.cpu.mem_read(self.symbols['diag_log'], LOG_BYTES))
        head, total = struct.unpack_from('<II', raw, 8)
        ring = [struct.unpack_from('<4I', raw, 16 + 16 * i) for i in range(diag.RING)]
        return (ring[head:] + ring[:head] if total >= diag.RING else ring[:head]), total

    def step(self, image, site, flags, registers):
        """Run from one hooked site to the following native instruction."""
        m = self.machine(image)
        for i in range(13): m.cpu.reg_write(REG[i], registers.get(i, 0xabc00000 + i))
        m.cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
        m.cpu.reg_write(arm.UC_ARM_REG_LR, 0x00012340)
        m.cpu.reg_write(arm.UC_ARM_REG_CPSR, (m.cpu.reg_read(arm.UC_ARM_REG_CPSR) & ~FLAGS) | flags)
        m.cpu.mem_write(STACK - 0x100, b'\x5a' * 0x100)
        m.cpu.emu_start(site, site + 4, count=20000)
        self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_PC), site + 4)
        sp = m.cpu.reg_read(arm.UC_ARM_REG_SP)
        state = ([m.cpu.reg_read(REG[i]) for i in range(13)], sp, m.cpu.reg_read(arm.UC_ARM_REG_LR),
                 m.cpu.reg_read(arm.UC_ARM_REG_CPSR) & FLAGS, bytes(m.cpu.mem_read(sp, STACK - sp)))
        return m, state

    def test_every_hook_is_invisible_to_native_code_and_records_its_event(self):
        cases = {  # site: (registers, events recorded after a first engine state report)
            0xa05c8: ({7: MESSAGE}, [(1, 0, 2)]),
            0x1eeb80: ({4: UI}, [(2, 0x000101, 0)]),
            0x1eebfc: ({4: UI}, [(3, 0, 0), (20, 0, 0)]),           # tick, then the first disk-flag sample
            0x121004: ({0: 12, 2: 0x154000}, []),
            0x94e6c: ({0: 6, 1: 0}, [(21, 6 << 24 | 0x12340 >> 2, 0)]),
            0x94d80: ({0: 6, 1: 500}, [(21, 1 << 31 | 6 << 24 | 0x12340 >> 2, 500)]),
            0xfc4fc: ({0: THIS, 1: 2752512, 2: 2096640, 3: 0}, [(22, 2752512, 2096640)]),
            0x95f50: ({0: THIS, 1: STREAM + 0x400}, [(23, 4096, 0x48000)]),
            0xa13e8: ({}, [(4, 0, 0)]),
            0xa15e0: ({6: THIS}, [(5, 0, 0)]),
            0xd1a14: ({0: 0}, [(6, 0, 0)]),
            0xd1ac4: ({0: 214157, 1: 214146}, [(7, 214157, 214146)]),
            0xd1b58: ({4: STREAM, 6: OWNER}, [(13, 0x01010001, 244505), (14, 100, 300)]),
            0xac148: ({}, [(8, 0, 214146)]),                    # last mapped state and position
            0xac4c4: ({0: STATE, 1: 0x14}, [(10, 0x14, 1)]),
            0xac6f4: ({1: 0x10203040, 2: 0x20}, [(11, 0x10203040, 0x20)]),
            0xeb610: ({1: 0x10203040, 2: 0}, [(12, 0x10203040, 0)]),
            # Read-ahead stages note a value and record nothing by themselves.
            0xa1494: ({0: 1}, []), 0xa14b8: ({1: 1, 5: 7}, []), 0xa14c8: ({0: 0}, []),
            0xa14f0: ({0: 0x11223344}, []), 0xa1520: ({0: 1}, []), 0xa1534: ({0: 1}, []),
            0xa1548: ({0: 0x46494c45, 1: 0x46494c45}, []), 0xa155c: ({0: 0}, []), 0xa1580: ({0: 0}, []),
            0xa1594: ({0: 0x18}, []), 0xa15a4: ({0: 1}, []), 0xa15c8: ({0: 0}, []),
        }
        wrapped = {0x225594, 0x120ee0}                          # whole-call wrappers, tested separately
        self.assertEqual(set(cases) | wrapped, set(diag.SITES))
        for site, (registers, _) in cases.items():
            for flags in (0, 0xf0000000, 0x60000000, 0x90000000):
                with self.subTest(site=hex(site), flags=hex(flags)):
                    _, old = self.step(self.plain, site, flags, registers)
                    _, new = self.step(self.image, site, flags, registers)
                    self.assertEqual(new, old)
        # Events: open the window with an engine state report, then visit each site.
        m = self.machine(self.image)
        expected = []
        for index, (site, (registers, events)) in enumerate(cases.items()):
            for i in range(13): m.cpu.reg_write(REG[i], registers.get(i, 0))
            m.cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
            m.cpu.reg_write(arm.UC_ARM_REG_LR, 0x12340)
            m.clock[0] += 1000
            m.cpu.emu_start(site, site + 4, count=20000)
            expected += [(1001000 + 1000 * index, *event) for event in events]
        recorded, total = self.events(m)
        self.assertEqual(recorded, expected)
        self.assertEqual(total, 18)
        event, drop = self.symbols['diag_range'], self.symbols['diag_range_drop']
        for kind in (1, 2, 3): m.call(event, THIS, 0, 4096, kind)      # views and other kinds are not kept
        m.call(drop, 0, STREAM + 0x400); m.call(drop, THIS, 0)
        m.write(STREAM + 0x400 + 0x14, 1); m.call(drop, THIS, STREAM + 0x400)
        self.assertEqual(self.events(m)[1], 18)

    def test_read_ahead_outcome_is_kept_when_it_changes_and_slow_passes_are_kept(self):
        m = self.machine(self.image)
        def visit(site, registers=None):
            for i in range(13): m.cpu.reg_write(REG[i], (registers or {}).get(i, 0))
            m.cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
            m.cpu.emu_start(site, site + 4, count=20000)
        def run_pass(stages, took=1000):
            visit(0xa13e8)
            for site, registers in stages: visit(site, registers)
            m.clock[0] += took
            visit(0xa15e0, {6: THIS})
        kept = lambda: [e[1:] for e in self.events(m)[0]]
        run_pass([])                                            # guard returned early: nothing new
        self.assertEqual(kept(), [])
        disabled = [(0xa1494, {0: 0})]
        run_pass(disabled); run_pass(disabled)
        self.assertEqual(kept(), [(15, 1, 0)])                  # kept once
        run_pass([(0xa1494, {0: 1}), (0xa14b8, {1: 0, 5: 7})])
        self.assertEqual(kept()[-1], (15, 2 | 0x100 << 16, 0))  # 0xbbb84 result folded into the value
        full = [(0xa1494, {0: 1}), (0xa14b8, {1: 1, 5: 7}), (0xa14c8, {0: 0}),
                (0xa14f0, {0: 0x11223344}), (0xa1520, {0: 1}),   # first next track already cached
                (0xa14f0, {0: 0x11223384}), (0xa1520, {0: 0}), (0xa1534, {0: 1}),
                (0xa1548, {0: 0x46494c45, 1: 0x46494c45}), (0xa155c, {0: 0}), (0xa1580, {0: 0}),
                (0xa1594, {0: 0x18}), (0xa15a4, {0: 1}), (0xa15c8, {0: 0xffffffce})]
        run_pass(full, took=250000)
        self.assertEqual(kept()[-2:], [(15, 12 | 1 << 8 | 0xffce << 16, 0x11223344), (16, 250000, 12)])
        run_pass(full, took=20000)                              # same outcome, not slow
        self.assertEqual(len(kept()), 4)
        run_pass(full, took=20001)
        self.assertEqual(kept()[-1], (16, 20001, 12))
        self.assertIn('read-ahead request 0x87cec with value 0xffce, 1 already cached', diag.render(self.events(m)[0]))

    def test_file_wrappers_pass_arguments_and_results_through_and_keep_slow_reads(self):
        seen = {}
        def machine(image):
            m = self.machine(image)
            def opened():
                seen['open'] = [m.reg(i) for i in range(4)]
                sp = m.cpu.reg_read(arm.UC_ARM_REG_SP)          # undo the native entry's ten-word push
                m.cpu.reg_write(arm.UC_ARM_REG_SP, sp + 40)
                return seen.get('result', 5)
            def read():                                         # the native read: count stored through r3, status returned
                seen['read'] = [m.reg(i) for i in range(4)] + [m.cpu.reg_read(REG[12])]
                m.clock[0] += seen['takes']
                status = seen.get('status', 0)
                m.write(m.reg(3), min(m.reg(1), seen.get('got', 0 if status else m.reg(1))))
                return status
            m.hook(0x120ee4, opened); m.hook(0x225598, read)
            m.cpu.mem_write(MESSAGE, b'iPod_Control\\Music\\F36\\ABCD.m4a\0')
            # The emulated timer register reads the same clock the native call returns.
            m.cpu.mem_map(0x60005000, 0x1000)
            from unicorn import UC_HOOK_MEM_READ
            m.cpu.hook_add(UC_HOOK_MEM_READ, lambda cpu, access, address, size, value, user:
                           cpu.mem_write(0x60005010, struct.pack('<I', m.clock[0] & 0xffffffff)),
                           begin=0x60005010, end=0x60005013)
            return m
        for image in (self.plain, self.image):
            m = machine(image)
            self.assertEqual(m.call(0x120ee0, 0, MESSAGE, 2, 0x400), 5)
            self.assertEqual(seen['open'], [0, MESSAGE, 2, 0x400])
            seen['takes'], seen['status'] = 1999, 0xfffffff9
            self.assertEqual(m.call(0x225594, 5, 0x1e000, 0x100b0000, 0x100b0010), 0xfffffff9)
            self.assertEqual(seen['read'], [5, 0x1e000, 0x100b0000, 0x100b0010, 0x100b0010])
            del seen['status']
        events = lambda: [e[1:] for e in self.events(m)[0]]
        self.assertEqual(events(), [(17, 31 << 24 | 5, int.from_bytes(b'ABCD', 'big'))])
        self.assertEqual(diag.open_name(events()[0][2]), 'ABCD')
        def seek(descriptor, offset, mode):
            m.cpu.reg_write(arm.UC_ARM_REG_SP, STACK - 64)
            m.write(STACK - 64, mode)
            for i, value in enumerate((descriptor, 0, offset, 0)): m.cpu.reg_write(REG[i], value)
            m.cpu.emu_start(0x121004, 0x121008, count=20000)
            self.assertEqual(m.cpu.reg_read(REG[12]), (descriptor + 0x27) & 0xffffffff)   # displaced instruction ran
        def read(descriptor, size, takes):
            seen['takes'] = takes
            m.call(0x225594, descriptor, size, 0x100b0000, 0x100b0010)
        seek(136, 0x154000, 1)                                  # descriptors are multiples of four
        read(136, 0x1e000, 600000)                              # slow: always kept
        read(136, 0x400, 14999)                                 # under 15 ms away from a track change
        read(136, 0x1e000, 15000)
        read(1024 + 40, 0x800000, 5000000)                      # slot wraps, fields are capped
        got = events()[1:]
        self.assertEqual([e[0] for e in got], [18, 19, 18, 19, 18, 19])
        slot = 136 >> 2
        self.assertEqual(got[0][1:], (0x154000, slot << 25 | 1 << 23 | (600000 >> 10) << 13 | 0x1e000 >> 7))
        self.assertEqual(got[1][1], 0)                          # first read after the seek
        self.assertEqual(got[2][1:], (0x154000, slot << 25 | 1 << 23 | (15000 >> 10) << 13 | 0x1e000 >> 7))
        self.assertEqual(got[3][1], 0x1e000 + 0x400)            # bytes already read since that seek
        self.assertEqual(got[4][1:], (0, ((1024 + 40) >> 2 & 127) << 25 | 1023 << 13 | 8191))   # never opened or seeked here
        self.assertEqual(len({e[2] for e in got[1::2]}), 1)     # one caller address throughout
        m.call(self.symbols['diag_event'], 1, 0, 0)             # a state report opens the window
        read(136, 0x8000, 1999); read(136, 0x8000, 2000)
        self.assertEqual(len(events()), 1 + 6 + 1 + 2)          # the 2 ms read is kept, the shorter one is not
        self.assertIn('descriptor slot 34, 599 ms for 122880 bytes, last seek to 1392640 (from the end)', diag.render(self.events(m)[0]))
        self.assertIn("descriptor 5, path of 31 characters ending 'ABCD'", diag.render(self.events(m)[0]))
        # A failed open returns a negative code. It is recorded, but must not reset the slot that code maps to.
        failed = 0xfffffff8
        seek(4 * (failed >> 2 & 127), 0x222000, 1)              # a live descriptor in the same slot
        seen['result'] = failed
        self.assertEqual(m.call(0x120ee0, 0, MESSAGE, 2, 0x400), failed)
        read(4 * (failed >> 2 & 127), 0x1e000, 700000)
        self.assertEqual(events()[-3][0], 17)                   # the failed open itself
        self.assertEqual(events()[-2][:2], (18, 0x222000))      # the live descriptor's last seek is still known
        # An absolute seek (native mode -1) and no seek since the open are told apart from log version 4.
        read(5, 0x1e000, 700000)                                # descriptor 5 was opened above and never seeked
        seek(5, 0x30000, 0xffffffff); read(5, 0x1e000, 700000)
        seek(5, 0x100, 0); read(5, 0x1e000, 700000)
        modes = [e[2] >> 23 & 3 for e in events() if e[0] == 18][-3:]
        self.assertEqual(modes, [2, 3, 0])
        self.assertEqual([diag.seek_mode(mode << 23) for mode in modes], ['none since the open', 'absolute', 'from the current position'])
        # The position counts bytes read, not bytes asked for: a short read near the end of a file and a
        # failed read are kept with what they moved, and the next read's position follows from that.
        seek(5, 0x1000, 0xffffffff)
        seen['got'] = 0x300; read(5, 0x1e000, 700000); del seen['got']
        seen['status'] = 0xfffffff9; read(5, 0x1e000, 700000); del seen['status']
        read(5, 0x1e000, 700000)
        # A read that returns an error after storing a count has still moved the file position by it.
        seen['status'], seen['got'] = 2, 0x1000; read(5, 0x1e000, 700000); del seen['status'], seen['got']
        read(5, 0x1e000, 700000)
        last = [e for e in events() if e[0] in (18, 19)][-10:]
        self.assertEqual([(a, b & 8191) for code, a, b in last[0::2]],
                         [(0x1000, 0x300 >> 7), (0x1000, 0), (0x1000, 0x1e000 >> 7), (0x1000, 0x1000 >> 7), (0x1000, 0x1e000 >> 7)])
        self.assertEqual([a for code, a, b in last[1::2]], [0, 0x300, 0x300, 0x300 + 0x1e000, 0x300 + 0x1e000 + 0x1000])
        self.assertEqual(diag.seek_mode(3 << 23, 3), 'absolute, or none since the open')      # d05 to d11 wrote 3 for both

    def test_power_messages_are_kept_for_the_loader_and_decoder_clients_or_around_a_change(self):
        m = self.machine(self.image)
        power = self.symbols['diag_power']
        m.call(power, 3, 1, 0x94000); m.call(power, 1 << 31 | 9, 250, 0x94000)
        self.assertEqual(self.events(m)[1], 0)
        m.call(power, 6, 0, 0xe1e18); m.call(power, 1 << 31 | 6, 500, 0xe1e24); m.call(power, 5, 0, 0xaca94)
        m.call(self.symbols['diag_event'], 1, 0, 0)
        m.call(power, 3, 1, 0x94000)
        got = [e[1:] for e in self.events(m)[0]]
        self.assertEqual(got, [(21, 6 << 24 | 0xe1e18 >> 2, 0), (21, 1 << 31 | 6 << 24 | 0xe1e24 >> 2, 500),
                               (21, 5 << 24 | 0xaca94 >> 2, 0), (1, 0, 0), (21, 3 << 24 | 0x94000 >> 2, 1)])
        self.assertIn('timer client 6 value 500, caller 0xe1e24', diag.render(self.events(m)[0]))
        # A vote cast from extension code keeps its whole return address, and the highest client fits.
        hold = self.symbols['ipod55g_handover_hold'] + 0x130
        self.assertGreater(hold, 0x400000)
        m.call(power, 6, 0, hold); m.call(power, 1 << 31 | 44, 5000, hold + 0x50)
        last = [e[1:] for e in self.events(m)[0]][-2:]
        self.assertEqual([diag.power(a) for _, a, _ in last], [(0, 6, hold), (1, 44, hold + 0x50)])
        self.assertIn(f'timer client 44 value 5000, caller {hold + 0x50:#x}', diag.render(self.events(m)[0]))
        # A version 2 log, as d05 to d09 wrote it, still decodes with its narrower field.
        self.assertEqual(diag.power(1 << 31 | 6 << 20 | 0xe1e24 >> 2, 2), (1, 6, 0xe1e24))
        self.assertIn('timer client 6 value 500, caller 0xe1e24', diag.render([(0, 21, 1 << 31 | 6 << 20 | 0xe1e24 >> 2, 500)], 2))

    def test_disk_flag_is_kept_only_when_it_changes(self):
        m = self.machine(self.image)
        disk = self.symbols['diag_disk']
        for value in (0, 0, 1, 1, 1, 0):
            m.call(disk, value)
        self.assertEqual([e[1:] for e in self.events(m)[0]], [(20, 0, 0), (20, 1, 0), (20, 0, 0)])

    def test_frequent_events_are_kept_only_near_a_track_boundary_or_after_a_state_report(self):
        m = self.machine(self.image)
        event = self.symbols['diag_event']
        count = lambda: self.events(m)[1]
        m.call(event, 7, 200000, 100000)                        # mid-track
        for code in (3, 4, 5, 6, 13, 14):
            m.call(event, code, 1, 2)
        m.call(event, 1, 2, 100000)                             # position report
        self.assertEqual(count(), 0)
        for code in (8, 2, 10, 11, 12):                         # always recorded
            m.call(event, code, 5, 0)
        m.call(event, 1, 1, 0); m.call(event, 1, 4, 7)          # other engine message types
        self.assertEqual(count(), 7)
        m.call(event, 7, 200000, 197001); m.call(event, 3, 0, 0); m.call(event, 1, 2, 197500)
        self.assertEqual(count(), 10)                           # under three seconds from the end
        m.call(event, 7, 200000, 197000); m.call(event, 3, 0, 0)
        self.assertEqual(count(), 10)
        m.call(event, 7, 200000, 1499)
        self.assertEqual(count(), 11)                           # first 1.5 seconds
        m.call(event, 7, 200000, 1500); m.call(event, 7, 1000, 200000); m.call(event, 3, 0, 0)
        self.assertEqual(count(), 11)                           # past the threshold is not near it
        m.call(event, 1, 0, 0)                                  # state report: playing
        m.clock[0] += 2999999; m.call(event, 3, 0, 0)
        self.assertEqual(count(), 13)
        m.clock[0] += 1; m.call(event, 3, 0, 0)
        self.assertEqual(count(), 13)
        m.call(event, 7, 200000, 199000)
        m.call(event, 1, 0, 1)                                  # paused near the end
        m.clock[0] += 3000000; m.call(event, 3, 0, 0); m.call(event, 4, 0, 0)
        self.assertEqual(count(), 15)                           # ticks while paused are not kept
        m.call(event, 8, 0, 0)
        self.assertEqual(self.events(m)[0][-1][1:], (8, 1, 199000))

    def test_ring_wraps_and_the_reader_returns_events_oldest_first(self):
        m = self.machine(self.image)
        for i in range(diag.RING + 300):
            m.clock[0] = 5000 + i
            m.call(self.symbols['diag_event'], 8, 0, 0)
        recorded, total = self.events(m)
        self.assertEqual((total, len(recorded)), (diag.RING + 300, diag.RING))
        self.assertEqual([e[0] for e in recorded], [5000 + i for i in range(300, diag.RING + 300)])

    def test_log_is_written_once_three_seconds_into_a_pause_through_native_file_calls(self):
        m = self.machine(self.image)
        event, flush = self.symbols['diag_event'], self.symbols['diag_flush']
        m.call(flush)
        self.assertEqual(m.files, [])                           # nothing recorded yet
        m.call(event, 1, 0, 0); m.call(event, 8, 0, 0)
        m.clock[0] += 10000000; m.call(flush)
        self.assertEqual(m.files, [])                           # never while the engine plays
        m.call(event, 1, 0, 1); m.clock[0] += 50000; m.call(event, 2, 0, 0)
        m.clock[0] += 120000; m.call(event, 8, 0, 0)
        m.clock[0] += 2800000; m.call(flush)
        self.assertEqual(m.files, [])                           # 2.97 s after the pause
        m.clock[0] += 30000; m.call(flush)
        self.assertEqual([f[0] for f in m.files], ['open', 'write', 'close'])
        self.assertEqual(m.files[0][1:], [0, b'iPod_Control\\handover.log', 0x64617461, 2])
        self.assertEqual((m.files[1][1], len(m.files[1][2]), m.files[1][3], m.files[2][1]), (0x77, LOG_BYTES, 1, 0x77))
        parsed = diag.parse(m.files[1][2])
        self.assertEqual((diag.version(m.files[1][2]), diag.VERSION), (4, 4))
        self.assertEqual([e[1:] for e in parsed], [(1, 0, 0), (8, 0, 0), (1, 0, 1), (2, 0, 0), (8, 0, 0)])
        self.assertEqual(parsed[4][0] - parsed[2][0], 170000)
        self.assertIn('170.0 ms after engine message', diag.render(parsed))
        m.clock[0] += 10000000; m.call(flush)
        self.assertEqual(len(m.files), 3)                       # no new events, no second write
        m.call(event, 8, 0, 0); m.call(flush)
        self.assertEqual(len(m.files), 6)
        self.assertEqual(diag.parse(m.files[4][2])[-2][1:], (9, 0, 0))   # receipt of the first write
        m.call(flush)
        self.assertEqual(len(m.files), 6)                       # its own receipt does not force another
        # An event another task records while the file is being written is not in that file. It is not
        # counted as written, so the next tick writes again.
        m.call(event, 8, 0, 0)
        native_write = m.hooks[0xa4d84]
        def write_while_another_task_records():
            status = native_write()
            head, total = struct.unpack('<II', m.cpu.mem_read(self.symbols['diag_log'] + 8, 8))
            m.cpu.mem_write(self.symbols['diag_log'] + 16 + 16 * head, struct.pack('<4I', m.clock[0], 21, 6 << 24, 500))
            m.cpu.mem_write(self.symbols['diag_log'] + 8, struct.pack('<II', (head + 1) % diag.RING, total + 1))
            return status
        m.hook(0xa4d84, write_while_another_task_records)
        m.call(flush)
        self.assertEqual(len(m.files), 9)
        self.assertNotIn((21, 6 << 24, 500), [e[1:] for e in diag.parse(m.files[7][2])])
        m.hook(0xa4d84, native_write)
        m.call(flush)
        self.assertEqual(len(m.files), 12)                      # written again without any further event
        self.assertIn((21, 6 << 24, 500), [e[1:] for e in diag.parse(m.files[10][2])])
        m.call(flush)
        self.assertEqual(len(m.files), 12)

    def test_the_flushs_own_open_through_the_hooked_native_open_does_not_cause_another_write(self):
        """0xa449c runs natively here, so the log's own open reaches the wrapped 0x120ee0 and is recorded."""
        m = self.machine(self.image)
        del m.hooks[0xa449c]
        opens = []
        def native_open_body():                                 # 0x120ee0's body, after the recorder's wrapper
            opens.append(bytes(m.cpu.mem_read(m.reg(1), 26)))
            sp = m.cpu.reg_read(arm.UC_ARM_REG_SP)              # undo the native entry's ten-word push
            m.cpu.reg_write(arm.UC_ARM_REG_SP, sp + 40)
            return getattr(m, 'descriptor', 0x77)
        m.hook(0x120ee4, native_open_body)
        event, flush = self.symbols['diag_event'], self.symbols['diag_flush']
        m.call(event, 1, 0, 1); m.call(event, 8, 0, 0)
        m.clock[0] += 3000000
        totals = []
        for _ in range(6):                                      # six 500 ms ticks of a pause
            m.clock[0] += 500000; m.call(flush)
            totals.append((len([f for f in m.files if f[0] == 'write']), self.events(m)[1]))
        self.assertEqual(totals, [(1, 4)] * 6)                  # one write; the open and the receipt are its own
        self.assertEqual([e[1] for e in self.events(m)[0]], [1, 8, 17, 9])
        self.assertEqual(len(opens), 1)
        self.assertIn(17, [e[1] for e in diag.parse(m.files[0][2])])    # the file holds its own open
        m.call(event, 8, 0, 0)                                  # something new: one more write, then quiet again
        for _ in range(3):
            m.clock[0] += 500000; m.call(flush)
        self.assertEqual((len([f for f in m.files if f[0] == 'write']), self.events(m)[1]), (2, 7))
        # A failed open is recorded and not retried on every tick either.
        m.descriptor = 0xffffffce
        m.call(event, 8, 0, 0)
        for _ in range(3):
            m.clock[0] += 500000; m.call(flush)
        self.assertEqual((len([f for f in m.files if f[0] == 'write']), len(opens)), (2, 3))

    def test_reader_still_accepts_the_first_log_version(self):
        old = struct.pack('<4I', 0x31564f48, 1, 2, 2) + struct.pack('<8I', 10, 1, 0, 2, 20, 8, 0, 5) + bytes(510 * 16)
        self.assertEqual(diag.parse(old), [(10, 1, 0, 2), (20, 8, 0, 5)])
        for bad in (old[:-1], b'XXXX' + old[4:], old[:4] + struct.pack('<I', 3) + old[8:], b'', old[:15]):
            with self.assertRaises(ValueError): diag.parse(bad)
        # An event code this reader does not know is printed by number, not a crash.
        self.assertIn(' 99 ', diag.render([(10, 99, 1, 2), (20, 8, 0, 5)]))

    def test_failed_open_writes_nothing_and_closes_nothing(self):
        m = self.machine(self.image)
        m.open_fails = True
        m.call(self.symbols['diag_event'], 1, 0, 2)
        m.clock[0] += 6000000; m.call(self.symbols['diag_flush'])
        self.assertEqual([f[0] for f in m.files], ['open'])
        self.assertEqual(self.events(m)[0][-1][1:], (9, 0xffffffce, 0xffffffff))

    def test_diagnostic_build_edits_no_native_word_a_release_leaves_alone_except_its_sites(self):
        self.assertNotIn('diag_event', self.plain_symbols)
        stock = self.stock.osos
        def edited(image): return {at for at in range(0, 0x7358c0, 4) if stock[at:at+4] != image[at:at+4]}
        release = edited(self.plain)
        self.assertFalse(release & set(diag.SITES))
        self.assertEqual(edited(self.image), release | set(diag.SITES))
        for site, (original, name) in diag.SITES.items():
            self.assertEqual(struct.unpack_from('<I', stock, site)[0], original)
            self.assertEqual(struct.unpack_from('<I', self.image, site)[0], diag.branch(site, self.symbols[name]))

    def test_larger_extension_keeps_the_native_heap_and_reports_its_loaded_extent(self):
        from verify_layout_native import Machine as Arena
        old, new = Arena(self.stock.osos), Arena(self.image)
        self.assertEqual(old.arena(), new.arena())
        self.assertEqual(new.probes, [(0x4000000, struct.unpack_from('<I', self.image, 0xe8)[0] - 4)])
        end = self.symbols['__extension_end']
        self.assertLessEqual(self.symbols['diag_log'] - 0x10000000 + LOG_BYTES, end)
        self.assertEqual(bytes(self.image[self.symbols['diag_log'] - 0x10000000:][:LOG_BYTES]), bytes(LOG_BYTES))

    def test_release_validator_rejects_a_diagnostic_image(self):
        self.assertEqual(audit_about_version(self.stock.osos, self.plain, required=True)['revision'], about_version.REVISION)
        with self.assertRaisesRegex(AssertionError, 'About revision string contract'):
            audit_about_version(self.stock.osos, self.image, required=True)
        audit(self.stock, repack(self.stock, self.plain), self.plain_elf, self.plain_symbols)
        with self.assertRaises(AssertionError):
            audit(self.stock, repack(self.stock, self.image), self.elf, self.symbols)

    def test_installer_rejects_changed_sites_and_bad_trampolines(self):
        plain = bytearray(self.plain)
        for site in diag.SITES:
            image = bytearray(plain); image[site] ^= 1
            with self.subTest(site=hex(site)), self.assertRaises(ValueError):
                diag.apply(image, self.symbols)
            self.assertEqual(image[:site] + image[site + 1:], plain[:site] + plain[site + 1:])
        name = next(iter(diag.SITES.values()))[1]
        for target in (0, 0x7358c1, len(self.image)):
            with self.assertRaises(ValueError):
                diag.apply(bytearray(plain), {**self.symbols, name: target})


if __name__ == '__main__': unittest.main(verbosity=2)
