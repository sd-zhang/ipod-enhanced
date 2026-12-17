"""Check Artist Albums, All and explicit playback in the installed 4G ARM image.

The query predicate, deduplication, selection, cache release and queue dispatch
run natively. Storage, allocation, UI notifications and audio start are supplied.
"""
import argparse
import json
import struct
import unittest
from pathlib import Path

from native_fixture import DB, OUT, PLAYLIST, QUERY, Library, load_image
from verify_actions import UI, pascal

MODE = 0x14534764
# Source rows in native host album order. Another artist's earlier release
# must not change Alpha. The album year is the earliest dated matching track.
TRACKS = [
    ('Alpha', 2002, 2, 1), ('Alpha', 2001, 1, 2), ('Alpha', 0, 1, 1),
    ('Alpha', 1900, 1, 1), ('Beta', 0, 1, 1), ('Coda', 1990, 1, 2),
    ('Coda', 1991, 1, 1), ('Delta', 2001, 1, 1),
]
EXPECTED = {
    0: (['Alpha', 'Beta', 'Coda', 'Delta'], b'ZBCD', [0, 1, 2, 4, 5, 6, 7]),
    1: (['Coda', 'Alpha', 'Delta', 'Beta'], b'CZDB', [6, 5, 2, 1, 0, 7, 4]),
    2: (['Alpha', 'Delta', 'Coda', 'Beta'], b'ZDCB', [2, 1, 0, 7, 6, 5, 4]),
}


def choose(m, mode):
    if m.image[0x766b8:0x766bc] in (b'r54\0', b'r55\0', b'r56\0', b'r57\0', b'r58\0', b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
        m.write(DB + 0xb34, mode << 27)
    else:
        m.write(MODE, mode)


def artist(image):
    m = Library(image, [(name, i == 1) for i, (name, *_) in enumerate(TRACKS)], artist_filter='A')
    if m.read(0x4b0) < MODE + 4:
        raise AssertionError('artist order outside initialized state')
    m.write(UI, OUT)
    m.write(OUT + 0x48, 0x10018000 - OUT)
    m.write(OUT + 0x68, 0x6f290 - OUT)
    m.events = []
    m.hook(0x10018000, lambda: m.events.append((m.reg(1), m.reg(2))))
    m.write(UI + 0x1c, QUERY)
    m.write(QUERY + 0x44, PLAYLIST)
    m.write(QUERY + 0xa7c, 0x1000f000, 1)
    m.write(0x1000f000, PLAYLIST)
    for i, (name, year, disc, number) in enumerate(TRACKS):
        track = m.read(m.wrappers[i] + 0x20)
        # Distinct string IDs with equal text reach the native deduplicator.
        m.write(track + 0x24, i + 1, 102 if i == 3 else 101)
        m.cpu.mem_write(track + 0x7a, struct.pack('<H', year))
        m.cpu.mem_write(track + 0x84, struct.pack('<HHHH', number, 2, disc, 2))
        if name == 'Alpha':
            m.cpu.mem_write(track + 0xfd, b'Z')
    for key, name in ((101, 'A'), (102, 'B')):
        data = name.encode('utf-16le')
        at = 0x100b0000 + key * 4
        m.cpu.mem_write(at, data)
        m.strings[key] = at, data, name

    def copy():
        assert m.reg(0) - DB in (0xb0, 0xdc, 0x134, 0x18c)
        pascal(m, m.reg(2), m.strings[m.reg(1)][2])
        return 0

    m.hook(0x76c90, copy)
    m.hook(0x6e400, lambda: m.wrappers[m.reg(3)])
    m.call(0xe2dac, UI, 3)
    return m


def songs(m):
    index, size = m.read(QUERY + 0xaac), m.read(QUERY + 0xab0)
    return [m.wrappers.index(m.read(index + 4 * i)) for i in range(size)]


def play(m, row):
    dest, header = 0x1001a000, 0x1001b000
    m.write(dest + 0x24, header)
    queue, audio = [], []

    def append():
        assert m.reg(1) == dest
        queue.append(m.reg(0))
        m.cpu.mem_write(header + 0x2e, struct.pack('<H', len(queue)))
        return queue[-1]

    m.hook(0x6e400, lambda: (queue if m.reg(0) == dest else m.wrappers)[m.reg(3)])
    m.hook(0x9d92c, lambda: m.write(m.reg(1), dest) or 0)
    m.hook(0x47ea4, append)
    for pc in (0x537bc, 0xcbb54, 0xa91b0, 0xc7d44, 0xe0de4):
        m.hook(pc, lambda: 0)
    m.hook(0xa8be8, lambda: audio.append(m.reg(1)) or 0)
    assert m.call(0xc6b54, UI, row & 0xffffffff, 0) == 1
    return [m.wrappers.index(w) for w in queue], [m.wrappers.index(w) for w in audio]


class Chronology(unittest.TestCase):
    def test_album_scan_preserves_collation_and_is_local_to_each_selection(self):
        if 'album_scan_compare' not in self.symbols:
            self.skipTest('r64 album scan')
        from r52_build import BASE
        from unicorn import UC_HOOK_CODE

        def scan(image, names):
            m = Library(image, [(n, False) for n in names])
            m.instruction_limit = 2000000
            m.write(QUERY + 0x44, PLAYLIST)
            m.hook(0x6e400, lambda: m.wrappers[m.reg(3)])
            albums = m.build_index(2)
            compares = []
            m.cpu.hook_add(UC_HOOK_CODE, lambda *_: compares.append(1), begin=0x41450, end=0x41450)
            results = []
            for selected in (names[0], names[-1], names[0]):
                # New selection in the same query. Supply a fresh predicate
                # cache and let the native constructor own the entire loop.
                pascal(m, QUERY + 0x670, selected)
                m.write(QUERY + 0xaac, 0, 0)
                for w in m.wrappers:
                    m.cpu.mem_write(w + 0x1c, b'\0')
                self.assertEqual(m.call(0x4bc64, QUERY), 0)
                results.append((songs(m), [m.read(w+0x1c) & 255 for w in m.wrappers]))
            return (albums, results, m.storage_reads, m.locks), len(compares)

        reference = load_image(BASE)
        for names in (['A'] * 12 + ['B'] * 8,
                      ['Été', 'été', ' été', '東京', '東京', '', '🎵', '🎵'],
                      ['x'*40, 'x'*40, 'x'*41, 'x'*41, 'x'*20+'z'+'x'*19] * 2,
                      [f'Album {i} Single' for i in range(16)]):
            with self.subTest(first=names[0]):
                old, cost = scan(reference, names)
                new, actual = scan(self.image, names)
                self.assertEqual(new, old)
                if names[0]=='A':
                    self.assertEqual(actual, 6)
                    self.assertEqual(cost, 60)
                if names[0]=='Album 0 Single':
                    self.assertEqual(actual, cost)

    def check_albums(self, m, mode):
        names, letters, _ = EXPECTED[mode]
        self.assertEqual(m.build_index(2), names)
        index = m.read(QUERY + 0xa9c)
        self.assertEqual(bytes(m.cpu.mem_read(index + 4 * len(names), len(names))), letters)
        for i, name in enumerate(names):
            self.assertEqual(m.call(0x6e5d0, QUERY, i, OUT + 0x100), 0)
            n = m.read(OUT + 0x100) & 0xffff
            self.assertEqual(m.cpu.mem_read(OUT + 0x102, 2 * n).decode('utf-16le'), name)

    def test_new_artist_inherits_session_order_and_cached_letters(self):
        for mode in EXPECTED:
            with self.subTest(mode=mode):
                m = artist(self.image)
                choose(m, mode)
                self.check_albums(m, mode)
                self.assertEqual(m.locks.count('lock'), m.locks.count('unlock'))

    def test_switching_rebuilds_active_index_and_invalidates_songs(self):
        m = artist(self.image)
        m.call(0xe033c, UI)
        self.assertEqual(m.call(self.symbols['chrono_get'], QUERY), 0)
        for mode in (1, 2, 0):
            m.call(0xe2d40, UI)
            old_songs = m.read(QUERY + 0xaac)
            m.events.clear()
            self.assertEqual(m.call(self.symbols['chrono_set'], UI, mode), 1)
            self.assertEqual(m.call(self.symbols['chrono_get'], QUERY), mode)
            self.assertIn(old_songs, m.freed)
            self.assertEqual(m.read(QUERY + 0xaac), 0)
            self.assertEqual(m.read(UI + 0x1504), 5)
            self.assertEqual([event[1] for event in m.events], [0x3302])
            self.check_albums(m, mode)
            m.call(0xe2d40, UI)
            self.assertEqual(songs(m), EXPECTED[mode][2])
            self.assertEqual(m.read(QUERY + 0x44), PLAYLIST)

    def test_native_album_selection_and_all_resolve_the_displayed_rows(self):
        m = artist(self.image)
        choose(m, 1)
        m.call(0xe033c, UI)
        for row, expected in ((0, EXPECTED[1][2]), (1, [5, 6]), (2, [0, 1, 2]), (3, [7]), (4, [4])):
            self.assertEqual(m.call(0xc5430, UI, row), 1)
            m.call(0xe2d40, UI)
            self.assertEqual(songs(m), expected)

    def test_artist_all_queue_and_highlight_match_the_sorted_index(self):
        for mode in (1, 2):
            for row in (-1, 0, 3, 6):
                with self.subTest(mode=mode, row=row):
                    m = artist(self.image)
                    choose(m, mode)
                    m.call(0xe033c, UI)
                    self.assertEqual(m.call(0xc5430, UI, 0), 1)
                    if row >= 0:
                        m.call(0xe2d40, UI)
                    order = EXPECTED[mode][2]
                    self.assertEqual(play(m, row), (order, [order[max(0, row)]]))

    def test_rejected_request_and_allocation_failure_preserve_live_rows(self):
        for fail in (0, 1):
            m = artist(self.image)
            m.call(0xe033c, UI)
            old = m.read(QUERY + 0xa9c)
            m.events.clear()
            attempts = []

            def allocate():
                attempts.append(m.reg(0))
                return 0 if len(attempts) == fail + 1 else m.allocate()

            m.hook(0x9b8e0, allocate)
            self.assertEqual(m.call(self.symbols['chrono_set'], UI, 3), 0)
            self.assertFalse(attempts)
            self.assertEqual(m.call(self.symbols['chrono_set'], UI, 1), 0)
            self.assertEqual(m.call(self.symbols['chrono_get'], QUERY), 0)
            self.assertEqual(m.read(QUERY + 0xa9c), old)
            self.assertNotIn(old, m.freed)
            self.assertFalse(m.events)
            self.check_albums(m, 0)

    def test_song_allocation_failure_allows_retry_without_losing_album_cache(self):
        m = artist(self.image)
        choose(m, 1)
        self.check_albums(m, 1)
        old = m.read(QUERY + 0xa9c)
        allocated = []

        def allocate():
            at = 0 if len(allocated) == 1 else m.allocate()
            allocated.append(at)
            return at

        m.hook(0x9b8e0, allocate)
        ensure = self.symbols['chrono_ensure_songs']
        self.assertEqual(m.call(ensure, QUERY), 0)
        self.assertEqual(m.read(QUERY + 0xaac), 0)
        self.assertEqual(m.read(QUERY + 0xa9c), old)
        self.assertNotIn(old, m.freed)
        self.assertIn(allocated[0], m.freed)
        self.assertEqual(m.call(ensure, QUERY), 2)
        self.assertEqual(songs(m), EXPECTED[1][2])

    def test_shared_album_ids_and_unnamed_songs(self):
        m = artist(self.image)
        for i, key in enumerate((1, 1, 1, 1, 5, 6, 6, 0)):
            m.write(m.read(m.wrappers[i] + 0x20) + 0x30, key)
        m.strings[0] = 0x100bf000, b'', ''
        choose(m, 1)
        self.assertEqual(m.call(self.symbols['chrono_ensure_songs'], QUERY), 2)
        self.assertEqual(m.build_index(2), ['Coda', 'Alpha', 'Beta'])
        self.assertEqual(songs(m), [6, 5, 2, 1, 0, 4, 7])

    def test_global_albums_and_nonartist_queues_are_unchanged(self):
        m = artist(self.image)
        pascal(m, QUERY + 0x270, '')
        choose(m, 1)
        self.check_albums(m, 0)
        self.assertEqual(m.call(self.symbols['chrono_set'], UI, 2), 0)
        self.assertEqual(m.call(self.symbols['chrono_ensure_songs'], QUERY), 1)
        self.assertEqual(m.read(QUERY + 0xaac), 0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    Chronology.image = load_image(args.candidate)
    symbols = args.candidate.with_suffix('.artifacts') / 'r52-chrono-symbols.json'
    Chronology.symbols = json.loads(symbols.read_text())
    unittest.main(argv=[__file__], verbosity=2)
