"""Compare the r51 queue-cache and index shortcuts with immutable r50.

Native cache cleanup, queue copying and index construction execute ARM under
the shared ARMv4T fixture. Heap, storage, strings and locks are supplied.
Instruction counts are regression limits, not device timing.
Run repository Python outside the macOS sandbox for Unicorn JIT access.
"""
import argparse
import hashlib
from pathlib import Path
import random
import unittest

from unicorn import UC_HOOK_CODE
from unicorn import arm_const as arm

from native_fixture import Library, PLAYLIST, QUERY, load_image
from verify_playlist_cache import (BASES, QUEUE, SPECIAL, cache_machine, copied,
                                   counted, queue_machine)

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'build/ipod4g-r50-attempt-01/iPod_4.3.1.1-gapless-navigation-complete-r50.ipsw'
REFERENCE_SHA = '6fc37ae7747831b543b57a2b08ea0bd9dc7a4431db003d308e7c3bf8a3f26a28'
OWNED = [base + 4 * index for index in range(1, 39) for base in BASES] + list(SPECIAL.values())
UNUSED = list(BASES)  # index zero of each array: never read or cleared
# Native mask: (query index offset, host-initial track byte). Selectors are
# 6 Albums, 7 Artists, 9 Genres, 24 Composers and 5 playlist-entry names.
MASKS = {2: (0xa9c, 0xfd), 4: (0xa8c, 0xfc), 0x40: (0xa84, None), 0x4000000: (0xa94, 0xfe),
         0: (0xaa4, None)}
TRACK, STRING = 0x10040000, 0x10080000


def cleanup(image, values, callback=None):
    m = cache_machine(image, values, callback)
    result, cost = counted(m, 0x53478, QUEUE)
    return result, m.destroyed, bytes(m.cpu.mem_read(QUEUE, 0x400)), cost


def entry_names(m):
    """Selector 5 (mask 0): names belong to playlist entries, not tracks.

    Native 0x4a288 selects it when playlist+0xe5 has bit 7 set. Its accessor
    0x71e98 reads the string ID at entry+0x28 from the playlist's own table.
    """
    m.cpu.mem_write(PLAYLIST + 0xe5, b'\x80')
    for i, wrapper in enumerate(m.wrappers):
        m.write(wrapper + 0x28, i + 1)

    def track_at():
        assert (m.reg(0), m.reg(1), m.reg(2)) == (PLAYLIST, 5, 0)
        m.lookups += 1
        return m.wrappers[m.reg(3)]

    def string_at():
        assert m.reg(0) == PLAYLIST + 0xac
        at, data, _ = m.strings[m.reg(1)]
        m.write(m.reg(2), at)
        m.write(m.reg(3), len(data))
        m.storage_reads += 1
        return 0

    m.hook(0x6e4ac, track_at)
    m.hook(0x76af8, string_at)
    m.hook(0x98b20, lambda: None)  # string-table lock


def index(image, names, mask, hints=None):
    """Build one native index and return every observable result."""
    m = Library(image, [(name, False) for name in names])
    offset, slot = MASKS[mask]
    for i, hint in enumerate(hints or []):
        # A selector without its own host initial gets all three written, so a
        # stray track initial would change its groups.
        for at in ((slot,) if slot is not None else (0xfc, 0xfd, 0xfe)):
            m.cpu.mem_write(TRACK + i * 256 + at, bytes([hint]))
    if mask == 0:
        entry_names(m)
    hooked = [0]
    m.cpu.hook_add(UC_HOOK_CODE, lambda *args: hooked.__setitem__(0, hooked[0] + 1),
                   begin=0x4a450, end=0x4a450)
    count = [0]
    handle = m.cpu.hook_add(UC_HOOK_CODE, lambda *args: count.__setitem__(0, count[0] + 1))
    m.instruction_limit = 2000000
    if mask == 0:
        assert m.call(0x4a1d0, QUERY, 0, 0) == 0
    else:
        m.build_index(mask)
    m.cpu.hook_del(handle)
    pointer, n = m.read(QUERY + offset), m.read(QUERY + offset + 4)
    rows = [m.strings[m.read(pointer + 4 * i)][2] for i in range(n)]
    groups = bytes(m.cpu.mem_read(pointer + n * 4, n)) if n else b''
    return (rows, groups, hooked[0], m.lookups, m.storage_reads, dict(m.allocations), m.locks), count[0]


class QueueCache(unittest.TestCase):
    def same(self, values, callback=None):
        old = cleanup(self.reference, values, callback)
        new = cleanup(self.image, values, callback)
        self.assertEqual(new[:3], old[:3])
        return old, new

    def test_empty_cache_returns_zero_without_native_calls_or_writes(self):
        guards = {at: 0xabad0000 + at for at in (0, 8, 0x128, *UNUSED, 0x3ac, 0x3fc)}
        for values in ({}, guards):
            with self.subTest(guards=bool(values)):
                m = cache_machine(self.image, values)
                before = bytes(m.cpu.mem_read(QUEUE, 0x400))
                calls = []
                m.cpu.hook_add(UC_HOOK_CODE, lambda *args: calls.append(args[1]),
                               begin=0x53d7c, end=0x53d7c)
                registers = [getattr(arm, f'UC_ARM_REG_R{i}') for i in range(4, 12)]
                seeds = [0xabba0000 + i for i in range(8)]

                def seed(cpu, pc, size, context):
                    for register, value in zip(registers, seeds):
                        cpu.reg_write(register, value)

                m.cpu.hook_add(UC_HOOK_CODE, seed, begin=0x53478, end=0x53478)
                result, cost = counted(m, 0x53478, QUEUE)
                self.assertEqual((result, m.destroyed, calls), (0, [], []))
                self.assertEqual(bytes(m.cpu.mem_read(QUEUE, 0x400)), before)
                self.assertEqual([m.cpu.reg_read(r) for r in registers], seeds)
                self.assertLessEqual(cost, 200)
                self.same(values)

    def test_every_owned_word_takes_the_pinned_routine_with_identical_effects(self):
        guards = {at: 0xabad0000 + at for at in (0, 8, 0x128, *UNUSED, 0x3ac, 0x3fc)}
        self.assertEqual(len(OWNED), 156)
        for at in OWNED:
            for value in (0x13000000 + at, 1, 0x80000000):
                with self.subTest(offset=hex(at), value=hex(value)):
                    old, new = self.same({**guards, at: value})
                    self.assertEqual(new[1], [value])
                    self.assertLessEqual(new[3] - old[3], 210)

    def test_sparse_full_and_mutating_cleanup_match_r50(self):
        rng = random.Random(5101)
        for density in (1, 2, 4, 16, 64):
            for _ in range(8):
                values = {at: rng.randrange(1, 1 << 32) for at in OWNED if not rng.randrange(density)}
                for at in UNUSED:
                    if rng.randrange(2): values[at] = rng.randrange(1, 1 << 32)
                self.same(values)

        def mutate(m, value):
            if value == 0x13000000:
                for at, later in ((0x1c8 + 12, 0x13000004), (0x12c + 20, 0x13000008),
                                  (0x3a8, 0x1300000c), (0x12c + 4, 0x13000010)):
                    m.write(QUEUE + at, later)

        old, new = self.same({0x12c + 12: 0x13000000}, mutate)
        self.assertEqual(new[1], [0x13000000, 0x13000004, 0x13000008, 0x1300000c])
        full = {at: 0x13000000 + at for at in OWNED}
        old, new = self.same(full)
        self.assertEqual(len(new[1]), 156)
        self.assertLessEqual(new[3], old[3] * 1.10)
        print('cache cleanup, ARM instructions (r50, candidate):',
              dict(empty=(cleanup(self.reference, {})[3], cleanup(self.image, {})[3]),
                   full=(old[3], new[3])))

    def test_queue_copy_matches_r50_with_at_least_a_third_less_work(self):
        for reverse, album, fail in ((False, '', None), (True, '', None), (False, 'Alpha', None),
                                     (True, 'Beta', None), (False, 'Missing', None), (False, '', 2)):
            outcomes = []
            for image in (self.reference, self.image):
                m = queue_machine(image, 6, reverse, album, fail)
                m.call(0x48878, *m.copy_args)
                outcomes.append((copied(m), m.notifications, m.dirty, m.allocations_attempted,
                                 bytes(m.cpu.mem_read(QUEUE, 0x400)),
                                 bytes(m.cpu.mem_read(QUERY, 0xb00))))
            self.assertEqual(outcomes[0], outcomes[1])
        costs = {}
        for songs in (128, 2048):
            pair = []
            for image in (self.reference, self.image):
                m = queue_machine(image, songs)
                pair.append(counted(m, 0x48878, *m.copy_args)[1])
                self.assertEqual(copied(m), list(range(1, songs + 1)))
            self.assertLessEqual(pair[1], pair[0] * 0.67)
            costs[songs] = tuple(pair)
        print('queue copy, ARM instructions (r50, candidate):', costs)


class IndexShortcut(unittest.TestCase):
    NAMES = (['Alpha', 'alpha', 'Zulu', 'zebra', 'M', 'q'] +
             [c + ' title' for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'] +
             ['', ' ', ' Alpha', '#Goldrush', '(R)Evolution', '  [Éclair]', '123', '@home',
              '[bracket', '`tick', '{brace', 'Été', '東京', '😀Alpha', '℃iel', '​Alpha',
              'İstanbul', 'Łódź', 'Ɂlpha', '乁', 'Ａwide', 'A'])

    def same(self, names, mask, hints=None):
        old, old_cost = index(self.reference, names, mask, hints)
        new, new_cost = index(self.image, names, mask, hints)
        self.assertEqual(new, old)
        return old, old_cost, new_cost

    def test_every_selector_keeps_rows_groups_reads_and_allocations(self):
        for mask in MASKS:
            with self.subTest(mask=hex(mask)):
                old, _, _ = self.same(self.NAMES, mask)
                self.assertIn(b'ABCDEFGHIJKLMNOPQRSTUVWXYZ', old[1])

    def test_host_initials_keep_priority_for_their_own_selector_only(self):
        rng = random.Random(5102)
        alphabet = [0, 0, ord('#'), ord('!'), *b'ABCXYZ', 0x80, 0xff]
        for mask, (_, slot) in MASKS.items():
            for _ in range(6):
                hints = [rng.choice(alphabet) for _ in self.NAMES]
                with self.subTest(mask=hex(mask), hints=bytes(hints).hex()):
                    self.same(self.NAMES, mask, hints)
        # A hint stored for another selector must not leak into this one.
        names = [f'Name {i:02d}' for i in range(16)]
        for mask in (2, 4, 0x40, 0x4000000):
            for other in (0xfc, 0xfd, 0xfe):
                if other == MASKS[mask][1]: continue
                with self.subTest(mask=hex(mask), other=hex(other)):
                    results = []
                    for image in (self.reference, self.image):
                        m = Library(image, [(name, False) for name in names])
                        for i in range(len(names)):
                            m.cpu.mem_write(TRACK + i * 256 + other, b'Q')
                        rows = m.build_index(mask)
                        pointer, n = m.read(QUERY + MASKS[mask][0]), m.read(QUERY + MASKS[mask][0] + 4)
                        results.append((rows, bytes(m.cpu.mem_read(pointer + n * 4, n))))
                    self.assertEqual(results[0], results[1])
                    self.assertEqual(results[1][1], b'N' * 16)

    def test_entry_name_selector_ignores_every_track_initial(self):
        # Selector 5 has no host initial; track bytes must not reach it.
        names = [f'Name {i:02d}' for i in range(16)]
        results = []
        for image in (self.reference, self.image):
            m = Library(image, [(name, False) for name in names])
            for i in range(len(names)):
                m.cpu.mem_write(TRACK + i * 256 + 0xfc, b'QQQ')
            entry_names(m)
            self.assertEqual(m.call(0x4a1d0, QUERY, 0, 0), 0)
            pointer, n = m.read(QUERY + 0xaa4), m.read(QUERY + 0xaa8)
            results.append((n, bytes(m.cpu.mem_read(pointer + n * 4, n))))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[1], (16, b'N' * 16))

    def test_index_work_falls_for_ascii_names_with_bounded_fallback_cost(self):
        ascii_names = [f'{chr(65 + i % 26)}ame {i:03d}' for i in range(128)]
        other_names = [f'東京 {i:03d}' for i in range(64)] + [f'(Paren) {i:03d}' for i in range(64)]
        measured = {}
        for mask in MASKS:
            _, old, new = self.same(ascii_names, mask)
            if mask == 2: self.assertLessEqual(new - old, 2 * len(ascii_names))
            elif mask == 0: self.assertLess(new, old)
            else: self.assertLessEqual(new, old - 80 * len(ascii_names))
            _, old_other, new_other = self.same(other_names, mask)
            self.assertLessEqual(new_other - old_other, 30 * len(other_names))
            measured[hex(mask)] = dict(ascii=(old, new), fallback=(old_other, new_other))
        print('index build, ARM instructions (r50, candidate):', measured)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    args, remaining = parser.parse_known_args()
    assert hashlib.sha256(REFERENCE.read_bytes()).hexdigest() == REFERENCE_SHA, 'r50 reference pin'
    QueueCache.image = IndexShortcut.image = load_image(args.candidate)
    QueueCache.reference = IndexShortcut.reference = load_image(REFERENCE)
    unittest.main(argv=[__file__, *remaining], verbosity=2)
