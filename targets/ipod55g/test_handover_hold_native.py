"""r22/r24/r25 disk hold: the hold check executed as ARM with its native calls supplied.

Shows when the check casts the power vote and that native 0x91054 still runs
first with the same arguments, and runs the native power task's own code on
the two messages to show what a vote does there. It does not show that the
disk stays powered until the next track starts; the sixth device log does.
The r25 tests of a cached start run the native node lookups on node lists
laid out as the cache keeps them; they do not show a start on the device.
"""
import struct
import tempfile
import unittest
from pathlib import Path

from unicorn import arm_const as arm
from build import compose
from image import load_stock
from research_actions import Machine, REG, STACK
import handover_hold

PLAYER, SETTINGS, CURRENT, TRACK, NEXT, NEXT_TRACK, ENTRY, QUEUE = (
    0x10050000, 0x10054000, 0x10055000, 0x10055100, 0x10055200, 0x10055300, 0x10057000, 0x10058000)
LOCK = 0x1081e070
VOTE = [('state', 6, 0), ('timer', 6, 5000)]


class HandoverHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(prefix='ipod55g-handover-hold-')
        stock = load_stock(Path('iPod_25.1.3.ipsw'))
        cls.stock = stock.osos
        cls.image, cls.symbols, _ = compose(stock, Path(cls.directory.name))

    @classmethod
    def tearDownClass(cls): cls.directory.cleanup()

    def machine(self, *, entry=ENTRY, complete=0, has_next=True, playing=1, length=200000, track_id=111):
        m = Machine(self.image)
        m.calls = []
        m.state = dict(entry=entry, complete=complete, has_next=has_next)
        m.write(PLAYER, SETTINGS); m.write(PLAYER + 0x2768, playing); m.write(PLAYER + 0x29a0, length)
        m.write(PLAYER + 0x2a4, CURRENT); m.write(CURRENT + 0x10, 5); m.write(CURRENT + 0x20, TRACK); m.write(TRACK + 0x18, track_id)
        m.write(NEXT + 0x10, 6); m.write(NEXT + 0x20, NEXT_TRACK); m.write(NEXT_TRACK + 0x18, 222)
        # The entry's node list: one range at byte 0 with nothing loaded yet, as a new read-ahead leaves it.
        m.write(ENTRY + 0x2c, ENTRY + 0x300); m.write(ENTRY + 0x300, 0, 0, 0x80000, 0, 0, 0, 0)
        note = lambda *item: m.calls.append(item)
        m.hook(0x91054, lambda: note('native check', m.reg(0), m.reg(1)))
        m.hook(0x196418, lambda: QUEUE)
        m.hook(0x1968c0, lambda: note('next', m.reg(0), m.reg(1), m.reg(2)) or (NEXT if m.state['has_next'] else 0))
        m.hook(0x99ca4, lambda: note('entry', m.reg(0), m.reg(1), m.reg(2)) or m.state['entry'])
        m.hook(0x904d4, lambda: note('complete?', m.reg(0)) or m.state['complete'])
        m.hook(0xc9a84, lambda: note('lock', m.reg(0)))
        m.hook(0xc9b58, lambda: note('unlock', m.reg(0)))
        m.hook(0x94e6c, lambda: note('state', m.reg(0), m.reg(1)))
        m.hook(0x94d80, lambda: note('timer', m.reg(0), m.reg(1)))
        return m

    def check(self, m, position):
        """Call the hook as the native site does; return what followed the native check."""
        m.calls.clear()
        m.call(self.symbols['ipod55g_handover_hold_hook'], PLAYER, position)
        self.assertEqual(m.calls[0], ('native check', PLAYER, position))       # first, same arguments
        self.assertEqual([c[0] for c in m.calls].count('native check'), 1)
        return m.calls[1:]

    FULL = [('next', QUEUE, 5, 0), ('entry', SETTINGS, 222, 0), ('lock', LOCK), ('complete?', ENTRY), ('unlock', LOCK), *VOTE]

    def once(self):
        """r22 and r23 packages decide once per track and keep the track's id; r24 keeps no state."""
        return 'ipod55g_handover_held' in self.symbols

    def again(self, expected):
        """What a later check of the same track end does."""
        return [] if self.once() else expected

    def start_aware(self):
        """r25 also casts no vote when the cache holds what a start reads; the r24 routine is 76 words."""
        return not self.once() and self.symbols['ipod55g_handover_hold_hook'] - self.symbols['ipod55g_handover_hold'] != 4 * 76

    NODES, BLOCK = ENTRY + 0x400, 0x1005a000
    QUIET = FULL[:-2]

    def cached(self, size, first_bytes, *nodes, position=199000):
        """What the check does for a next entry with these nodes: (offset, length, loaded, type)."""
        m = self.machine(entry=ENTRY, complete=0)
        m.write(ENTRY + 0x28, size); m.write(ENTRY + 0x2c, 0)
        m.cpu.mem_write(self.BLOCK + 0x10, first_bytes)
        previous = ENTRY + 0x2c
        for i, (offset, length, loaded, kind) in enumerate(nodes):
            node = self.NODES + 0x20 * i
            block = self.BLOCK if offset == 0 else self.BLOCK + 0x1000 * (i + 1)     # only byte 0's block is read
            m.write(previous, node); m.write(node, 0, block if loaded else 0, length, offset, loaded, kind, 0)
            previous = node
        return self.check(m, position)

    @staticmethod
    def mp4_start(moov=2728144, ftyp=28):
        return struct.pack('>I4s', ftyp, b'ftyp') + bytes(ftyp - 8) + struct.pack('>I4s', moov, b'moov')

    @staticmethod
    def id3_start(audio=4215570):
        n = audio - 10
        return b'ID3\x03\x00\x00' + bytes([n >> 21 & 127, n >> 14 & 127, n >> 7 & 127, n & 127])

    def test_no_vote_when_the_head_and_the_audio_start_of_an_mp4_are_loaded(self):
        if not self.start_aware(): self.skipTest('r22 to r24 vote unless the whole file is loaded')
        size, audio = 11000000, 28 + 2728144
        window = (audio - 0x10000) & ~0xfff
        head = (0, 0x48000, 0x48000, 0)
        # r23's head and a window of four blocks, both loaded.
        self.assertEqual(self.cached(size, self.mp4_start(), head, (window, 4 * 524160, 4 * 524160, 0)), self.QUIET)
        # A window still loading counts as far as it is loaded: 512 KiB from the audio offset are enough.
        enough = audio + 0x80000 - window
        self.assertEqual(self.cached(size, self.mp4_start(), head, (window, 4 * 524160, enough, 0)), self.QUIET)
        self.assertEqual(self.cached(size, self.mp4_start(), head, (window, 4 * 524160, enough - 1, 0)), self.FULL)
        # One block of window does not reach that far; the head alone holds no audio.
        self.assertEqual(self.cached(size, self.mp4_start(), head, (window, 524160, 524160, 0)), self.FULL)
        self.assertEqual(self.cached(size, self.mp4_start(), head), self.FULL)
        # The head must be loaded as far as the parser reads.
        self.assertEqual(self.cached(size, self.mp4_start(), (0, 0x48000, 0x3ffff, 0), (window, 4 * 524160, 4 * 524160, 0)), self.FULL)
        self.assertEqual(self.cached(size, self.mp4_start(), (0, 0x48000, 0x40000, 0), (window, 4 * 524160, 4 * 524160, 0)), self.QUIET)
        # An entry that is playing or has played, its head kept as a view and its window still at the audio:
        # the reuse gate takes it, so the track can follow itself from memory. Once the window has slid, or
        # with the head gone, native code will load the file again and the disk is held.
        kept = (0, 0x48000, 0x48000, 1)
        self.assertEqual(self.cached(size, self.mp4_start(), kept, (window, 4 * 524160, 4 * 524160, 0)), self.QUIET)
        self.assertEqual(self.cached(size, self.mp4_start(), kept, (window + 0x80000, 4 * 524160, 4 * 524160, 0)), self.FULL)
        self.assertEqual(self.cached(size, self.mp4_start(), (window, 4 * 524160, 4 * 524160, 0)), self.FULL)
        # Every later check repeats the test, and outside the lead nothing is looked at.
        self.assertEqual(self.cached(size, self.mp4_start(), head, (window, 4 * 524160, 4 * 524160, 0), position=100000), [])

    def test_no_vote_when_a_stock_prefix_reaches_past_the_audio_start(self):
        if not self.start_aware(): self.skipTest('r22 to r24 vote unless the whole file is loaded')
        size, moov = 9000000, 70000                             # little art: the audio starts at 70 KB
        audio = 28 + moov
        for blocks, quiet in ((5, True), (2, True), (1, False)):
            with self.subTest(blocks=blocks):
                prefix = (0, blocks * 524160, blocks * 524160, 0)
                self.assertEqual(self.cached(size, self.mp4_start(moov), prefix), self.QUIET if quiet else self.FULL)
        need = audio + 0x80000
        self.assertEqual(self.cached(size, self.mp4_start(moov), (0, 5 * 524160, need, 0)), self.QUIET)
        self.assertEqual(self.cached(size, self.mp4_start(moov), (0, 5 * 524160, need - 1, 0)), self.FULL)
        # Art-heavy file under a stock prefix: five blocks end inside the art.
        self.assertEqual(self.cached(11000000, self.mp4_start(), (0, 5 * 524160, 5 * 524160, 0)), self.FULL)
        # A short file needs only what it has after the offset.
        self.assertEqual(self.cached(audio + 0x30000, self.mp4_start(moov), (0, audio + 0x30000, audio + 0x30000, 0)), self.QUIET)

    def test_no_vote_when_an_id3_head_and_the_audio_after_the_tag_are_loaded(self):
        if not self.start_aware(): self.skipTest('r22 to r24 vote unless the whole file is loaded')
        size, audio = 12691938, 4215570
        window = (audio - 0x10000) & ~0xfff
        head = (0, 0x40000, 0x40000, 0)
        self.assertEqual(self.cached(size, self.id3_start(audio), head, (window, 3 * 524160, 3 * 524160, 0)), self.QUIET)
        self.assertEqual(self.cached(size, self.id3_start(audio), head), self.FULL)
        self.assertEqual(self.cached(size, self.id3_start(audio), (0, 5 * 524160, 5 * 524160, 0)), self.FULL)     # prefix ends in the tag
        self.assertEqual(self.cached(size, self.id3_start(40000), (0, 2 * 524160, 2 * 524160, 0)), self.QUIET)    # small tag, stock prefix
        # The 32 KiB piece the stream fetches at the offset must be inside the node too.
        self.assertEqual(self.cached(size, self.id3_start(audio), head, (audio & ~0x7fff, 3 * 524160, 3 * 524160, 0)), self.QUIET)
        self.assertEqual(self.cached(size, self.id3_start(audio), head, ((audio & ~0x7fff) + 4, 3 * 524160, 3 * 524160, 0)), self.FULL)

    def test_an_entry_the_start_gate_will_not_reuse_gets_the_vote_even_when_complete(self):
        if not self.start_aware(): self.skipTest('r22 to r24 cast no vote for a complete entry')
        def checked(m):
            return self.check(m, 199000)
        # Complete, with its range at byte 0: native 0x87b94 reuses it and nothing is read from the disk.
        m = self.machine(entry=ENTRY, complete=1)
        self.assertEqual(checked(m), self.QUIET)
        # Complete, but the range has slid (the same track again, or one that played earlier), was replaced
        # by a window, or is gone: the gate fails and native code loads the file from the disk.
        for nodes in ([(2752512, 0x80000, 0x80000, 0)], [(0, 0x48000, 0x48000, 1), (2752512, 0x80000, 0x80000, 0)],
                      [(0, 0x48000, 0x48000, 1)], []):
            with self.subTest(nodes=nodes):
                m = self.machine(entry=ENTRY, complete=1)
                m.write(ENTRY + 0x2c, 0)
                previous = ENTRY + 0x2c
                for i, (offset, length, loaded, kind) in enumerate(nodes):
                    node = self.NODES + 0x20 * i
                    m.write(previous, node); m.write(node, 0, self.BLOCK, length, offset, loaded, kind, 0)
                    previous = node
                self.assertEqual(checked(m), self.FULL)
        # The native gate itself, on the same three shapes.
        from research_actions import Machine as Native
        for nodes, reused in (([(0, 0x80000, 0, 0)], True), ([(2752512, 0x80000, 0x80000, 0)], False),
                              ([(0, 0x48000, 0x48000, 1), (2752512, 0x80000, 0x80000, 0)], False), ([], False)):
            with self.subTest(gate=nodes):
                m = Native(self.stock)
                m.write(ENTRY + 0x2c, 0); m.write(ENTRY + 0x34, 3)
                previous = ENTRY + 0x2c
                for i, (offset, length, loaded, kind) in enumerate(nodes):
                    node = self.NODES + 0x20 * i
                    m.write(previous, node); m.write(node, 0, self.BLOCK, length, offset, loaded, kind, 0)
                    previous = node
                m.hook(0xc9a84, lambda: 0); m.hook(0xc9b58, lambda: 0); m.hook(0xffe34, lambda: ENTRY)
                out = 0x10059000
                self.assertEqual(m.call(0x87b94, SETTINGS, 222, out), 0 if reused else 0xffffffd5)
                self.assertEqual((m.read(ENTRY + 0x34), m.read(out)), (4, ENTRY) if reused else (3, 0))

    def gate_nodes(self, m, first_bytes, *nodes):
        m.write(ENTRY + 0x28, 11000000); m.write(ENTRY + 0x2c, 0)
        m.cpu.mem_write(self.BLOCK + 0x10, first_bytes)
        previous, made = ENTRY + 0x2c, []
        for i, (offset, length, loaded, kind, *parent) in enumerate(nodes):
            node = self.NODES + 0x20 * i
            m.write(previous, node)
            m.write(node, 0, (self.BLOCK if offset == 0 else self.BLOCK + 0x1000 * (i + 1)) if loaded else 0, length, offset, loaded, kind,
                    parent[0] if parent else 0)
            previous = node; made.append(node)
        return made

    def test_reuse_gate_takes_a_kept_head_only_while_a_start_would_come_from_memory(self):
        if not self.start_aware(): self.skipTest('r22 to r24 leave the start gate native')
        from research_actions import Machine as Native
        audio = 28 + 2728144
        window = (audio - 0x10000) & ~0xfff
        head, kept, blocks = (0, 0x48000, 0x48000, 0), (0, 0x48000, 0x48000, 1), (window, 4 * 524160, 4 * 524160, 0)
        cases = (
            ('new entry, one range at byte 0', self.mp4_start(), [(0, 0x80000, 0, 0)], 0, 0),
            ('new entry, head and window', self.mp4_start(), [head, blocks], 0, 0),
            ('playing: kept head, window at the audio', self.mp4_start(), [kept, blocks], 0, None),
            ('kept ID3 head, window at the audio', self.id3_start(audio), [(0, 0x40000, 0x40000, 1), blocks], 0, None),
            ('kept head, window slid past the audio', self.mp4_start(), [kept, (window + 0x80000, 4 * 524160, 4 * 524160, 0)], None, None),
            ('kept head, window still loading short of what a start needs', self.mp4_start(), [kept, (window, 4 * 524160, 0x40000, 0)], None, None),
            ('kept head with no block', self.mp4_start(), [(0, 0x48000, 0, 1), blocks], None, None),
            ('head gone, window only', self.mp4_start(), [blocks], None, None),
            ('stock after its first slide: range first, kept moov second', self.mp4_start(),
             [(6 * 524160, 6 * 524160, 6 * 524160, 0), (0, 6 * 524160, 6 * 524160, 1)], None, None),
            ('a view that still belongs to a range', self.mp4_start(), [(0, 0x48000, 0x48000, 1, 0x12345678), blocks], None, None),
            ('nothing recognizable in the head', bytes(64), [kept, blocks], None, None),
            ('no nodes', self.mp4_start(), [], None, None),
        )
        for name, first, nodes, ours, stock in cases:           # index of the node the gate is given, or None
            with self.subTest(name):
                # The routine alone.
                m = self.machine(entry=ENTRY)
                made = self.gate_nodes(m, first, *nodes)
                m.calls.clear()
                self.assertEqual(m.call(self.symbols['ipod55g_reuse_gate'], ENTRY), made[ours] if ours is not None else 0)
                self.assertEqual(m.calls, [])                   # no lock taken, no power vote, nothing changed
                # Native 0x87b94 around it, and stock's own gate on the same nodes.
                for image, expect in ((self.image, ours), (self.stock, stock)):
                    m = Native(image)
                    self.gate_nodes(m, first, *nodes)
                    m.write(ENTRY + 0x34, 3)
                    locks = []
                    m.hook(0xc9a84, lambda: locks.append(('lock', m.reg(0)))); m.hook(0xc9b58, lambda: locks.append(('unlock', m.reg(0))))
                    m.hook(0xffe34, lambda: ENTRY)
                    out = 0x10059000
                    self.assertEqual(m.call(0x87b94, SETTINGS, 222, out), 0 if expect is not None else 0xffffffd5)
                    self.assertEqual((m.read(ENTRY + 0x34), m.read(out)), (4, ENTRY) if expect is not None else (3, 0))
                    self.assertEqual(locks, [('lock', LOCK), ('unlock', LOCK)])

    def test_other_layouts_and_malformed_starts_keep_the_vote(self):
        if not self.start_aware(): self.skipTest('r22 to r24 vote unless the whole file is loaded')
        size = 9000000
        whole_prefix = (0, 5 * 524160, 5 * 524160, 0)
        cases = {
            'audio first': struct.pack('>I4sI4s', 28, b'ftyp', 0, b'M4A ') + bytes(12) + struct.pack('>I4s', 5000000, b'mdat'),
            'frames with no tag': b'\xff\xfb\x90\x64' + bytes(60),
            'nothing recognizable': bytes(64),
            'oversized ftyp': self.mp4_start(70000, ftyp=0x1008),
            'ftyp smaller than a header': struct.pack('>I4s', 4, b'ftyp') + struct.pack('>I4s', 70000, b'moov'),
            '64-bit moov': self.mp4_start(1),
            'moov larger than the file': self.mp4_start(size + 1),
            'moov ending at the end of the file': self.mp4_start(size - 28),
            'tag covering the file': self.id3_start(size),
            'tag larger than the file': self.id3_start(size + 5000),
        }
        for name, first in cases.items():
            with self.subTest(name):
                self.assertEqual(self.cached(size, first, whole_prefix), self.FULL)
        good = self.mp4_start(70000)
        self.assertEqual(self.cached(size, good, whole_prefix), self.QUIET)
        # A node of type 2 anywhere, as native completeness refuses, or type 3 at the start or the audio.
        self.assertEqual(self.cached(size, good, whole_prefix, (6000000, 4096, 4096, 2)), self.FULL)
        self.assertEqual(self.cached(size, good, (0, 5 * 524160, 5 * 524160, 3)), self.FULL)
        self.assertEqual(self.cached(size, good, (0, 0x48000, 0x48000, 0), (0x48000, 4 * 524160, 4 * 524160, 3)), self.FULL)
        # The first node must start at byte 0; an empty entry has nothing.
        self.assertEqual(self.cached(size, good, (4096, 5 * 524160, 5 * 524160, 0)), self.FULL)
        self.assertEqual(self.cached(size, good), self.FULL)

    def test_partly_loaded_next_track_gets_the_vote_inside_the_lead(self):
        m = self.machine(entry=ENTRY, complete=0)
        self.assertEqual(self.check(m, 197001), self.FULL)
        for position in (197500, 198000, 199999):               # r24: again, as the native loader may replace the release
            self.assertEqual(self.check(m, position), self.again(self.FULL))

    def test_lead_boundary(self):
        for remaining, votes in ((3000, False), (2999, True), (1, True)):
            with self.subTest(remaining=remaining):
                m = self.machine()
                self.assertEqual(self.check(m, 200000 - remaining), self.FULL if votes else [])

    def test_complete_entry_and_no_next_track_cast_no_vote(self):
        m = self.machine(entry=ENTRY, complete=1)
        self.assertEqual(self.check(m, 199000), self.FULL[:-2])
        self.assertEqual(self.check(m, 199500), self.again(self.FULL[:-2]))
        m = self.machine(has_next=False)
        self.assertEqual(self.check(m, 199000), [('next', QUEUE, 5, 0)])

    def test_the_vote_follows_the_next_track_becoming_complete(self):
        m = self.machine(entry=ENTRY, complete=0)
        self.assertEqual(self.check(m, 198000), self.FULL)
        m.state['complete'] = 1                                 # the loader finished it meanwhile
        self.assertEqual(self.check(m, 198500), self.again(self.FULL[:-2]))

    def test_missing_entry_gets_the_vote_without_a_completeness_call(self):
        m = self.machine(entry=0)
        self.assertEqual(self.check(m, 199000), [('next', QUEUE, 5, 0), ('entry', SETTINGS, 222, 0), *VOTE])

    def test_nothing_happens_outside_playback_or_the_lead(self):
        for state in (dict(playing=0), dict(playing=2), dict(length=0)):
            with self.subTest(**state):
                m = self.machine(**state)
                self.assertEqual(self.check(m, 199000), [])
        m = self.machine()
        for position in (0, 100000, 197000, 200000, 250000):    # early, exactly the lead, at and past the end
            self.assertEqual(self.check(m, position), [])
        m.write(PLAYER + 0x2a4, 0)
        self.assertEqual(self.check(m, 199000), [])             # no current track

    def test_a_track_end_is_handled_again_after_leaving_the_lead(self):
        m = self.machine()
        self.assertEqual(self.check(m, 199000), self.FULL)
        self.assertEqual(self.check(m, 1000), [])               # the same track played again
        self.assertEqual(self.check(m, 199000), self.FULL)
        m.write(TRACK + 0x18, 333)                              # and a different track without leaving the lead
        self.assertEqual(self.check(m, 199000), self.FULL)
        if self.once():
            self.assertEqual(m.read(self.symbols['ipod55g_handover_held']), 333)

    def test_site_passes_the_native_arguments_and_keeps_the_registers_native_code_uses(self):
        results = []
        for image in (self.stock, self.image):
            m = Machine(image)
            seen = []
            m.write(PLAYER + 0x2768, 0)                         # the hold check returns at once
            m.hook(0x91054, lambda: seen.append((m.reg(0), m.reg(1))))
            for i in range(13): m.cpu.reg_write(REG[i], 0x5a000000 + i)
            m.cpu.reg_write(REG[6], PLAYER); m.cpu.reg_write(REG[1], 123456)
            m.cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
            m.cpu.emu_start(0xd1b3c, 0xd1b44, count=20000)      # mov r0, r6; bl ...
            results.append((seen, [m.cpu.reg_read(REG[i]) for i in range(4, 9)], m.cpu.reg_read(arm.UC_ARM_REG_SP)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[1][0], [(PLAYER, 123456)])

    def test_installer_pins_the_native_routines_and_the_site(self):
        if 'ipod55g_reuse_gate_hook' not in self.symbols: self.skipTest('the installer module installs the r25 sites')
        base = bytearray(self.stock) + bytes(len(self.image) - len(self.stock))
        for at in (0xd1b40, 0x91054, 0x91160, 0x99ca4, 0x99ce0, 0x904d4, 0x90560, 0x94d80, 0x94e04, 0x94e6c, 0x94ee4,
                   0xa6770, 0xa67ac, 0x284b0c, 0x284c7c, 0x284e48, 0x99bc4, 0x99c00, 0x99c54, 0x99ca0, 0x904a8, 0x904d0,
                   0x87bd0, 0x87b94, 0x87c24, 0x92750, 0x9282c):
            image = bytearray(base); image[at] ^= 1
            with self.subTest(at=hex(at)), self.assertRaises(ValueError):
                handover_hold.apply(image, self.symbols)
            self.assertEqual(image[:at] + image[at + 1:], base[:at] + base[at + 1:])
        for target in (0, 0x7358c2, len(self.image) - 4):
            with self.assertRaises(ValueError):
                handover_hold.apply(bytearray(base), {**self.symbols, 'ipod55g_handover_hold_hook': target})
        image = bytearray(base)
        with self.assertRaises(ValueError):
            handover_hold.apply(bytearray(base), {**self.symbols, 'ipod55g_reuse_gate_hook': 0x7358c2})
        self.assertEqual(handover_hold.apply(image, self.symbols), [0x87bd0, 0xd1b40])
        self.assertEqual([at for at in range(0, len(base), 4) if image[at:at+4] != base[at:at+4]], [0x87bd0, 0xd1b40])
        for at in (0x87bd0, 0xd1b40):
            self.assertEqual(self.image[at:at+4], image[at:at+4])
            self.assertEqual(struct.unpack_from('<I', image, at)[0] >> 24, 0xeb)    # still a call


HELD, REMAINING, TASK, MESSAGE, POSTED, VTABLE, STUB = 0x1086bedc, 0x1086bf0c, 0x1081d98c, 0x10050000, 0x10051000, 0x10052000, 0x10053000


class PowerTask(unittest.TestCase):
    """The native task at 0x284b0c that receives the vote, one pass of its loop at a time.

    Its own code runs; the kernel receive and clock calls, the hardware probe
    and the event it posts are supplied. This is the traced contract r22 to
    r24 rely on: what the two messages do to a client and when the disk is
    wanted. What the receiver of the posted event does with the disk is not
    covered here.
    """
    @classmethod
    def setUpClass(cls):
        cls.stock = load_stock(Path('iPod_25.1.3.ipsw')).osos

    def setUp(self):
        self.m = m = Machine(self.stock)
        self.timeout = 0xffffffff               # the loop starts with no time limit
        self.log = []
        m.write(POSTED, VTABLE); m.write(VTABLE + 8, STUB)
        m.hook(0x2651e4, lambda: m.write(m.reg(0), 0))
        m.hook(0x211d20, lambda: 0)
        m.hook(0x213c5c, lambda: self.log.append(('changed', m.reg(1))))
        m.hook(0x25a974, lambda: POSTED)
        m.hook(0x162bfc, lambda: self.log.append(('wanted', m.reg(2))) or m.reg(0))
        m.hook(STUB, lambda: None)
        m.hook(0xa6124, lambda: self.log.append(('reply', m.reg(0))))

    def step(self, message=None, elapsed=0):
        """One pass: a message (kind, client, ms + 1) after `elapsed` ms, or the time limit running out."""
        m = self.m
        clock = iter((0, elapsed))
        m.hook(0xa631c, lambda: next(clock))
        if message:
            kind, client, time = message
            m.cpu.mem_write(MESSAGE, bytes(0x24)); m.cpu.mem_write(MESSAGE + 0x10, bytes([kind]))
            m.write(MESSAGE + 0x14, client, time)
        waited = []
        def receive(limited):
            waited.append(m.reg(2) if limited else None)
            if limited: m.write(m.reg(3), 0 if message else 5)
            return MESSAGE if message else 0
        m.hook(0xa6650, lambda: receive(True)); m.hook(0xa66a4, lambda: receive(False))
        for r in REG: m.cpu.reg_write(r, 0)
        for n, value in ((5, self.timeout), (6, 1), (7, TASK), (9, HELD), (10, REMAINING)): m.cpu.reg_write(REG[n], value)
        m.cpu.reg_write(arm.UC_ARM_REG_SP, STACK - 0x4c)
        self.log.clear()
        m.cpu.emu_start(0x284b44, 0x284b40, count=20000)
        self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_PC), 0x284b40)
        self.timeout = m.reg(5)
        return waited[0]

    def client(self, n): return self.m.cpu.mem_read(HELD + n, 1)[0], self.m.read(REMAINING + 4*n)

    def test_state_message_holds_a_client_and_the_timed_message_replaces_its_release(self):
        self.assertIsNone(self.step((0, 6, 0)))                 # 0x94e6c(6, 0); nothing held, so it waited without limit
        self.assertEqual(self.client(6), (1, 0xffffffff))       # held, no time limit
        self.assertEqual(self.m.read(MESSAGE + 0x1c), 1)        # granted
        self.assertEqual(self.log, [('changed', 0), ('wanted', 4), ('reply', MESSAGE)])
        self.assertEqual(self.timeout, 0xffffffff)
        self.step((2, 6, 5001))                                 # 0x94d80(6, 5000)
        self.assertEqual(self.client(6), (1, 5001))
        self.assertEqual(self.log, [('wanted', 4), ('reply', MESSAGE)])     # still wanted, no change reported
        self.assertEqual(self.timeout, 5001)
        # The native loader's own pair, one second later, replaces that release with 500 ms.
        self.assertEqual(self.step((0, 6, 0), elapsed=1000), 5001)
        self.assertEqual(self.client(6), (1, 0xffffffff))
        self.step((2, 6, 501))
        self.assertEqual(self.client(6), (1, 501))
        # r24 casts its vote again on the next check, 400 ms later, and has 5 s again.
        self.step((0, 6, 0), elapsed=400); self.step((2, 6, 5001))
        self.assertEqual(self.client(6), (1, 5001))
        # Time passing counts the release down; when it runs out the client lets go.
        self.step((0, 2, 0), elapsed=2000); self.step((2, 2, 251))          # another client votes meanwhile
        self.assertEqual((self.client(6), self.client(2)), ((1, 3001), (1, 251)))
        self.assertEqual(self.step(elapsed=3001), 3001)         # waits for the longest release, then times out
        self.assertEqual((self.client(6)[0], self.client(2)[0]), (0, 0))
        self.assertEqual(self.log, [('changed', 1), ('wanted', 2)])         # no client left: disk no longer wanted
        self.assertEqual(self.timeout, 0xffffffff)

    def test_without_the_second_vote_the_loader_release_ends_the_hold_early(self):
        self.step((0, 6, 0)); self.step((2, 6, 5001))           # the r22/r23 single vote
        self.step((0, 6, 0), elapsed=1000); self.step((2, 6, 501))          # loader
        self.step(elapsed=501)
        self.assertEqual(self.client(6)[0], 0)                  # released 1.5 s after a 5 s vote
        self.assertEqual(self.log, [('changed', 1), ('wanted', 2)])

    def test_timed_message_alone_does_not_hold_and_zero_releases_at_once(self):
        self.step((2, 6, 5001))
        self.assertEqual(self.client(6)[0], 0)
        self.assertEqual(self.log, [('wanted', 2), ('reply', MESSAGE)])
        self.step((0, 6, 0)); self.step((2, 6, 0))
        self.assertEqual(self.client(6), (0, 0))
        self.assertEqual(self.log, [('changed', 1), ('wanted', 2), ('reply', MESSAGE)])

    def test_clients_are_independent_and_any_one_keeps_the_disk_wanted(self):
        self.step((0, 6, 0)); self.step((2, 6, 5001)); self.step((0, 25, 0)); self.step((2, 25, 501))
        self.step(elapsed=600, message=(2, 3, 0))               # an unrelated message 600 ms later
        self.assertEqual((self.client(25)[0], self.client(6)), (0, (1, 4401)))
        self.assertEqual(self.log, [('wanted', 4), ('reply', MESSAGE)])


if __name__ == '__main__': unittest.main(verbosity=2)
