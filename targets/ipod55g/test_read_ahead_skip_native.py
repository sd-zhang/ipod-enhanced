"""r23 read-ahead skip: the request and window routines executed as ARM.

The file calls, range request, range list helpers, pool and locks are
supplied, so these show which ranges are asked for and when the head range
is dropped or kept. The later tests run the native allocator, range list,
lookups, slide and teardown themselves. None of them shows the stock loader
or the reader working with the entry; only a device log can.

NativeMp3Start runs the stock MP3 header routine on a tagged file with a
supplied stream, to show which bytes it reads and where it puts the audio.
"""
import struct
import tempfile
import unittest
from pathlib import Path

from unicorn import arm_const as arm
from build import compose
from image import load_stock
from research_actions import Machine, REG, RETURN, STACK
import read_ahead_skip

SETTINGS, ENTRY, HEAD, WINDOW, VIEW, BUFFER = 0x10050000, 0x10052000, 0x10053000, 0x10053100, 0x10053200, 0x10054000


def boxes(*items):
    """[(type, size or payload)] -> {offset: header bytes}, total length."""
    out, at = {}, 0
    for kind, body in items:
        if isinstance(body, list):
            inner, length = boxes(*body)
            for k, v in inner.items(): out[at + 8 + k] = v
            size = 8 + length
        else:
            size = body
        out[at] = struct.pack('>I4s', size, kind)
        at += size
    return out, at


def mp3(audio_at=4215570, audio=8000000, size_bytes=None, magic=b'ID3'):
    """An ID3v2.3 tag ending at `audio_at`, then MPEG frames; `size_bytes` overrides the four size bytes."""
    n = audio_at - 10
    size = size_bytes if size_bytes is not None else bytes([n >> 21 & 127, n >> 14 & 127, n >> 7 & 127, n & 127])
    return {0: magic + b'\x03\x00\x00' + size, audio_at: b'\xff\xfb\x90\x64'}, audio_at + audio


def mp4(tables=28000, art=2700000, audio=5000000, ftyp=28, before_udta=()):
    return boxes((b'ftyp', ftyp), (b'moov', [(b'mvhd', 108), (b'trak', tables), *before_udta, (b'udta', art)]),
                 (b'free', 8), (b'mdat', audio))


class ReadAheadSkip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(prefix='ipod55g-read-ahead-skip-')
        stock = load_stock(Path('iPod_25.1.3.ipsw'))
        cls.stock = stock.osos
        cls.image, cls.symbols, _ = compose(stock, Path(cls.directory.name))

    @classmethod
    def tearDownClass(cls): cls.directory.cleanup()

    def machine(self, image, file=None, *, free=6289920, results=(HEAD, WINDOW), open_result=0, short_read_at=None):
        m = Machine(image)
        m.calls, m.position, m.results = [], 0, list(results)
        frees = list(free) if isinstance(free, (list, tuple)) else [free]    # successive answers; the last repeats
        headers, _ = file if file else ({}, 0)
        note = lambda *item: m.calls.append(item)
        def opened():
            note('open', m.reg(0), m.reg(1), m.reg(2))
            if open_result: return open_result
            m.write(m.reg(3), 0x55)
            return 0
        def seek():
            note('seek', m.reg(0), m.reg(2), m.reg(3)); m.position = m.reg(2)
            return 0
        def read():
            count = m.reg(2)
            data = headers.get(m.position, bytes(count))[:count].ljust(count, b'\0')
            if short_read_at == m.position: count = 4
            m.cpu.mem_write(m.reg(1), data)
            m.write(m.read(m.cpu.reg_read(arm.UC_ARM_REG_SP)), count)
            note('read', m.reg(0), m.position, m.reg(2), m.reg(3))
            return 0
        def request():
            note('request', m.reg(0), m.reg(1), m.reg(2), m.reg(3))
            return m.results.pop(0) if m.results else 0
        m.hook(0xa449c, opened); m.hook(0xa4544, seek); m.hook(0xa4504, read)
        m.hook(0xa4400, lambda: note('close', m.reg(0)) or 0)
        m.hook(0xfc4fc, request)
        m.hook(0x9c1ec, lambda: note('free?', m.reg(0)) or (frees.pop(0) if len(frees) > 1 else frees[0]))
        m.hook(0x95f50, lambda: note('remove', m.reg(0), m.reg(1)))
        m.hook(0xc9a84, lambda: note('lock', m.reg(0)))
        m.hook(0xc9b58, lambda: note('unlock', m.reg(0)))
        return m

    def r25(self):
        """r25 replaces the native prefix request, reads an ID3v2 tag header and keeps an MP4 head. The r23 and
        r24 routines (1,140 and 1,136 bytes) replace the request for the whole file and do neither."""
        return self.symbols['ipod55g_read_ahead_window'] - self.symbols['ipod55g_read_ahead_request'] not in (1136, 1140)

    def pool_first(self):
        """r24 asks for the free count before opening the file. r23 (1,140 bytes) does not; r25 is handed the
        prefix length native code computed from it."""
        return self.symbols['ipod55g_read_ahead_window'] - self.symbols['ipod55g_read_ahead_request'] == 1136

    def request(self, file, size=None, *, evict=0, read_ahead=1, flagged=0, offset=0, **options):
        """Call the request routine as its native site does. `free` is the pool's answer, or successive answers."""
        size = size if size is not None else file[1]
        if not self.r25():
            m = self.machine(self.image, file, **options)
            m.cpu.mem_write(ENTRY + 0x171, bytes([flagged]))
            result = m.call(self.symbols['ipod55g_read_ahead_request'], ENTRY, size, SETTINGS, evict, read_ahead)
            return m, result, [c[1:] for c in m.calls if c[0] == 'request']
        frees = options.get('free', 6289920)
        frees = list(frees) if isinstance(frees, (list, tuple)) else [frees]
        if len(frees) > 1: options['free'] = frees[1:]          # the first answer is the one native code used
        m = self.machine(self.image, file, **options)
        m.write(ENTRY + 0x28, size)
        length = min(size - offset, frees[0])                   # as native 0x1154dc..0x1154f0 computes it
        result = m.call(self.symbols['ipod55g_read_ahead_request'], ENTRY, offset, length, SETTINGS, 0 if read_ahead else 1)   # native r5 there
        return m, result, [c[1:] for c in m.calls if c[0] == 'request']

    def unskipped(self, size, free=6289920):
        """The one request made when nothing is skipped: the whole file for r23 and r24, the native prefix for r25."""
        return [(ENTRY, 0, min(size, free) if self.r25() else size, 0)]

    def test_metadata_first_file_gets_a_head_range_and_a_window_at_the_audio(self):
        file = mp4()
        udta = 28 + 8 + 108 + 28000
        window = (udta + 2700000 - 0x10000) & ~0xfff
        m, result, requests = self.request(file)
        self.assertEqual(requests, [(ENTRY, 0, 0x48000, 0), (ENTRY, window, file[1] - window, 0)])
        self.assertEqual(result, HEAD)
        self.assertEqual(m.calls[:2][-1 if self.pool_first() else 0], ('open', ENTRY + 0x48, 0x64617461, 1))
        if self.r25(): self.assertEqual([c for c in m.calls if c[0] == 'free?'], [('free?', SETTINGS + 0xb94)])   # once, for the window
        self.assertEqual(m.calls[0][0], 'free?' if self.pool_first() else 'open')
        self.assertEqual([c for c in m.calls if c[0] == 'read'],
                         [('read', 0x55, at, 8, 1) for at in (0, 28, 36, 144, udta)])
        self.assertEqual([c for c in m.calls if c[0] == 'close'], [('close', 0x55)])
        self.assertEqual({c for c in m.calls if c[0] == 'free?'}, {('free?', SETTINGS + 0xb94)})
        self.assertLess(m.calls.index(('close', 0x55)), m.calls.index(('request', ENTRY, 0, 0x48000, 0)))
        # The window starts inside udta's last 64 KiB and before the audio.
        self.assertTrue(udta + 2700000 - 0x10000 - 0xfff <= window <= udta + 2700000 - 0x10000)

    def test_window_is_limited_to_the_free_pool_and_omitted_when_none_is_left(self):
        file = mp4()
        window = (28 + 8 + 108 + 28000 + 2700000 - 0x10000) & ~0xfff
        _, _, requests = self.request(file, free=4 * 524160)
        self.assertEqual(requests[1], (ENTRY, window, 4 * 524160, 0))
        _, result, requests = self.request(file, free=0 if not (self.pool_first() or self.r25()) else (524160, 0))   # the head takes the last block
        self.assertEqual((requests, result), ([(ENTRY, 0, 0x48000, 0)], HEAD))

    def test_empty_pool_takes_the_stock_request_without_opening_the_file(self):
        file = mp4()
        for flagged in (0, 1):
            m, result, requests = self.request(file, free=0, flagged=flagged, results=(0, 0))
            self.assertEqual(result, 0)                         # native code then asks for its own prefix
            if self.r25():                                      # a prefix of no bytes, exactly as native code asks
                self.assertEqual(m.calls, [('request', ENTRY, 0, 0, 0)])
            elif self.pool_first():
                self.assertEqual(m.calls, [('free?', SETTINGS + 0xb94), ('request', ENTRY, 0, file[1], 0)])
            elif not flagged:                                   # r23 walks the file, then fails the head request
                self.assertEqual(requests, [(ENTRY, 0, 0x48000, 0), (ENTRY, 0, file[1], 0)])
                self.assertIn('open', [c[0] for c in m.calls])

    def test_id3_tag_gets_a_head_range_and_a_window_just_before_the_audio(self):
        for audio_at in (4215570, 2 * 1048576 + 300, 0x40000 + 0x100000 + 0x10000):     # the last is the smallest skipped
            with self.subTest(audio_at=audio_at):
                file = mp3(audio_at)
                window = (audio_at - 0x10000) & ~0xfff
                m, result, requests = self.request(file)
                if not self.r25():
                    self.assertEqual((requests, result), (self.unskipped(file[1]), HEAD))
                    continue
                self.assertEqual(requests, [(ENTRY, 0, 0x40000, 0), (ENTRY, window, min(file[1] - window, 6289920), 0)])
                self.assertEqual(result, HEAD)
                self.assertEqual([c for c in m.calls if c[0] in ('open', 'seek', 'read', 'close')],
                                 [('open', ENTRY + 0x48, 0x64617461, 1), ('seek', 0x55, 0, 0), ('read', 0x55, 0, 8, 1),
                                  ('seek', 0x55, 0, 0), ('read', 0x55, 0, 10, 1), ('close', 0x55)])
                self.assertLess(m.calls.index(('close', 0x55)), m.calls.index(('request', ENTRY, 0, 0x40000, 0)))
                # The window holds the 32 KiB-aligned piece the stream reads at the audio offset.
                self.assertTrue(audio_at - 0x10fff <= window <= audio_at - 0x10000)
        if self.r25():                                          # the window is cut to the free pool, as for an MP4
            _, _, requests = self.request(mp3(), free=3 * 524160)
            self.assertEqual(requests[1][2], 3 * 524160)
            _, result, requests = self.request(mp3(), free=(524160, 0))
            self.assertEqual((requests, result), ([(ENTRY, 0, 0x40000, 0)], HEAD))

    def test_id3_tags_not_worth_skipping_and_malformed_ones_take_the_stock_request(self):
        size = 9000000
        cases = {
            'one page under the threshold': mp3(0x40000 + 0x100000 + 0x10000 - 1),
            'small tag': mp3(40000),
            'tag shorter than the kept margin': mp3(0x8000),
            'empty tag': mp3(10),
            'audio offset at the end of the file': mp3(4215570, audio=0),
            'audio offset past the end of the file': (mp3(4215570)[0], 4000000),
            'window at the last page of the file': (mp3(4215570)[0], (4215570 - 0x10000) & ~0xfff),
            'ID3v1 magic': mp3(magic=b'TAG'),
            'lower case': mp3(magic=b'id3'),
            'frames with no tag': ({0: b'\xff\xfb\x90\x64\x00\x00\x00\x00\x00\x00'}, size),
            'file shorter than a tag header': ({0: b'ID3\x03\x00\x00\x00\x00'}, 9),
        }
        for name, file in cases.items():
            with self.subTest(name):
                m, result, requests = self.request(file, results=(HEAD,))
                self.assertEqual((requests, result), (self.unskipped(file[1]), HEAD))
                self.assertEqual([c[0] for c in m.calls].count('close'), 1)
        if self.r25():                                          # a short or failed read of the header
            m, result, requests = self.request(mp3(), short_read_at=0, results=(HEAD,))
            self.assertEqual((requests, [c[0] for c in m.calls].count('close')), (self.unskipped(mp3()[1]), 1))

    def test_long_sample_tables_extend_the_head(self):
        file = mp4(tables=700000)
        udta = 28 + 8 + 108 + 700000
        _, _, requests = self.request(file)
        self.assertEqual(requests[0], (ENTRY, 0, (udta + 0x10000 + 0xfff) & ~0xfff, 0))
        self.assertEqual(requests[1][1], (udta + 2700000 - 0x10000) & ~0xfff)

    def test_everything_else_takes_the_single_stock_request(self):
        size = 9000000
        stock = [(ENTRY, 0, size, 0)]
        cases = {
            'art too small to skip': mp4(art=0x100000 + 0x47000),
            'no udta': boxes((b'ftyp', 28), (b'moov', [(b'mvhd', 108), (b'trak', 28000)]), (b'mdat', 5000000)),
            'audio first': boxes((b'ftyp', 28), (b'mdat', 5000000), (b'moov', [(b'udta', 2700000)])),
            'not an mp4': ({0: b'ID3\x03\x00\x00\x00\x29\x1f\x76'}, size),
            'oversized ftyp': mp4(ftyp=0x1008),
            '64-bit moov': ({0: struct.pack('>I4s', 28, b'ftyp'), 28: struct.pack('>I4s', 1, b'moov')}, size),
            'moov past the end of the file': (mp4()[0], 100000),
            'child past the end of moov': boxes((b'ftyp', 28), (b'moov', 500), (b'mdat', 5000000)),
            'zero-size child': ({**mp4()[0], 36: struct.pack('>I4s', 0, b'mvhd')}, mp4()[1]),
            'udta beyond the child limit': mp4(before_udta=[(b'free', 8)] * 15),
        }
        for name, file in cases.items():
            with self.subTest(name):
                m, result, requests = self.request(file, size if file[1] == size or name == 'not an mp4' else file[1], results=(HEAD,))
                self.assertEqual([r[:2] + r[3:] for r in requests], [(ENTRY, 0, 0)])
                self.assertEqual(len(requests), 1)
                self.assertEqual(result, HEAD)
                self.assertEqual([c[0] for c in m.calls].count('close'), 1)      # always closed

    def test_skip_threshold_is_exactly_one_mebibyte_between_head_and_window(self):
        udta = 28 + 8 + 108 + 28000                             # head is 0x48000 for this layout
        def art_for(window):                                    # smallest udta whose window rounds to `window`
            return window + 0x10000 - udta
        at_threshold = 0x48000 + 0x100000
        for window, count in ((at_threshold, 2), (at_threshold - 0x1000, 1), (at_threshold + 0x1000, 2)):
            with self.subTest(window=hex(window)):
                for extra in (0, 0xfff):                        # anywhere inside the same 4 KiB page
                    _, _, requests = self.request(mp4(art=art_for(window) + extra), results=(HEAD, WINDOW))
                    self.assertEqual(len(requests), count)
                    if count == 2: self.assertEqual(requests[1][1], window)

    def test_flagged_kind_keeps_the_stock_refusal_of_a_small_partial_load(self):
        file = mp4()                                            # 7.7 MB
        for flagged, free, size, skipped in ((1, 0x2fffff, None, False), (1, 0x300000, None, True), (0, 0x100000, None, True),
                                             (2, 0x100000, None, True), (1, 0x100000, 0x2fffff, True)):
            with self.subTest(flagged=flagged, free=hex(free), size=size):
                m, _, requests = self.request(file, size, flagged=flagged, free=free, results=(HEAD, WINDOW))
                if self.r25():                                  # native code applies its refusal before the prefix request
                    self.assertEqual(len(requests), 2)
                    continue
                self.assertEqual(len(requests) == 2, skipped)
                if not skipped:
                    self.assertEqual(requests, [(ENTRY, 0, file[1], 0)])
                    self.assertNotIn('open', [c[0] for c in m.calls])        # the file is not touched

    def test_a_reload_at_the_readers_position_never_touches_the_file(self):
        if not self.r25(): self.skipTest('r23 and r24 replace the request for the whole file')
        file = mp4()
        # The slide's reload: read_ahead 0, at any offset, byte 0 included.
        for offset in (0, 4096, 2752512):
            m, result, requests = self.request(file, read_ahead=0, offset=offset, free=3 * 524160, results=(HEAD,))
            self.assertEqual((m.calls, result), ([('request', ENTRY, offset, 3 * 524160, 0)], HEAD))
        # A new entry's prefix always starts at byte 0 in native code; anywhere else is left alone as well.
        m, result, requests = self.request(file, offset=4096, free=3 * 524160, results=(HEAD,))
        self.assertEqual((m.calls, result), ([('request', ENTRY, 4096, 3 * 524160, 0)], HEAD))

    def test_requests_that_are_not_a_read_ahead_never_touch_the_file(self):
        if self.r25(): self.skipTest('r25 has no evict argument; see the reload test')
        for evict, read_ahead in ((1, 1), (1, 0), (0, 0)):
            with self.subTest(evict=evict, read_ahead=read_ahead):
                for flagged in (0, 1):                          # not even the pool is consulted
                    m, result, requests = self.request(mp4(), evict=evict, read_ahead=read_ahead, flagged=flagged,
                                                       free=0x100000, results=(HEAD,))
                    self.assertEqual(m.calls, [('request', ENTRY, 0, mp4()[1], 0)])
                    self.assertEqual(result, HEAD)

    def test_file_errors_and_a_failed_head_request_fall_back_to_stock(self):
        file = mp4()
        m, result, requests = self.request(file, open_result=0xffffffce, results=(HEAD,))
        self.assertEqual((requests, result), (self.unskipped(file[1]), HEAD))
        self.assertNotIn('close', [c[0] for c in m.calls])
        for at in (0, 28, 36):
            m, result, requests = self.request(file, short_read_at=at, results=(HEAD,))
            self.assertEqual(requests, self.unskipped(file[1]))
            self.assertEqual([c[0] for c in m.calls].count('close'), 1)
        m, result, requests = self.request(file, results=(0, 0))              # no block for the head
        self.assertEqual(requests, [(ENTRY, 0, 0x48000, 0), *self.unskipped(file[1])])
        self.assertEqual(result, 0)                                             # native code then tries its prefix
        m, result, requests = self.request(file, results=(HEAD, 0))            # no block for the window
        self.assertEqual((len(requests), result), (2, HEAD))

    def ranges(self, m, *nodes):
        """Link range nodes (address, offset, length, type, parent) into the entry's list."""
        previous = ENTRY + 0x2c
        for address, offset, length, kind, parent in nodes:
            m.write(previous, address)
            m.write(address, 0); m.write(address + 8, length, offset); m.write(address + 0x14, kind, parent)
            previous = address
        m.write(previous, 0) if not nodes else None

    def window(self, position, *nodes, head_loaded=None):
        m = self.machine(self.image)
        self.ranges(m, *nodes)
        for address, _, length, _, _ in nodes:                 # every range fully loaded, with blocks
            m.write(address + 0x10, length); m.write(address + 4, BUFFER)
        if head_loaded is not None: m.write(HEAD + 0x10, head_loaded)
        m.write(ENTRY + 0x38, position)
        return m, m.call(self.symbols['ipod55g_read_ahead_window'], ENTRY)

    def test_window_lookup_is_stock_for_an_entry_with_one_range(self):
        m, result = self.window(5000000)
        self.assertEqual((result, m.calls), (0, []))
        m, result = self.window(5000000, (WINDOW, 0, 6289920, 0, 0))
        self.assertEqual((result, m.calls), (WINDOW, []))
        m, result = self.window(5000000, (WINDOW, 0, 6289920, 0, 0), (VIEW, 4096, 32768, 1, WINDOW))
        self.assertEqual((result, m.calls), (WINDOW, []))

    BOTH_LOCKS = [('lock', ENTRY + 8), ('lock', ENTRY + 0x10)]
    BOTH_UNLOCKS = [('unlock', ENTRY + 0x10), ('unlock', ENTRY + 8)]

    def test_stock_sees_no_range_while_an_entry_has_two(self):
        head, window = (HEAD, 0, 0x48000, 0, 0), (WINDOW, 2752512, 3000000, 0, 0)
        for position in (0, 0x47fff):                           # reader still in the head: nothing is touched
            m, result = self.window(position, head, window)
            self.assertEqual((result, m.calls), (0, []))
        # Reader past the head, but the loader has not finished it: left alone.
        for loaded in (0, 0x1e000, 0x47fff):
            m, result = self.window(4000000, head, window, head_loaded=loaded)
            self.assertEqual((result, m.calls), (0, self.BOTH_LOCKS + self.BOTH_UNLOCKS))
        # A view of the head keeps it; a view of the window does not.
        m, result = self.window(4000000, head, (VIEW, 4096, 32768, 1, HEAD), window)
        self.assertEqual((result, m.calls), (0, self.BOTH_LOCKS + self.BOTH_UNLOCKS))

    def test_head_leaves_the_ranges_under_both_entry_locks_and_the_window_becomes_the_only_range(self):
        head, window = (HEAD, 0, 0x48000, 0, 0), (WINDOW, 2752512, 3000000, 0, 0)
        for position in (0x48000, 2752512, 4000000):
            m, result = self.window(position, head, window)
            self.assertEqual(result, WINDOW)
            if self.r25():                                      # an MP4 head is kept as a detached view
                self.assertEqual(m.calls, self.BOTH_LOCKS + self.BOTH_UNLOCKS)
                self.assertEqual((m.read(HEAD + 0x14), m.read(HEAD + 0x18)), (1, 0))
                self.assertEqual([m.read(HEAD + at) for at in (0, 8, 0xc, 0x10)], [WINDOW, 0x48000, 0, 0x48000])
            else:
                self.assertEqual(m.calls, self.BOTH_LOCKS + [('remove', ENTRY, HEAD)] + self.BOTH_UNLOCKS)
        # Any other type-1 node, here a view of the window, and the head is removed as before.
        m, result = self.window(4000000, head, (VIEW, 2752512, 32768, 1, WINDOW), window)
        self.assertEqual((result, ('remove', ENTRY, HEAD) in m.calls, m.read(HEAD + 0x14)), (WINDOW, True, 0))
        # An ID3 head (0x40000 bytes) is kept as well, so the track can start again from memory.
        m, result = self.window(4000000, (HEAD, 0, 0x40000, 0, 0), window)
        if self.r25():
            self.assertEqual((result, m.calls, m.read(HEAD + 0x14), m.read(HEAD + 0x18)), (WINDOW, self.BOTH_LOCKS + self.BOTH_UNLOCKS, 1, 0))
        else:
            self.assertEqual((result, m.calls, m.read(HEAD + 0x14)),
                             (WINDOW, self.BOTH_LOCKS + [('remove', ENTRY, HEAD)] + self.BOTH_UNLOCKS, 0))
        if self.r25():                                          # a longer head, for long tables, is kept too
            m, result = self.window(4000000, (HEAD, 0, 0xb0000, 0, 0), window)
            self.assertEqual((result, m.read(HEAD + 0x14), 'remove' in [c[0] for c in m.calls]), (WINDOW, 1, False))

    def test_a_head_native_reclaim_has_altered_is_removed_not_kept(self):
        if not self.r25(): self.skipTest('r23 and r24 always remove the head')
        window = (WINDOW, 2752512, 3000000, 0, 0)
        removed = self.BOTH_LOCKS + [('remove', ENTRY, HEAD)] + self.BOTH_UNLOCKS
        # 0x112c30 rewrote its length and loaded count to whole blocks; its leading block was freed and its
        # offset moved; or every block went and none is left.
        for head in ((HEAD, 0, 0x7ff80, 0, 0), (HEAD, 0, 2 * 0x7fff0, 0, 0), (HEAD, 0x7ff80, 0x30000, 0, 0)):
            with self.subTest(head=head[1:3]):
                m, result = self.window(4000000, head, window)
                self.assertEqual((result, m.calls, m.read(HEAD + 0x14)), (WINDOW, removed, 0))
        m = self.machine(self.image)
        self.ranges(m, (HEAD, 0, 0x48000, 0, 0), window)
        m.write(HEAD + 0x10, 0x48000); m.write(WINDOW + 0x10, 3000000); m.write(WINDOW + 4, BUFFER)   # the head has no block
        m.write(ENTRY + 0x38, 4000000)
        self.assertEqual((m.call(self.symbols['ipod55g_read_ahead_window'], ENTRY), m.calls, m.read(HEAD + 0x14)), (WINDOW, removed, 0))

    def test_native_reclaim_on_a_playing_entry_leaves_a_head_the_hook_then_removes(self):
        """Stock 0x112a5c on the entry while the head is still its first range, then the hook."""
        if not self.r25(): self.skipTest('r23 and r24 always remove the head')
        file = mp4(art=2700000, audio=8300000)
        m = self.cache(self.image, file, free_blocks=5)
        m.instruction_limit = 2000000
        m.call(0x1153d4, SETTINGS, ENTRY, 0, 1)
        head, window = self.listed(m)
        for r in (head, window): m.write(r['node'] + 0x10, r['length'])
        m.write(ENTRY + 0x38, window['offset'] + 100000, 0x8000)
        self.assertEqual(m.call(0x112a5c, SETTINGS, 1, ENTRY), 0)                  # one block wanted, none given up
        altered = self.listed(m)[0]
        self.assertEqual((altered['offset'], altered['length'], altered['blocks'], m.read(head['node'] + 0x10)),
                         (0, self.USABLE, 1, self.USABLE))                           # the head now claims its whole block
        self.assertEqual(m.call(self.symbols['ipod55g_read_ahead_window'], ENTRY), window['node'])
        self.assertEqual([(r['node'], r['kind']) for r in self.listed(m)], [(window['node'], 0)])    # removed, not kept
        self.assertEqual(m.call(0x99c00, ENTRY, 0x48000, 0x1000), 0)               # and what it claimed is gone

    def test_native_request_routine_is_unchanged_for_other_requests_and_other_files(self):
        size = 9000000
        def run(image, evict, read_ahead, file, results):
            m = self.machine(image, file, results=results, free=3 * 524160)
            m.write(ENTRY + 0x28, size)
            self.ranges(m)
            result = m.call(0x1153d4, SETTINGS, ENTRY, evict, read_ahead)
            return result, [c for c in m.calls if c[0] in ('request', 'free?', 'remove')]
        plain = ({0: b'\xff\xfb\x90\x64' * 2}, size)
        for evict, read_ahead in ((0, 1), (1, 0), (0, 0)):
            for results in ((HEAD,), (0, WINDOW), (0, 0)):      # whole file fits; prefix; nothing
                with self.subTest(evict=evict, read_ahead=read_ahead, results=results):
                    ours, stock = run(self.image, evict, read_ahead, plain, results), run(self.stock, evict, read_ahead, plain, results)
                    if not evict and read_ahead and self.pool_first():      # r24: one more look at the free count, before anything else
                        self.assertEqual(ours[1][0], ('free?', SETTINGS + 0xb94))
                        ours = (ours[0], ours[1][1:])
                    self.assertEqual(ours, stock)
        file = mp4(audio=size - 2800000)
        window = (28 + 8 + 108 + 28000 + 2700000 - 0x10000) & ~0xfff
        if not self.r25():
            # A skippable file on the read-ahead path: head and window, and the native prefix is not requested.
            m = self.machine(self.image, file)
            m.write(ENTRY + 0x28, file[1]); self.ranges(m)
            self.assertEqual(m.call(0x1153d4, SETTINGS, ENTRY, 0, 1), HEAD)
            self.assertEqual([c[2] for c in m.calls if c[0] == 'request'], [0, window])
            return
        # r25: the native request for the whole file comes first and is refused; then, for a following
        # track and for one about to play alike, the head and the window stand in for the native prefix.
        for evict in (0, 1):
            with self.subTest(evict=evict):
                m = self.machine(self.image, file, results=(0, HEAD, WINDOW), free=3 * 524160)
                m.write(ENTRY + 0x28, file[1]); self.ranges(m)
                m.write(SETTINGS + 0xb90, ENTRY); m.write(ENTRY, 0)        # the entry list the eviction loop walks
                m.hook(0x95f94, lambda: 0)
                self.assertEqual(m.call(0x1153d4, SETTINGS, ENTRY, evict, 1), HEAD)
                self.assertEqual([c[1:] for c in m.calls if c[0] == 'request'],
                                 [(ENTRY, 0, file[1], 0), (ENTRY, 0, 0x48000, 0), (ENTRY, window, 3 * 524160, 0)])
        # A whole file that fits is taken whole by native code, art included, and the file is not opened.
        m = self.machine(self.image, file, results=(HEAD,))
        m.write(ENTRY + 0x28, file[1]); self.ranges(m)
        self.assertEqual(m.call(0x1153d4, SETTINGS, ENTRY, 0, 1), HEAD)
        self.assertEqual([c for c in m.calls if c[0] in ('request', 'open')], [('request', ENTRY, 0, file[1], 0)])
        # The native refusal of a small partial load of a flagged kind still comes before the hook.
        m = self.machine(self.image, file, results=(0, HEAD, WINDOW), free=0x2fffff)
        m.write(ENTRY + 0x28, file[1]); self.ranges(m); m.cpu.mem_write(ENTRY + 0x171, b'\x01')
        self.assertEqual(m.call(0x1153d4, SETTINGS, ENTRY, 0, 1), 0)
        self.assertEqual([c for c in m.calls if c[0] in ('request', 'open')], [('request', ENTRY, 0, file[1], 0)])

    # --- with the native allocator, range list and lookups executing for real ---

    POOL, BLOCKS, HEAP, USABLE = SETTINGS + 0xb94, 0x10060000, 0x10070000, 0x7fff0

    def cache(self, image, file, free_blocks):
        """A 12-block pool with `free_blocks` free, one empty entry; only files, heap and locks are supplied."""
        m = Machine(image)
        m.position, m.heap = 0, self.HEAP
        headers, size = file
        def opened():
            m.write(m.reg(3), 0x55)
            return 0
        def seek():
            m.position = m.reg(2)
            return 0
        def read():
            count = m.reg(2)
            m.cpu.mem_write(m.reg(1), headers.get(m.position, bytes(count))[:count].ljust(count, b'\0'))
            m.write(m.read(m.cpu.reg_read(arm.UC_ARM_REG_SP)), count)
            return 0
        def allocate():
            m.heap += 0x40
            m.cpu.mem_write(m.heap, bytes(0x40))
            return m.heap
        m.hook(0xa449c, opened); m.hook(0xa4544, seek); m.hook(0xa4504, read); m.hook(0xa4400, lambda: 0)
        m.hook(0xa8180, allocate); m.hook(0xa7f9c, lambda: 0)
        m.hook(0xc9a84, lambda: 0); m.hook(0xc9b58, lambda: 0)
        m.write(self.POOL, 0x4348554e, 0x80000, self.USABLE, 0, free_blocks, 12 - free_blocks, 0)
        previous = self.POOL + 0x18
        for i in range(free_blocks):                            # free list of block nodes
            node = self.BLOCKS + 0x20 * i
            m.write(previous, node); m.write(node, 0, self.POOL, self.USABLE, 0)
            previous = node
        m.write(ENTRY + 0x28, size); m.write(ENTRY + 0x2c, 0); m.write(ENTRY + 0x30, SETTINGS); m.write(ENTRY + 0x38, 0)
        return m

    def listed(self, m):
        out, node = [], m.read(ENTRY + 0x2c)
        while node:
            chain, blocks = m.read(node + 4), 0
            while chain: blocks += 1; chain = m.read(chain)
            out.append(dict(node=node, offset=m.read(node + 0xc), length=m.read(node + 8), kind=m.read(node + 0x14), blocks=blocks))
            node = m.read(node)
        return out

    def test_native_cache_holds_the_audio_start_only_with_the_skip(self):
        file = mp4(art=2700000, audio=8300000)                  # about 11 MB, as the reported album's files
        moov_end = 28 + 8 + 108 + 28000 + 2700000
        window = (moov_end - 0x10000) & ~0xfff
        results = {}
        for name, image in (('stock', self.stock), ('r23', self.image)):
            m = self.cache(image, file, free_blocks=5)          # what the fifth log's read-ahead found free
            node = m.call(0x1153d4, SETTINGS, ENTRY, 0, 1)
            ranges = self.listed(m)
            holds = lambda offset, length: m.call(0x99c00, ENTRY, offset, length)
            results[name] = dict(ranges=ranges, node=node, free=m.read(self.POOL + 0x10), free_bytes=m.call(0x9c1ec, self.POOL),
                                 tables=holds(0, 0x40000) != 0, tags=holds(moov_end - 1024, 1024) != 0, audio=holds(moov_end + 16, 0x8000) != 0)
        stock, r23 = results['stock'], results['r23']
        self.assertEqual([(r['offset'], r['length'], r['kind'], r['blocks']) for r in stock['ranges']], [(0, 5 * self.USABLE, 0, 5)])
        self.assertEqual((stock['tables'], stock['tags'], stock['audio']), (True, False, False))     # five blocks of tables and art
        self.assertEqual([(r['offset'], r['length'], r['kind'], r['blocks']) for r in r23['ranges']],
                         [(0, 0x48000, 0, 1), (window, 4 * self.USABLE, 0, 4)])
        self.assertEqual((r23['tables'], r23['tags'], r23['audio']), (True, True, True))
        self.assertEqual((r23['free'], r23['free_bytes'], stock['free']), (0, 0, 0))
        self.assertEqual(r23['node'], r23['ranges'][0]['node'])  # native code sees a successful request
        self.assertEqual(m.call(0x99c00, ENTRY, 0x48000, 0x8000), 0)   # the art in between is not held

    def test_native_completeness_and_window_lookup_work_on_the_two_ranges(self):
        file = mp4(art=2700000, audio=1500000)                  # short enough for the window to reach the end
        m = self.cache(self.image, file, free_blocks=5)
        m.call(0x1153d4, SETTINGS, ENTRY, 0, 1)
        head, window = self.listed(m)
        self.assertEqual(window['offset'] + window['length'], file[1])
        self.assertEqual(m.call(0x904d4, ENTRY), 0)             # nothing loaded yet
        for r in (head, window): m.write(r['node'] + 0x10, r['length'])
        self.assertEqual(m.call(0x904d4, ENTRY), 1)             # both loaded: the entry counts as complete
        self.assertEqual(m.call(0x99c54, ENTRY, 0, 0), head['node'])
        used = m.read(self.POOL + 0x14)
        self.assertEqual(m.call(self.symbols['ipod55g_read_ahead_window'], ENTRY), 0)   # reader at 0: stock is kept away
        self.assertEqual(len(self.listed(m)), 2)
        m.write(ENTRY + 0x38, window['offset'] + 100000)        # playing from the window
        m.write(head['node'] + 0x10, 0x1e000)                   # head still loading: nothing is freed
        self.assertEqual(m.call(self.symbols['ipod55g_read_ahead_window'], ENTRY), 0)
        self.assertEqual((len(self.listed(m)), m.read(self.POOL + 0x14)), (2, used))
        m.write(head['node'] + 0x10, head['length'])
        self.assertEqual(m.call(self.symbols['ipod55g_read_ahead_window'], ENTRY), window['node'])
        self.assertEqual(m.call(0x99c54, ENTRY, 0, 0), window['node'])              # one range again, as stock expects
        self.assertEqual(m.call(0x99c54, ENTRY, 0, 1), 0)
        if not self.r25():
            self.assertEqual([r['node'] for r in self.listed(m)], [window['node']])
            self.assertEqual((m.read(self.POOL + 0x14), m.read(self.POOL + 0x10)), (used - 1, 12 - used + 1))   # head block returned
            return
        # r25: the head is now the entry's first type-1 node and keeps its block.
        self.assertEqual([(r['node'], r['kind'], r['blocks']) for r in self.listed(m)],
                         [(head['node'], 1, 1), (window['node'], 0, window['blocks'])])
        self.assertEqual((m.read(self.POOL + 0x14), m.call(0x99c54, ENTRY, 1, 0)), (used, head['node']))
        self.assertEqual(m.call(0x99c00, ENTRY, 21176, 512), head['node'])          # a sample-table read is held
        self.assertEqual(m.call(0x99c00, ENTRY, 0, 0x40000), head['node'])          # and the parser's read from byte 0
        self.assertEqual(m.call(0x99c00, ENTRY, window['offset'] + 0x10000, 0x8000), window['node'])
        self.assertEqual(m.call(0x99c00, ENTRY, 0x48000, 0x8000), 0)                # the art is still not held
        self.assertEqual(m.call(0x904d4, ENTRY), 1)                                 # still complete
        # The slide's helper leaves a view that is not the range's alone, and the hook now answers as stock.
        self.assertEqual(m.call(0xfd188, ENTRY, window['node'], 0), window['offset'])
        self.assertEqual(m.call(self.symbols['ipod55g_read_ahead_window'], ENTRY), window['node'])
        self.assertEqual((len(self.listed(m)), m.read(self.POOL + 0x14)), (2, used))
        # A later request to keep all of moov (the parser's, on a reopen) is refused and changes nothing.
        self.assertEqual(m.call(0xfc4fc, ENTRY, 28, 8 + 108 + 28000 + 2700000, 1), 0)
        self.assertEqual((len(self.listed(m)), m.read(self.POOL + 0x14)), (2, used))
        m.call(0x10a4c4, ENTRY)                                 # teardown returns every block, the kept head's too
        self.assertEqual((m.read(self.POOL + 0x14), m.read(self.POOL + 0x10)), (7, 5))     # as before the request

    def test_kept_head_is_the_node_the_stock_slide_leaves_for_a_kept_moov(self):
        if not self.r25(): self.skipTest('r23 and r24 remove the head')
        # Stock: one range from byte 0 holds moov; the parser asks to keep it; the slide's helper detaches it.
        file = mp4(tables=28000, art=200000, audio=5000000)
        moov = 8 + 108 + 28000 + 200000
        m = self.cache(self.stock, file, free_blocks=12)
        m.call(0x1153d4, SETTINGS, ENTRY, 0, 1)
        (whole,) = self.listed(m)
        m.write(whole['node'] + 0x10, whole['length'])
        view = m.call(0xfc4fc, ENTRY, 28, moov, 1)
        self.assertEqual(m.read(view + 0x18), whole['node'])
        m.call(0xfd188, ENTRY, whole['node'], 0)
        stock = [m.read(view + at) for at in (8, 0xc, 0x10, 0x14, 0x18)]
        self.assertEqual(stock[1:], [0, stock[0], 1, 0])        # offset 0, loaded = length, type 1, no parent
        self.assertEqual(m.call(0x99c54, ENTRY, 1, 0), view)
        # r25: head and window, the head loaded, the reader in the window.
        file = mp4()
        m = self.cache(self.image, file, free_blocks=5)
        m.call(0x1153d4, SETTINGS, ENTRY, 0, 1)
        head, window = self.listed(m)
        for r in (head, window): m.write(r['node'] + 0x10, r['length'])
        m.write(ENTRY + 0x38, window['offset'] + 100000)
        self.assertEqual(m.call(self.symbols['ipod55g_read_ahead_window'], ENTRY), window['node'])
        ours = [m.read(head['node'] + at) for at in (8, 0xc, 0x10, 0x14, 0x18)]
        self.assertEqual(ours, [0x48000, 0, 0x48000, 1, 0])     # the same shape: only the length differs
        self.assertEqual(m.call(0x99c54, ENTRY, 1, 0), head['node'])

    def test_native_slide_moves_the_window_and_leaves_the_kept_head(self):
        """Stock 0xb08d4 itself, through the hook at 0xb08fc, in its three cases."""
        if not self.r25(): self.skipTest('r23 and r24 remove the head')
        file = mp4(art=2700000, audio=8300000)
        start = (28 + 8 + 108 + 28000 + 2700000 - 0x10000) & ~0xfff
        def slide(m, position):
            m.write(ENTRY + 0x38, position, 0x8000); m.cpu.mem_write(ENTRY + 0x156, b'\x01')
            m.call(0xb08d4, SETTINGS)
            nodes = self.listed(m)
            self.assertEqual((m.cpu.mem_read(ENTRY + 0x156, 1)[0], m.read(self.POOL + 0x14), m.read(self.POOL + 0x10)), (0, 12, 0))
            self.assertEqual([(r['offset'], r['length'], r['kind'], r['blocks']) for r in nodes[:1]], [(0, 0x48000, 1, 1)])
            self.assertEqual((len(nodes), m.call(0x99c00, ENTRY, 21176, 512)), (2, nodes[0]['node']))     # the tables stay held
            self.assertEqual(m.read(nodes[0]['node'] + 0x10), 0x48000)
            return nodes[1]
        def prepared():
            m = self.cache(self.image, file, free_blocks=5)
            m.instruction_limit = 2000000
            for address in (0x10bc70, 0x94e6c, 0xd1e70): m.hook(address, lambda: 0)   # drop idle entries, power vote, wake the loader
            m.call(0x1153d4, SETTINGS, ENTRY, 0, 1)
            head, window = self.listed(m)
            self.assertEqual((window['offset'], window['blocks']), (start, 4))
            for r in (head, window): m.write(r['node'] + 0x10, r['length'])
            m.write(SETTINGS + 0xb90, ENTRY); m.write(ENTRY, 0); m.write(ENTRY + 0x34, 1)
            return m
        # Inside the window: the two blocks behind the reader are freed and taken again at its end.
        m = prepared()
        window = slide(m, start + 1200000)
        self.assertEqual((window['offset'], window['length'], window['kind'], window['blocks'], m.read(window['node'] + 0x10)),
                         (start + 2 * self.USABLE, 4 * self.USABLE, 0, 4, 2 * self.USABLE))
        # Below the window's start: stock moves the range down and reloads it.
        m.write(window['node'] + 0x10, window['length'])
        window = slide(m, start + 100000)
        self.assertEqual((window['offset'], window['kind'], window['blocks'], m.read(window['node'] + 0x10)), (start, 0, 4, 0))
        # Past the window's end: the range restarts at the position.
        m = prepared()
        window = slide(m, 9000000)
        self.assertEqual((window['offset'], window['length'], window['kind'], window['blocks'], m.read(window['node'] + 0x10)),
                         (9000000, file[1] - 9000000, 0, 4, 0))

    def test_native_start_of_a_track_about_to_play_keeps_the_art_out_of_the_cache(self):
        """A track started from the menu: native 0x1153d4 with evict 1, another entry holding seven blocks."""
        if not self.r25(): self.skipTest('r23 and r24 leave a track that is about to play to the stock prefix')
        file = mp4(art=2700000, audio=8300000)
        moov_at, moov = 28, 8 + 108 + 28000 + 2700000
        window_at = (moov_at + moov - 0x10000) & ~0xfff
        OTHER = ENTRY + 0x800
        shapes = {}
        for name, image in (('stock', self.stock), ('r25', self.image)):
            m = self.cache(image, file, free_blocks=12)
            m.instruction_limit = 2000000
            m.write(OTHER + 0x28, 7 * self.USABLE); m.write(OTHER + 0x2c, 0); m.write(OTHER + 0x30, SETTINGS)
            self.assertNotEqual(m.call(0xfc4fc, OTHER, 0, 7 * self.USABLE, 0), 0)        # the track played before
            m.write(SETTINGS + 0xb90, OTHER); m.write(OTHER, ENTRY); m.write(ENTRY, 0)
            self.assertEqual(m.read(self.POOL + 0x10), 5)
            node = m.call(0x1153d4, SETTINGS, ENTRY, 1, 1)
            self.assertNotEqual(node, 0)
            self.assertEqual(m.read(m.read(OTHER + 0x2c) + 4), 0)                        # evicted, as native code does
            for r in self.listed(m): m.write(r['node'] + 0x10, r['length'])               # the loader finishes
            kept = m.call(0xfc4fc, ENTRY, moov_at, moov, 1)                              # the parser asks to keep moov
            m.write(ENTRY + 0x38, window_at + 200000)                                     # the reader is in the audio
            if image is self.image:
                self.assertEqual(m.call(self.symbols['ipod55g_read_ahead_window'], ENTRY), m.call(0x99c54, ENTRY, 0, 0))
            m.call(0xfd188, ENTRY, m.call(0x99c54, ENTRY, 0, 0), 0)                       # the first slide's helper
            shapes[name] = dict(kept=kept != 0, free=m.read(self.POOL + 0x10), tables=m.call(0x99c00, ENTRY, 21176, 512) != 0,
                                nodes=[(r['offset'], r['kind'], r['blocks']) for r in self.listed(m)])
        # Stock: twelve blocks from byte 0; the kept moov takes six of them, art and all, and six hold audio.
        self.assertEqual(shapes['stock'], dict(kept=True, free=0, tables=True, nodes=[(6 * self.USABLE, 0, 6), (0, 1, 6)]))
        # r25: one block for the head, kept for its tables, and eleven of audio from the window on.
        self.assertEqual(shapes['r25'], dict(kept=False, free=0, tables=True, nodes=[(0, 1, 1), (window_at, 0, 11)]))

    READER = dict(this=0x100a0000, holder=0x100a0100, stream=0x100a0200, vtable=0x100a0300, count=0x100a0400,
                  buffer=0x100a1000, code=0x100a8000)

    def cache_read(self, m, position, length):
        """Stock 0x2038b0 for one read: (status, bytes returned, what it did, wanted position, slide flag)."""
        r, did, at = self.READER, [], [position]
        m.write(ENTRY + 4, struct.unpack_from('<I', self.stock, 0x203c3c)[0])    # the driver tag the routine checks
        m.write(ENTRY + 0x150, 77)                              # the entry's own descriptor on the real file
        m.write(r['this'] + 4, r['this'] + 0x80); m.write(r['holder'] + 4, ENTRY)
        m.write(r['stream'], r['vtable']); m.write(r['vtable'] + 0xc, r['code'])
        m.hook(0x28a1f8, lambda: (m.write(m.reg(2), r['holder']), 1)[1])
        m.hook(0x1de980, lambda: (m.write(m.reg(2), r['stream']), 1)[1])
        m.hook(r['code'], lambda: 2)
        m.hook(0x11b5a8, lambda: at[0])                         # the stream's position
        m.hook(0x11b5c4, lambda: at.__setitem__(0, at[0] + m.reg(1)) or 0)
        m.hook(0x11c778, lambda: m.read(ENTRY + 0x28))
        for address in (0x87c34, 0x87c2c, 0xb03ec, 0xb03e4, 0x2258a4): m.hook(address, lambda: 0)
        m.hook(0xa4544, lambda: did.append(('file seek', m.reg(2))) or 0)
        def file_read():
            did.append(('file read', m.reg(2)))
            m.write(m.read(m.cpu.reg_read(arm.UC_ARM_REG_SP)), m.reg(2))
            return 0
        m.hook(0xa4504, file_read)
        m.hook(0x8f140, lambda: did.append(('memory', m.reg(2))) or 0)
        m.cpu.mem_write(ENTRY + 0x156, b'\0')
        status = m.call(0x2038b0, r['this'], 0, 0, length, r['count'], r['buffer'])
        return status, m.read(r['count']), did, m.read(ENTRY + 0x38), m.cpu.mem_read(ENTRY + 0x156, 1)[0]

    def test_native_cache_read_takes_table_reads_from_the_kept_head_and_stock_takes_them_from_the_file(self):
        if not self.r25(): self.skipTest('r23 and r24 remove the head')
        file = mp4(art=2700000, audio=8300000)
        moov_at, moov = 28, 8 + 108 + 28000 + 2700000
        window_at = (moov_at + moov - 0x10000) & ~0xfff
        def playing(image):
            m = self.cache(image, file, free_blocks=12)
            m.instruction_limit = 2000000
            m.call(0x1153d4, SETTINGS, ENTRY, 1, 1)
            for r in self.listed(m): m.write(r['node'] + 0x10, r['length'])
            m.call(0xfc4fc, ENTRY, moov_at, moov, 1)            # the parser's request to keep moov
            m.write(ENTRY + 0x38, window_at + 200000, 0x8000)
            if image is self.image: m.call(self.symbols['ipod55g_read_ahead_window'], ENTRY)
            m.call(0xfd188, ENTRY, m.call(0x99c54, ENTRY, 0, 0), 0)
            return m
        # Stock after its first slide: the range comes first in the list and the kept moov second. A table
        # read is inside the kept node, so the wanted position stays, but it is below the first node's
        # offset and goes to the file, and the slide is asked for.
        m = playing(self.stock)
        self.assertEqual([(r['offset'], r['kind'], r['blocks']) for r in self.listed(m)], [(6 * self.USABLE, 0, 6), (0, 1, 6)])
        self.assertEqual(self.cache_read(m, 21176, 512), (0, 512, [('file seek', 21176), ('file read', 512)], window_at + 200000, 1))
        audio = 6 * self.USABLE + 300000
        self.assertEqual(self.cache_read(m, audio, 0x8000), (0, 0x8000, [('memory', 0x8000)], audio, 0))
        # r25: the kept head is the first node. The same read is copied from memory, the wanted position
        # stays and no slide is asked for; audio is served from the window as before.
        m = playing(self.image)
        self.assertEqual([(r['offset'], r['kind'], r['blocks']) for r in self.listed(m)], [(0, 1, 1), (window_at, 0, 11)])
        self.assertEqual(self.cache_read(m, 21176, 512), (0, 512, [('memory', 512)], window_at + 200000, 0))
        self.assertEqual(self.cache_read(m, 0, 0x40000), (0, 0x40000, [('memory', 0x40000)], window_at + 200000, 0))
        audio = window_at + 300000
        self.assertEqual(self.cache_read(m, audio, 0x8000), (0, 0x8000, [('memory', 0x8000)], audio, 0))
        # A read of the art in between, which nothing makes, would go to the file like any uncached read.
        self.assertEqual(self.cache_read(m, 1500000, 512), (0, 512, [('file seek', 1500000), ('file read', 512)], 1500000, 1))

    GARBAGE = 0x10e1f3a2                                        # what 0xa13e8 may leave in r8: a track record pointer

    def call_with_r8(self, m, address, r8, *args):
        """Call as Machine.call does, but with r8 as the caller left it; returns (r0, r8 afterwards)."""
        for r in REG: m.cpu.reg_write(r, 0)
        for r, value in zip(REG, args): m.cpu.reg_write(r, value)
        m.cpu.reg_write(REG[8], r8)
        m.cpu.reg_write(arm.UC_ARM_REG_SP, STACK); m.cpu.reg_write(arm.UC_ARM_REG_LR, RETURN)
        m.cpu.emu_start(address, RETURN, count=2000000)
        self.assertEqual((m.cpu.reg_read(arm.UC_ARM_REG_PC), m.cpu.reg_read(arm.UC_ARM_REG_SP)), (RETURN, STACK))
        return m.reg(0), m.cpu.reg_read(REG[8])

    def test_window_hook_presets_r8_to_the_ranges_offset_unless_a_view_is_still_cut_from_it(self):
        if 'ipod55g_reuse_gate_hook' not in self.symbols: self.skipTest('r23 and r24 leave r8 as the caller had it')
        hook = self.symbols['ipod55g_read_ahead_window_hook']
        def run(position, *nodes):
            m = self.machine(self.image)
            self.ranges(m, *nodes)
            for address, _, length, _, _ in nodes: m.write(address + 0x10, length); m.write(address + 4, BUFFER)
            m.write(ENTRY + 0x38, position)
            return self.call_with_r8(m, hook, self.GARBAGE, ENTRY, 0, 0)
        slid = (WINDOW, 3145632, 3000000, 0, 0)
        self.assertEqual(run(4000000, slid), (WINDOW, 3145632))                                    # one range: its offset
        self.assertEqual(run(4000000, (HEAD, 0, 0x48000, 1, 0), slid), (WINDOW, 3145632))          # a kept head beside it
        self.assertEqual(run(4000000, slid, (VIEW, 3145632, 32768, 1, 0)), (WINDOW, 3145632))      # a view that owns its blocks
        self.assertEqual(run(4000000, slid, (VIEW, 3145632, 32768, 1, WINDOW)), (WINDOW, self.GARBAGE))   # still the range's: stock
        self.assertEqual(run(4000000), (0, self.GARBAGE))                                          # no range
        self.assertEqual(run(1000, (HEAD, 0, 0x48000, 0, 0), (WINDOW, 2752512, 3000000, 0, 0)), (0, self.GARBAGE))   # reader in the head
        self.assertEqual(run(4000000, (HEAD, 0, 0x48000, 0, 0), (WINDOW, 2752512, 3000000, 0, 0)), (WINDOW, 2752512))   # head just kept

    def test_native_slide_with_nothing_to_free_leaves_the_range_alone_where_stock_moves_it(self):
        """Stock 0xb08d4 with the wanted position in the first block of a fully loaded range, r8 as a caller leaves it."""
        if 'ipod55g_reuse_gate_hook' not in self.symbols: self.skipTest('r23 and r24 leave r8 as the caller had it')
        file = mp4(art=60000, audio=9000000)                    # little art: one stock range from byte 0
        def playing(image, r8):
            m = self.cache(image, file, free_blocks=5)
            m.instruction_limit = 2000000
            m.requests = []
            for address in (0x10bc70, 0x94e6c, 0xd1e70): m.hook(address, lambda: 0)
            m.call(0x1153d4, SETTINGS, ENTRY, 0, 1)
            (first,) = self.listed(m)
            m.write(first['node'] + 0x10, first['length'])
            m.write(SETTINGS + 0xb90, ENTRY); m.write(ENTRY, 0); m.write(ENTRY + 0x34, 1)
            def slide(position):
                m.write(ENTRY + 0x38, position, 0x8000); m.cpu.mem_write(ENTRY + 0x156, b'\x01')
                self.call_with_r8(m, 0xb08d4, r8, SETTINGS)
            slide(2 * self.USABLE + 100000)                     # an ordinary pass: two blocks freed, the range now starts there
            for r in self.listed(m): m.write(r['node'] + 0x10, r['length'])
            before = [(r['node'], r['offset'], r['length'], r['blocks'], m.read(r['node'] + 0x10)) for r in self.listed(m)]
            self.assertEqual([b[1] for b in before], [2 * self.USABLE])
            slide(2 * self.USABLE + 200000)                     # still inside the first block: nothing can be freed
            after = [(r['node'], r['offset'], r['length'], r['blocks'], m.read(r['node'] + 0x10)) for r in self.listed(m)]
            return before, after, m.cpu.mem_read(ENTRY + 0x156, 1)[0]
        for r8 in (self.GARBAGE, 0, 0x400):
            with self.subTest(r8=hex(r8)):
                before, after, flag = playing(self.stock, r8)
                self.assertNotEqual(after, before)              # stock: the range is dropped and asked for again at r8
                self.assertEqual((after[0][1], after[0][4]), (r8 & ~3, 0))
                before, after, flag = playing(self.image, r8)
                self.assertEqual((after, flag), (before, 0))    # r25: the pass changes nothing and the request is cleared
        # A range whose first view is still cut out of it by 0xfd188 is left to stock, r8 and all.
        results = []
        for image in (self.stock, self.image):
            m = self.cache(image, mp4(art=200000, audio=5000000), free_blocks=12)
            m.instruction_limit = 2000000
            for address in (0x10bc70, 0x94e6c, 0xd1e70): m.hook(address, lambda: 0)
            m.call(0x1153d4, SETTINGS, ENTRY, 0, 1)
            (whole,) = self.listed(m)
            m.write(whole['node'] + 0x10, whole['length'])
            self.assertNotEqual(m.call(0xfc4fc, ENTRY, 28, 8 + 108 + 28000 + 200000, 1), 0)     # the parser keeps moov
            m.write(SETTINGS + 0xb90, ENTRY); m.write(ENTRY, 0); m.write(ENTRY + 0x34, 1)
            m.write(ENTRY + 0x38, 600000, 0x8000); m.cpu.mem_write(ENTRY + 0x156, b'\x01')
            self.call_with_r8(m, 0xb08d4, 0x400, SETTINGS)
            results.append([(r['offset'], r['length'], r['kind'], r['blocks'], m.read(r['node'] + 0x10)) for r in self.listed(m)])
        self.assertEqual(results[0], results[1])

    def test_native_restart_of_a_playing_track_comes_from_memory_until_the_window_slides(self):
        """Start, play, then the start gate 0x87b94 again, as pressing Previous or a repeat does."""
        if 'ipod55g_reuse_gate_hook' not in self.symbols: self.skipTest('r23 and r24 leave the start gate native')
        file = mp4(art=2700000, audio=8300000)
        audio = 28 + 8 + 108 + 28000 + 2700000
        window_at = (audio - 0x10000) & ~0xfff
        def gate(m):
            m.hook(0xffe34, lambda: ENTRY)
            return m.call(0x87b94, SETTINGS, 222, 0x100b0000) == 0
        def started(image):
            m = self.cache(image, file, free_blocks=12)
            m.instruction_limit = 2000000
            for address in (0x10bc70, 0x94e6c, 0xd1e70): m.hook(address, lambda: 0)
            m.write(SETTINGS + 0xb90, ENTRY); m.write(ENTRY, 0); m.write(ENTRY + 0x34, 1)
            self.assertNotEqual(m.call(0x1153d4, SETTINGS, ENTRY, 1, 1), 0)
            first = self.listed(m)[0]
            for at, header in file[0].items():                  # what the loader puts in the first block
                if at < 0x1000: m.cpu.mem_write(m.read(first['node'] + 4) + 0x10 + at, header)
            for r in self.listed(m): m.write(r['node'] + 0x10, r['length'])
            return m
        def slide(m, position):
            m.write(ENTRY + 0x38, position, 0x8000); m.cpu.mem_write(ENTRY + 0x156, b'\x01')
            m.call(0xb08d4, SETTINGS)
            for r in self.listed(m): m.write(r['node'] + 0x10, r['length'])
        # r25: reusable as loaded, after the head is kept, and while the window still starts at the audio.
        m = started(self.image)
        self.assertTrue(gate(m))
        m.write(ENTRY + 0x38, audio + 100000, 0x8000)           # playing; the next periodic pass keeps the head
        self.assertEqual(m.call(self.symbols['ipod55g_read_ahead_window'], ENTRY), m.call(0x99c54, ENTRY, 0, 0))
        self.assertEqual([(r['offset'], r['kind'], r['blocks']) for r in self.listed(m)], [(0, 1, 1), (window_at, 0, 11)])
        self.assertTrue(gate(m))
        self.assertEqual(self.cache_read(m, 0, 0x40000)[2], [('memory', 0x40000)])              # the parser's read
        self.assertEqual(self.cache_read(m, audio & ~0x7fff, 0x8000)[2], [('memory', 0x8000)])  # the first audio
        self.assertTrue(gate(m))
        slide(m, audio + 3 * self.USABLE)                       # blocks behind the reader are freed
        self.assertGreater(self.listed(m)[1]['offset'], audio)
        self.assertFalse(gate(m))                               # the audio start is gone: load it again
        # Stock: reusable until its one range moves off byte 0.
        m = started(self.stock)
        self.assertTrue(gate(m))
        slide(m, audio + 3 * self.USABLE)
        self.assertGreater(m.read(m.call(0x99c54, ENTRY, 0, 0) + 0xc), 0)
        self.assertFalse(gate(m))

    def test_native_cache_keeps_an_id3_head_once_the_reader_is_in_the_window(self):
        if not self.r25(): self.skipTest('r23 and r24 do not read ID3 tags')
        file = mp3(4215570, audio=1500000)
        m = self.cache(self.image, file, free_blocks=5)
        m.call(0x1153d4, SETTINGS, ENTRY, 0, 1)
        head, window = self.listed(m)
        self.assertEqual([(r['offset'], r['length'], r['kind'], r['blocks']) for r in (head, window)],
                         [(0, 0x40000, 0, 1), ((4215570 - 0x10000) & ~0xfff, file[1] - ((4215570 - 0x10000) & ~0xfff), 0, 3)])
        self.assertNotEqual(m.call(0x99c00, ENTRY, 0, 0x8000), 0)               # the tag header's piece
        self.assertNotEqual(m.call(0x99c00, ENTRY, 4215570 & ~0x7fff, 0x8000), 0)   # the audio offset's piece
        self.assertEqual(m.call(0x99c00, ENTRY, 0x40000, 0x8000), 0)            # the art is not held
        for r in (head, window): m.write(r['node'] + 0x10, r['length'])
        used = m.read(self.POOL + 0x14)
        m.write(ENTRY + 0x38, 4215570)
        self.assertEqual(m.call(self.symbols['ipod55g_read_ahead_window'], ENTRY), window['node'])
        self.assertEqual([(r['node'], r['kind'], r['blocks']) for r in self.listed(m)], [(head['node'], 1, 1), (window['node'], 0, 3)])
        self.assertEqual((m.read(self.POOL + 0x14), m.call(0x99c54, ENTRY, 1, 0), m.call(0x99c54, ENTRY, 0, 0)),
                         (used, head['node'], window['node']))
        self.assertEqual(self.cache_read(m, 0, 10)[2], [('memory', 10)])        # the tag header, from the kept head
        m.call(0x10a4c4, ENTRY)
        self.assertEqual(m.read(self.POOL + 0x10), 5)                           # teardown returns its block too

    def test_native_cache_is_identical_for_a_file_without_large_art(self):
        file = mp4(art=60000, audio=3600000)
        shapes = []
        for image in (self.stock, self.image):
            for free in (12, 5, 1, 0):
                m = self.cache(image, file, free_blocks=free)
                node = m.call(0x1153d4, SETTINGS, ENTRY, 0, 1)
                shapes.append((free, node != 0, [(r['offset'], r['length'], r['kind'], r['blocks']) for r in self.listed(m)], m.read(self.POOL + 0x10)))
        self.assertEqual(shapes[:4], shapes[4:])
        self.assertEqual(shapes[0][2], [(0, file[1], 0, 8)])    # whole file when it fits

    def test_installer_pins_the_native_routines_and_both_sites(self):
        if not self.r25(): self.skipTest('the installer module installs the r25 sites')
        base = bytearray(self.stock) + bytes(len(self.image) - len(self.stock))
        for at in (0x1154fc, 0xb08fc, 0x1153d4, 0x115508, 0xb08d4, 0xb0bd4, 0xfc4fc, 0xfc640, 0x99c54, 0x99ca0, 0x95f50, 0x95f88,
                   0x9c1ec, 0x9c220, 0xa29cc, 0xa2a24, 0xa8d38, 0xa8dc0, 0x904a8, 0x904d0, 0xa4400, 0xa4588,
                   0x2038b0, 0x203c3c, 0x99bc4, 0x99c50, 0xfd188, 0xfd290, 0x10a4c4, 0x10a510, 0x10e904, 0x10e990,
                   0x20371c, 0x203788, 0xa8c9c, 0xa8cdc, 0x22a054, 0x22a140, 0x2778f0, 0x278014, 0x1279a4, 0x128180,
                   0xd0664, 0xd0758, 0x87cec, 0x87e80, 0x112a5c, 0x112c98, 0x9aae8, 0x9ac2c):
            image = bytearray(base); image[at] ^= 1
            with self.subTest(at=hex(at)), self.assertRaises(ValueError):
                read_ahead_skip.apply(image, self.symbols)
            self.assertEqual(image[:at] + image[at + 1:], base[:at] + base[at + 1:])
        for name in ('ipod55g_read_ahead_request_hook', 'ipod55g_read_ahead_window_hook'):
            with self.assertRaises(ValueError):
                read_ahead_skip.apply(bytearray(base), {**self.symbols, name: 0x7358c2})
        image = bytearray(base)
        self.assertEqual(read_ahead_skip.apply(image, self.symbols), [0xb08fc, 0x1154fc])
        self.assertEqual([at for at in range(0, len(base), 4) if image[at:at+4] != base[at:at+4]], [0xb08fc, 0x1154fc])
        for at in (0xb08fc, 0x1154fc):
            self.assertEqual(self.image[at:at+4], image[at:at+4])
            self.assertEqual(image[at + 3], 0xeb)


class NativeMp3Start(unittest.TestCase):
    """Stock 0x2778f0, the MP3 header routine the engine runs through 0xd0664, on a tagged file."""
    STREAM, VTABLE, INFO, HEAP, CODE = 0x10058000, 0x10058100, 0x10059000, 0x1005a000, 0x1005c000

    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(prefix='ipod55g-mp3-start-')
        stock = load_stock(Path('iPod_25.1.3.ipsw'))
        cls.stock = stock.osos
        cls.image, cls.symbols, _ = compose(stock, Path(cls.directory.name))

    @classmethod
    def tearDownClass(cls): cls.directory.cleanup()

    def native(self, image, file, frame=417):
        """(result, audio offset, reads) with the stream's open, read, seek, size and close supplied."""
        headers, size = file
        audio_at = max(headers)
        def content(offset, count):
            out = bytearray(count)
            for i in range(count):
                at = offset + i
                if at < 10: out[i] = headers[0][at]
                elif at >= audio_at and (at - audio_at) % frame < 4: out[i] = headers[audio_at][(at - audio_at) % frame]
            return bytes(out)
        m = Machine(image)
        m.instruction_limit = 3000000
        m.cpu.mem_map(0x14900000, 0x200000)                    # the routine's static tables and once-flag
        m.position, m.reads, m.other, heap = 0, [], [], [self.HEAP]
        m.write(self.STREAM, self.VTABLE)
        for slot in range(0, 0x40, 4):
            m.write(self.VTABLE + slot, self.CODE + slot * 4)
            m.hook(self.CODE + slot * 4, (lambda slot: lambda: m.other.append(slot) or 0)(slot))
        def read():
            count = m.read(m.reg(2))
            m.cpu.mem_write(m.reg(1), content(m.position, count)); m.reads.append((m.position, count)); m.position += count
            return 0
        def seek():                                             # (stream, 64-bit position in and out, 0 absolute or 1 relative)
            m.position = (m.read(m.reg(1)) + (m.position if m.reg(2) else 0)) & 0xffffffff
            m.write(m.reg(1), m.position, 0)
            return 0
        def opened():
            m.write(m.read(m.cpu.reg_read(arm.UC_ARM_REG_SP)), self.STREAM)
            return 0
        def allocate():
            heap[0] += 0x1000
            return heap[0]
        m.hook(self.CODE + 0, lambda: 0); m.hook(self.CODE + 8 * 4, read); m.hook(self.CODE + 0x10 * 4, seek)
        m.hook(self.CODE + 0x38 * 4, lambda: size); m.hook(self.CODE + 0x24 * 4, lambda: 0)
        m.hook(0x12873c, opened); m.hook(0x1286e4, lambda: 0)
        m.hook(0x25a944, allocate); m.hook(0x25a8e4, lambda: 0)
        m.hook(0x25ab48, lambda: 1); m.hook(0x25ab64, lambda: 0); m.hook(0x25aa40, lambda: 0)   # once-only static setup
        result = m.call(0x2778f0, 0x10057000, 0x10057100, self.INFO)
        self.assertEqual(m.other, [])                           # no other stream call
        return result, m.read(self.INFO + 0x10), m.reads

    machine, r25, request = ReadAheadSkip.machine, ReadAheadSkip.r25, ReadAheadSkip.request

    def layout(self, file):
        return [r[1:3] for r in self.request(file)[2]]

    def test_native_mp3_start_reads_the_tag_header_and_then_only_the_audio(self):
        for audio_at in (4215570, 1054730, 2 * 1048576 + 300, 310):
            with self.subTest(audio_at=audio_at):
                file = mp3(audio_at)
                for image in (self.stock, self.image):          # the routine itself is not changed
                    result, offset, reads = self.native(image, file)
                    self.assertEqual((result, offset), (0, audio_at))
                    self.assertEqual(reads[0], (0, 10))
                    self.assertTrue(all(audio_at <= at and at + count <= audio_at + 0x1000 for at, count in reads[1:]), reads)
                if self.r25() and audio_at >= 0x40000 + 0x100000 + 0x10000:
                    (_, head), (window, _) = self.layout(file)
                    # Both fall inside the two ranges even when the stream fetches 32 KiB-aligned pieces.
                    self.assertGreaterEqual(head, 0x8000)
                    self.assertLessEqual(window, audio_at & ~0x7fff)

    def test_native_parser_and_the_skip_agree_on_size_bytes_with_the_top_bit_set(self):
        for size_bytes in (b'\x01\x81\x00\x05', b'\x00\xff\x7f\x7f', b'\x02\x00\x80\x00'):
            with self.subTest(size_bytes=size_bytes.hex()):
                expected = 10 + (size_bytes[0] << 21) + (size_bytes[1] << 14) + (size_bytes[2] << 7) + size_bytes[3]
                file = mp3(expected, size_bytes=size_bytes)
                result, offset, _ = self.native(self.stock, file)
                self.assertEqual((result, offset), (0, expected))       # native adds the bytes unmasked
                if self.r25():
                    self.assertEqual(self.layout(file)[1][0], (expected - 0x10000) & ~0xfff)

    def test_untagged_mp3_is_read_from_the_start(self):
        file = ({0: b'\xff\xfb\x90\x64' + bytes(6), 417: b'\xff\xfb\x90\x64'}, 5000000)   # frames from byte 0
        result, offset, reads = self.native(self.stock, file)
        self.assertEqual((result, offset, reads[:2]), (0, 0, [(0, 10), (0, 4)]))


if __name__ == '__main__': unittest.main(verbosity=2)
