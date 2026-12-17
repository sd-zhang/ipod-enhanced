"""Run the 4G queue guard and editing paths under ARMv4T Unicorn.

The native queue links, notifications, traversal and deletion run on synthetic
library records. Storage allocation, locking, audio start and UI refresh use
supplied services. No hardware playback or disk latency is measured.
"""
import argparse
import json
import struct
import unittest
from pathlib import Path

from native_fixture import DB, PLAYLIST, QUERY, load_image
from verify_actions_playback import NEW_QUEUE, QUEUE_HEADER, UI, playback_machine
from verify_playlist_cache import CLONES, HEADER, QUEUE, STORAGE, copied, counted, queue_machine


def select_song(image, failed=(), *, wrong_track=False, create_error=False):
    """Songs Center through the script VM including native entry allocation."""
    m = playback_machine(image, 2075)
    dest, header = NEW_QUEUE, QUEUE_HEADER
    m.write(dest + 0xc, DB)
    m.write(PLAYLIST + 0xc, DB)
    m.write(dest + 8, 0x1001c000)
    m.write(header, dest)
    for i, wrapper in enumerate(m.wrappers):
        m.write(wrapper + 0x10, i + 1)
    assert m.call(0x4a8dc, dest + 0x2c) == 0
    assert m.call(0x4a888, QUERY + 4, 0x4df74, QUERY) == 0
    assert m.call(0x97650, dest + 0x2c, QUERY + 4) == 0
    del m.hooks[0x47ea4]
    m.deleted, m.attempts = [], []

    def allocate():
        assert m.reg(0) == dest
        index = len(m.attempts)
        m.attempts.append(index)
        if index in failed:
            return 0
        at = 0x10070000 + index * 64
        m.write(at, dest)
        m.write(at + 0x10, 10000 + index)
        return at

    def lookup():
        source, row = m.reg(0), m.reg(3)
        if source == PLAYLIST:
            return m.wrappers[row]
        assert source == dest
        item = m.read(header + 0x20)
        if wrong_track:
            return item
        while item and row:
            item = m.read(item + 8)
            row -= 1
        return item

    m.hook(0x9dbcc, allocate)
    m.hook(0xcdde8, lambda: 0)
    m.hook(0x6e400, lookup)
    m.hook(0xa8be8, lambda: m.audio_requests.append(m.reg(1)) or 0)
    m.hook(0x537bc, lambda: m.deleted.append(m.reg(0)) or 0)
    if create_error:
        def create():
            if create_error == 'listener':
                m.write(m.reg(1), dest)
            return -108
        m.hook(0x9d92c, create)
    m.call(0xe2d40, UI)
    m.run(2075)
    m.run(2076, m.event)
    return m


class SongSelection(unittest.TestCase):
    def test_every_partial_copy_preserves_playing_queue(self):
        for mask in range(8):
            with self.subTest(mask=mask):
                failed = [i for i in range(3) if mask & (1 << i)]
                m = select_song(self.image, failed)
                self.assertEqual([m.read(x + 0x18) for x in m.audio_requests], [] if failed else [2])
                self.assertEqual(m.read(QUERY + 0x44), PLAYLIST if failed else NEW_QUEUE)
                self.assertEqual(m.deleted, [NEW_QUEUE if failed else PLAYLIST])

    def test_wrong_selected_identity_and_create_error(self):
        for fault in ('wrong_track', 'create_error', 'listener'):
            with self.subTest(fault=fault):
                m = select_song(self.image, wrong_track=fault == 'wrong_track',
                                create_error=fault if fault != 'wrong_track' else False)
                self.assertEqual(m.audio_requests, [])
                self.assertEqual(m.read(QUERY + 0x44), PLAYLIST)
                self.assertEqual(m.deleted, [] if fault == 'create_error' else [NEW_QUEUE])


AUDIO, ROWS, INDEX, OUT = 0x10080000, 0x10088000, 0x10089000, 0x1008a000
HANDOFF = 0x1452f030


def live_queue(image, size=5, shuffle=None, reverse=False, current=1):
    m = queue_machine(image, size)
    m.cpu.mem_map(0x1452f000, 0x1000)
    for list_ in (QUEUE, PLAYLIST):
        m.write(list_ + 4, 0x706c7374, STORAGE)
    m.write(PLAYLIST + 0xa8, 1)
    m.write(QUEUE + 0xa8, 1)
    m.cpu.mem_write(HEADER + 0x1d, b'\x01')  # native root item is a folder
    m.write(QUERY, STORAGE)
    m.write(STORAGE + 4, AUDIO)
    m.write(UI + 0x1c, QUERY)
    m.write(QUERY + 0x44, QUEUE)
    m.write(QUERY + 0xa7c, ROWS, 2)
    m.write(ROWS, PLAYLIST, PLAYLIST)
    m.write(QUERY + 0xaac, INDEX, size)
    m.write(INDEX, *m.wrappers)
    for i, wrapper in enumerate(m.wrappers):
        m.write(m.read(wrapper + 0x20) + 0x20, wrapper, i + 1, 1)
        m.write(m.read(wrapper + 0x20) + 0x5c, 60000)
    m.call(0x48878, *m.copy_args)
    del m.hooks[0x6e400]
    m.items = []
    item = m.read(HEADER + 0x20)
    while item:
        m.items.append(item)
        item = m.read(item + 8)
    assert len(m.items) == size
    m.write(AUDIO, STORAGE)
    m.write(AUDIO + 0x2a4, QUEUE, m.items[current])
    m.write(AUDIO + 0x2768, 1)
    m.write(QUEUE + 0xe4, 0x40 | (3 if shuffle else 0) | (0x200 if reverse else 0))
    if shuffle:
        assert sorted(shuffle) == list(range(size))
        for i, which in enumerate(shuffle):
            m.write(m.items[which] + 0x24, i)
    m.write(HANDOFF + 44, 24, m.items[-1], 42)
    m.write(STORAGE + 0xb54, 42)
    m.requests, m.released, m.refreshed = [], [], []
    m.hook(0xa8be8, lambda: m.requests.append((m.reg(0), m.reg(1), m.reg(2))) or 0)
    m.hook(0x53634, lambda: m.released.append(m.reg(1)) or 0)
    m.hook(0xe0de4, lambda: m.refreshed.append(m.reg(0)) or 0)
    m.hook(0xcb554, lambda: 0)
    m.hook(0x9bd40, lambda: 0)
    m.hook(0x9b6fc, m.free)
    m.hook(0x76c90, lambda: write_string(m))
    m.locks.clear()
    return m


def write_string(m):
    assert m.reg(0) - DB in (0xb0, 0xdc, 0x134)
    data = m.strings[m.reg(1)][1]
    m.cpu.mem_write(m.reg(2), struct.pack('<H', len(data) // 2) + data)
    return 0


def ordered(m):
    size = m.read(HEADER + 0x2c) >> 16
    return [m.read(m.call(0x6e400, QUEUE, 39, 0, row) + 0x18) for row in range(size)]


class QueueView(unittest.TestCase):
    def invoke(self, m, name, *args):
        if name == 'command':
            kind, row, op = args
            token = self.invoke(m, 'token', kind, row) if op else 0
            args = (*args, token, 0)
        result = m.call(self.symbols['queue_' + name], UI, *args)
        self.assertEqual(m.locks.count('lock'), m.locks.count('unlock'))
        return result

    def test_order_rank_duration_and_jump(self):
        for shuffle, reverse, expected in ((None, False, 1), (None, True, 3),
                                           ([3, 2, 1, 4, 0], False, 2)):
            with self.subTest(shuffle=shuffle, reverse=reverse):
                m = live_queue(self.image, shuffle=shuffle, reverse=reverse)
                self.assertEqual(self.invoke(m, 'count'), 5)
                self.assertEqual(self.invoke(m, 'current'), expected)
                if self.image[0x766b8:0x766bc] not in (b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
                    self.assertEqual(self.invoke(m, 'stats', OUT), 4 - expected)
                    self.assertEqual(m.read(OUT), 4 - expected)
                source = shuffle if shuffle else list(range(5))[::(-1 if reverse else 1)]
                for row, idx in enumerate(source):
                    self.assertEqual(self.invoke(m, 'title', row, OUT), 1)
                    size = m.read(OUT) & 0xffff
                    mark = '> '.encode('utf-16le') if idx == 1 and 'queue_speaker' not in self.symbols else b''
                    self.assertEqual(bytes(m.cpu.mem_read(OUT + 2, 2 * size)), mark + m.strings[idx + 1][1])
                self.assertEqual(self.invoke(m, 'title', 5, OUT), 0)
                self.assertEqual(m.read(OUT) & 0xffff, 0)
                self.assertEqual(self.invoke(m, 'command', 3, expected, 0), 1)
                self.assertEqual(m.requests, [])
                self.assertEqual(self.invoke(m, 'command', 3, 0, 0), 1)
                self.assertEqual(m.requests, [(AUDIO, m.items[source[0]], 0)])
                self.assertEqual(m.refreshed, [UI])

    def test_marker_is_a_single_lookup_even_with_duplicate_titles(self):
        m = live_queue(self.image)
        # Row 3 and row 1 both have the title "Beta". Mark only the live item.
        self.assertEqual(self.invoke(m, 'title', 3, OUT), 1)
        self.assertEqual(m.read(OUT + 2) & 0xffff, ord('B'))
        self.assertEqual(self.invoke(m, 'current'), 1)
        _, rank_cost = counted(m, self.symbols['queue_current'], UI)
        m.hook(0x7205c, lambda: self.fail('title looked up the current rank'))
        _, title_cost = counted(m, self.symbols['queue_title'], UI, 1, OUT)
        prefix = 0x00650042 if 'queue_speaker' in self.symbols else 0x0020003e
        self.assertEqual(m.read(OUT + 2), prefix)
        print('Playing row native instructions, title and separate rank', title_cost, rank_cost)
        m.write(AUDIO + 0x2a8, m.items[3])
        self.assertEqual(self.invoke(m, 'title', 3, OUT), 1)
        self.assertEqual(m.read(OUT + 2), prefix)
        self.assertEqual(self.invoke(m, 'title', 1, OUT), 1)
        self.assertEqual(m.read(OUT + 2) & 0xffff, ord('B'))

    def test_active_audio_observer_preserves_current_on_future_deletion(self):
        m = live_queue(self.image)
        self.assertEqual(m.call(0x4a888, AUDIO + 0x26c, 0xa8708, AUDIO), 0)
        self.assertEqual(m.call(0x97650, QUEUE + 0x2c, AUDIO + 0x26c), 0)
        m.hook(0xa92d8, lambda: self.fail('active playback stopped'))
        m.hook(0xdf794, lambda: self.fail('audio observer detached'))
        m.hook(0xe1fc4, lambda: 0)
        self.assertEqual(self.invoke(m, 'command', 3, 2, 4), 1)
        self.assertEqual(m.released, [m.items[2]])
        self.assertEqual(m.read(AUDIO + 0x2a8), m.items[1])
        self.assertEqual(m.requests, [])

    def test_preserve_transport_on_edits(self):
        m = live_queue(self.image)
        before = m.read(AUDIO + 0x2a8)
        self.assertEqual(self.invoke(m, 'command', 0, 3, 1), 1)
        self.assertEqual(copied(m), [1, 2, 4, 3, 4, 5])
        self.assertEqual(self.invoke(m, 'command', 0, 0, 2), 1)
        self.assertEqual(copied(m), [1, 2, 4, 3, 4, 5, 1])
        self.assertEqual(self.invoke(m, 'command', 3, 5, 3), 1)
        self.assertEqual(copied(m), [1, 2, 5, 4, 3, 4, 1])
        self.assertEqual(self.invoke(m, 'command', 3, 5, 4), 1)
        self.assertEqual(m.released, [m.items[3]])
        self.assertEqual(copied(m), [1, 2, 5, 4, 3, 1])
        self.assertEqual(self.invoke(m, 'command', 3, 2, 5), 1)
        self.assertEqual(copied(m), [1, 2])
        self.assertEqual(m.requests, [])
        self.assertEqual(m.read(AUDIO + 0x2a8), before)
        self.assertEqual(m.read(AUDIO + 0x2768), 1)
        self.assertEqual([m.read(HANDOFF + i) for i in (44, 48, 52)], [0, 0, 0])

    def test_edit_requires_the_staged_selection_and_order(self):
        m = live_queue(self.image)
        token = self.invoke(m, 'token', 3, 3)
        for expected in (0, self.invoke(m, 'token', 3, 4)):
            self.assertEqual(m.call(self.symbols['queue_command'], UI, 3, 3, 4, expected, 0), 0)
        for i, item in enumerate(m.items):
            m.write(item + 0x24, i)
        m.write(QUEUE + 0xe4, 0x43)
        self.assertNotEqual(self.invoke(m, 'token', 3, 3), token)
        self.assertEqual(m.call(self.symbols['queue_command'], UI, 3, 3, 4, token, 0), 0)
        self.assertEqual(copied(m), [1, 2, 3, 4, 5])
        self.assertEqual(m.read(HANDOFF + 44), 24)

    def test_shuffled_insert_move_remove_and_clear(self):
        m = live_queue(self.image, shuffle=[4, 1, 2, 0, 3])
        self.assertEqual(ordered(m), [5, 2, 3, 1, 4])
        for args, order in (
                ((0, 3, 1), [5, 2, 4, 3, 1, 4]),
                ((0, 2, 2), [5, 2, 4, 3, 1, 4, 3]),
                ((3, 4, 3), [5, 2, 1, 4, 3, 4, 3]),
                ((3, 5, 4), [5, 2, 1, 4, 3, 3]),
                ((3, 2, 5), [5, 2])):
            self.assertEqual(self.invoke(m, 'command', *args), 1)
            self.assertEqual(ordered(m), order)
        self.assertEqual(m.read(AUDIO + 0x2a8), m.items[1])
        self.assertEqual(m.requests, [])

    def test_playlist_and_album_are_atomic(self):
        for kind, row, added in ((2, 0, [1, 2, 3, 4, 5]), (1, 1, [1, 3, 5])):
            for operation in (1, 2):
                for fail in (*range(len(added)), None):
                    with self.subTest(kind=kind, op=operation, fail=fail):
                        m = live_queue(self.image)
                        m.write(QUERY + 0xa9c, INDEX + 0x800, 2)
                        m.write(INDEX + 0x800, 1, 2)
                        for i, wrapper in enumerate(m.wrappers):
                            m.write(m.read(wrapper + 0x20) + 0x30, 1 + i % 2)
                        m.hook(0x6e400, lambda: m.wrappers[m.reg(3)] if m.reg(0) == PLAYLIST
                               else m.items[m.reg(3)])
                        allocator = m.hooks[0x9dbcc]
                        if fail is not None:
                            m.hook(0x9dbcc, lambda: 0 if len(m.allocations_attempted) == 5 + fail
                                   else allocator())
                        before = bytes(m.cpu.mem_read(QUERY, 0xb00))
                        self.assertEqual(self.invoke(m, 'command', kind, row, operation), int(fail is None))
                        expected = [1, 2, 3, 4, 5]
                        if fail is None:
                            pos = 2 if operation == 1 else 5
                            expected[pos:pos] = added
                        self.assertEqual(copied(m), expected)
                        self.assertEqual(bytes(m.cpu.mem_read(QUERY, 0xb00)), before)
                        self.assertEqual(m.requests, [])

    def test_guard_invalid_shared_current_and_handoff(self):
        for at, value in ((QUERY + 0x48, QUEUE), (ROWS, QUEUE), (QUEUE + 0xe4, 0),
                          (AUDIO + 0x2a4, PLAYLIST), (AUDIO + 0x2748, 2),
                          (HANDOFF + 32, 1), (HANDOFF + 56, 1)):
            with self.subTest(address=hex(at)):
                m = live_queue(self.image)
                m.write(at, value)
                for args in ((0, 0, 1), (3, 3, 4), (3, 2, 5)):
                    self.assertEqual(self.invoke(m, 'command', *args), 0)
                self.assertEqual(copied(m), [1, 2, 3, 4, 5])
        m = live_queue(self.image)
        for args in ((3, 1, 3), (3, 1, 4), (3, 5, 0), (0, 5, 1), (1, 0, 1), (2, 1, 2)):
            self.assertEqual(self.invoke(m, 'command', *args), 0)
        self.assertEqual(copied(m), [1, 2, 3, 4, 5])
        before = self.invoke(m, 'token', 3, 3)
        self.assertNotEqual(before, 0)
        m.write(AUDIO + 0x2a8, m.items[2])
        self.assertNotEqual(self.invoke(m, 'token', 3, 3), before)
        # A completed handoff leaves a stale dispatch cookie until the next
        # EOF. The live phase and wake cookie have both cleared.
        m.write(HANDOFF + 60, 1)
        self.assertEqual(self.invoke(m, 'command', 0, 0, 1), 1)

    def test_large_queue_final_row_and_duration(self):
        m = live_queue(self.image)
        # The 4G root has a 16-bit count and a native prebuilt pointer array.
        # Populate those structures with duplicate tracks to isolate UI bounds.
        size = 16385
        vector = 0x11200000
        m.write(HEADER + 0x2c, size << 16)
        m.write(QUEUE + 0x268, vector)
        m.write(vector, 0, size, size * 4 + 20, size)
        m.write(vector + 0x10, *([m.items[0]] * (size - 1)), m.items[3])
        self.assertEqual(self.invoke(m, 'count'), size)
        self.assertEqual(self.invoke(m, 'title', size - 1, OUT), 1)
        self.assertEqual(bytes(m.cpu.mem_read(OUT + 2, 8)), m.strings[4][1])
        self.assertEqual(self.invoke(m, 'title', size, OUT), 0)
        m = live_queue(self.image)
        m.write(m.read(m.items[2] + 0x20) + 0x5c, 0x7fffffff, 90000, 210000)
        for i in (3, 4):
            m.write(m.read(m.items[i] + 0x20) + 0x5c, 0x7fffffff)
        if self.image[0x766b8:0x766bc] in (b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
            self.assertNotIn('queue_stats', self.symbols)
            self.assertEqual(self.invoke(m, 'count'), 5)
        else:
            self.assertEqual(self.invoke(m, 'stats', OUT), 3)
            self.assertEqual(m.read(OUT), (120000 + 2 * 0x7fffffff + 59999) // 60000)

    def test_album_respects_artist_and_preexisting_filters(self):
        m = live_queue(self.image)
        m.write(QUERY + 0xa9c, INDEX + 0x800, 2)
        m.write(INDEX + 0x800, 1, 2)
        m.write(m.read(m.wrappers[2] + 0x20) + 0x28, 2)
        m.write(m.read(m.wrappers[4] + 0x20) + 0x28, 2)
        m.cpu.mem_write(QUERY + 0x270, b'\x04\0' + m.strings[2][1])
        m.hook(0x6e400, lambda: m.wrappers[m.reg(3)] if m.reg(0) == PLAYLIST
               else m.items[m.reg(3)])
        self.assertEqual(self.invoke(m, 'command', 1, 1, 1), 1)
        self.assertEqual(copied(m), [1, 2, 3, 5, 3, 4, 5])
        self.assertEqual(m.read(QUERY + 0x670), 0)

    def test_album_metadata_read_error_and_missing_index_are_atomic(self):
        for fault in ('lookup', 'text'):
            m = live_queue(self.image)
            m.write(QUERY + 0xa9c, INDEX + 0x800, 2)
            m.write(INDEX + 0x800, 1, 2)
            def lookup():
                if m.reg(0) == QUEUE:
                    return m.items[m.reg(3)]
                return 0 if fault == 'lookup' and m.reg(3) == 2 else m.wrappers[m.reg(3)]
            m.hook(0x6e400, lookup)
            if fault == 'text':
                m.hook(0x76af8, lambda: -108 if m.reg(1) == 3 else m.string_at())
            self.assertEqual(self.invoke(m, 'command', 1, 1, 1), 0)
            self.assertEqual(copied(m), [1, 2, 3, 4, 5])
            self.assertEqual(m.released, [])

    def test_index_and_snapshot_allocation_failure_keep_queue_intact(self):
        for fault in (0, 1, 2):
            m = live_queue(self.image)
            attempts = []
            def allocate():
                attempts.append(m.reg(0))
                return 0 if len(attempts) - 1 == fault else m.allocate()
            m.hook(0x9b8e0, allocate)
            self.assertEqual(self.invoke(m, 'command', 0, 1, 1), 0)
            self.assertEqual(copied(m), [1, 2, 3, 4, 5])
            self.assertEqual(m.released, [])

    def test_skip_both_directions_album_shuffle_and_explicit_override(self):
        m = live_queue(self.image, shuffle=[0, 1, 2, 3, 4])
        for i in (0, 2):
            m.cpu.mem_write(m.read(m.items[i] + 0x20) + 0xa6, b'\x02')
        ahead, back = 0xa82c0, 0xa8430
        current_id = m.read(m.items[1] + 0x10)
        self.assertEqual(m.call(ahead, AUDIO, QUEUE, current_id, 0), m.items[3])
        self.assertEqual(m.call(back, AUDIO, QUEUE, current_id, 0), 0)
        if self.image[0x766b8:0x766bc] not in (b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
            self.assertEqual(self.invoke(m, 'stats', OUT), 2)
        self.assertEqual(self.invoke(m, 'title', 2, OUT), 1)
        self.assertEqual(m.read(OUT + 2), 0x0020002d)
        m.cpu.mem_write(STORAGE + 0x92, b'\x01')
        self.assertEqual(m.call(ahead, AUDIO, QUEUE, current_id, 0), m.items[2])
        self.assertEqual(m.call(back, AUDIO, QUEUE, current_id, 0), m.items[0])
        m.cpu.mem_write(STORAGE + 0x92, b'\0')
        self.assertEqual(self.invoke(m, 'command', 0, 2, 1), 1)
        self.assertEqual(m.call(ahead, AUDIO, QUEUE, current_id, 0), m.read(m.items[1] + 8))

    def test_initial_shuffle_skips_flagged_but_explicit_choice_wins(self):
        for row, expected in ((0xffffffff, 1), (0, 0)):
            m = live_queue(self.image, shuffle=[0, 1, 2, 3, 4])
            m.cpu.mem_write(m.read(m.items[0] + 0x20) + 0xa6, b'\x02')
            m.write(QUERY + 0x48, QUEUE)
            m.hook(0x6bdac, lambda: QUEUE)
            m.hook(0xe0d28, lambda: 0)
            m.hook(0xa91b0, lambda: 0)
            self.assertEqual(m.call(0xa7168, QUERY, row, 0), 0)
            self.assertEqual(m.requests, [(AUDIO, m.items[expected], 1)])

    def test_indexed_copy_cost_preserves_listeners_and_dirty_calls(self):
        costs, outcomes = [], []
        for indexed, warm in ((False, False), (False, True), (True, True)):
            m = queue_machine(self.image, 2048)
            m.write(QUERY + 0xaac, INDEX, len(m.wrappers))
            m.write(INDEX, *m.wrappers)
            if warm:
                # 4e028 normally remembers each accepted item after the UI
                # publishes its visible index. Compare that case as well.
                for wrapper in m.wrappers:
                    m.cpu.mem_write(wrapper + 0x1c, b'\x01')
            source = m.hooks[0x6e400]
            m.hook(0x6e400, lambda: source() if m.reg(0) == PLAYLIST else CLONES + m.reg(3) * 64)
            if indexed:
                item, cost = counted(m, self.symbols['queue_copy'], *m.copy_args, 17)
                self.assertEqual(m.read(item + 0x18), 18)
            else:
                _, cost = counted(m, 0x48878, *m.copy_args)
            self.assertEqual(copied(m), list(range(1, 2049)))
            outcomes.append((m.notifications, m.dirty, m.allocations_attempted))
            costs.append(cost)
        self.assertEqual(outcomes[0], outcomes[1])
        self.assertEqual(outcomes[1], outcomes[2])
        print('2048-song instructions, native cold/warm and visible index', costs)
        self.assertLess(costs[2], min(costs[:2]))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    args, remaining = parser.parse_known_args()
    SongSelection.image = load_image(args.candidate)
    QueueView.image = SongSelection.image
    QueueView.symbols = json.loads((args.candidate.with_suffix('.artifacts') / 'r52-queue-symbols.json').read_text())
    unittest.main(argv=[__file__, *remaining], verbosity=2)
