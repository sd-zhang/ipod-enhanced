"""4G USB session, stopped cue and ordered-ID checks on packaged ARM."""

import argparse
import struct
import unittest
from pathlib import Path

from native_fixture import DB, HEADER, PLAYLIST, QUERY, Library, load_image
from unicorn import UC_HOOK_CODE
from unicorn import arm_const as arm
from verify_playlist_cache import HEADER as DEST
from verify_playlist_cache import QUEUE, STORAGE, counted, queue_machine
from verify_r52_queue import select_song

UI, AUDIO, OLD, ROOT = 0x10080000, 0x10084000, 0x10088000, 0x10089000


def run(m, start, end, arg):
    m.cpu.reg_write(arm.UC_ARM_REG_R4, UI)
    m.cpu.reg_write(arm.UC_ARM_REG_SP, 0x100FE000)
    m.cpu.reg_write(arm.UC_ARM_REG_R0, arg)
    m.cpu.emu_start(start, end, count=m.instruction_limit)
    assert m.cpu.reg_read(arm.UC_ARM_REG_PC) == end
    assert m.cpu.reg_read(arm.UC_ARM_REG_SP) == 0x100FE000


def observers(m, count):
    """Apple registers each playlist on the DB, then DB and query on the queue."""
    assert m.call(0x4A8DC, DB + 0x44) == 0
    for i in range(count):
        q = 0x100A0000 + i * 0x400
        m.write(q + 4, 0x706C7374, STORAGE, DB)
        m.write(q + 0x120, 0x1000 if i % 3 else 0)
        assert m.call(0x4A888, q + 0x60, 0xAA818, q) == 0
        assert m.call(0x97650, DB + 0x44, q + 0x60) == 0
    # Replace the fixture's single-listener sender with the true registration order.
    s = QUEUE + 0x2C
    assert m.call(0x4A8DC, s) == 0
    for dest, callback, context in ((DB + 0x78, 0xDA880, DB), (QUERY + 4, 0x4DF74, QUERY)):
        assert m.call(0x4A888, dest, callback, context) == 0
        assert m.call(0x97650, s, dest) == 0
    m.write(QUEUE + 4, 0x706C7374)
    m.write(QUEUE + 0xE4, 0x40)
    m.cpu.mem_write(STORAGE + 3, b"\x01")


def session(image, shuffle=False, fail_at=None, library_size=5):
    m = queue_machine(image, library_size, fail_at=fail_at)
    m.write(UI + 28, QUERY)
    m.cpu.mem_write(UI + 0x18A1, b"\x01")
    m.write(QUERY, STORAGE)
    m.write(STORAGE + 4, AUDIO)
    m.write(AUDIO, STORAGE)
    m.write(QUERY + 0x44, OLD)
    m.write(OLD, 0, 0x706C7374, STORAGE, DB)
    m.write(OLD + 0x24, ROOT)
    m.write(OLD + 0xA8, 1)
    m.write(OLD + 0xE4, 0x42 + int(shuffle))
    m.write(ROOT + 0x2C, 5 << 16)
    entries = []
    for i, k in enumerate((1, 2, 3, 1, 4)):
        t, e = OLD + 0x2000 + k * 256, OLD + 0x3000 + i * 64
        m.write(t, DB)
        m.write(t + 0x5C, 300000)
        m.write(t + 0xE0, 7, k)
        m.write(e, OLD, ROOT, e + 64 if i < 4 else 0, e - 64 if i else 0, 10 + i, 0, 0, 0, t)
        entries.append(e)
    m.write(ROOT + 0x20, entries[0], entries[-1])
    m.write(OLD + 0x268, ROOT + 256, ROOT + 512)
    m.write(ROOT + 256 + 12, 5, *entries)
    m.write(ROOT + 512 + 12, 5, *(entries[i] for i in (2, 0, 3, 4, 1)))
    m.write(AUDIO + 0x2A4, OLD, entries[3 if shuffle else 2])
    m.write(AUDIO + 0x2748, 1)
    m.write(AUDIO + 0x2768, 1)
    m.write(AUDIO + 0x2778, 157000)
    m.write(AUDIO + 0x2998, 300000)
    m.write(PLAYLIST + 4, 0x706C7374)
    m.write(QUEUE + 4, 0x706C7374)
    m.write(DEST + 0x1C, 0x100)
    m.write(QUEUE + 0xA8, 1)
    m.write(QUEUE + 0xE4, 0x40)
    del m.hooks[0x6E400]
    m.events = []

    def stop():
        m.write(AUDIO + 0x2778, 0)
        m.write(AUDIO + 0x2768, 0)
        return 0

    def drop():
        m.write(AUDIO + 0x2A4, 0, 0)
        m.write(QUERY + 0x44, 0)
        return 0

    def create():
        m.write(m.reg(1), QUEUE)
        return 0

    # Supply file metadata and external services. Apple selects the row,
    # constructs the single-track segment and sets the stopped seek state.
    m.capabilities = 8

    def metadata():
        m.write(m.read(m.cpu.reg_read(arm.UC_ARM_REG_SP) + 8), m.capabilities)
        return 0

    m.hook(0xA8620, metadata)
    m.hook(0x9D5E0, lambda: 0x10090000)
    m.hook(0x9B8E8, m.allocate)
    for a in (
        0x8B7B4,
        0x8B7DC,
        0x8B7A0,
        0x654C0,
        0xDB35C,
        0xDC2CC,
        0x43C94,
        0x78924,
        0xE19E4,
        0x43C50,
        0xD66D4,
        0xA9D50,
        0x16F738,
        0x16F86C,
        0x16F5FC,
        0xDA640,
        0x535C0,
        0x43DD0,
        0x99AFC,
        0xC7F20,
        0xE1364,
        0xD3C34,
        0x4AA98,
        0x7B06C,
        0xE1FC4,
        0x537BC,
    ):
        m.hook(a, lambda: 0)
    m.hook(0xD3734, stop)
    m.hook(0x3F7BC, drop)
    m.hook(0x9D92C, create)
    m.hook(0xE0DE4, lambda: m.events.append("refresh") or 0)
    m.hook(0xA8BE8, lambda: m.events.append("autoplay") or 1)
    observers(m, 3)
    m.snapshot = m.cursor
    return m


def reload_db(m, ids, imported=True):
    m.write(QUERY + 0xA7C, ROOT, 1)
    m.write(ROOT, PLAYLIST)
    m.write(HEADER + 0x20, m.wrappers[0] if ids else 0, m.wrappers[len(ids) - 1] if ids else 0)
    m.write(HEADER + 0x2C, len(ids) << 16)
    for i, k in enumerate(ids):
        e = m.wrappers[i]
        m.write(
            e + 4,
            HEADER,
            m.wrappers[i + 1] if i + 1 < len(ids) else 0,
            m.wrappers[i - 1] if i else 0,
        )
        t = m.read(e + 32)
        m.write(t + 0x5C, 300000)
        m.write(t + 0xE0, 7, k)
    if imported:
        run(m, 0xD3310, 0xD3314, 0)
    m.cpu.mem_write(STORAGE + 3, b"\x01")
    run(m, 0xD34EC, 0xD34F0, UI)


class Resume(unittest.TestCase):
    def capture(self, **options):
        m = session(self.image, **options)
        m.call(0x7CBC0, UI)
        run(m, 0xD3DBC, 0xD3DC8, 0)
        return m

    def test_music(self):
        for shuffle, ids, order, row, ms in (
            (False, [4, 3, 1], [1, 3, 1, 4], 1, 157000),
            (True, [4, 3, 1], [3, 1, 1, 4], 2, 157000),
            (False, [4, 2, 1], [1, 2, 1, 4], 2, 0),
            (False, [4, 3, 1, 3], [1, 1, 4], 1, 0),
        ):
            with self.subTest(shuffle=shuffle, library=ids):
                m = self.capture(shuffle=shuffle)
                reload_db(m, ids)
                self.assertEqual(m.read(QUERY + 0x44), QUEUE)
                entries = [m.call(0x6E400, QUEUE, 39, 0, i) for i in range(len(order))]
                self.assertEqual([m.read(m.read(e + 32) + 0xE4) for e in entries], order)
                self.assertEqual(m.read(AUDIO + 0x2A8), entries[row])
                self.assertEqual(m.read(AUDIO + 0x2778), ms)
                self.assertEqual(m.read(AUDIO + 0x2768), 0)
                run(m, 0xD34EC, 0xD34F0, UI)
                self.assertEqual(m.events, ["refresh"])

    def test_abort_first_failed_clone(self):
        for failed in range(3):
            m = select_song(self.image, [failed])
            self.assertEqual(m.attempts, list(range(failed + 1)))
            self.assertEqual(m.read(QUERY + 0x44), PLAYLIST)
            self.assertEqual(m.audio_requests, [])

    def test_live_observers(self):
        old = bytearray(self.image)
        struct.pack_into("<I", old, 0x9BD9C, 0xEB00AE8C)
        struct.pack_into("<I", old, 0x48090, 0xEB01FDCF)

        def trial(image, n, fault):
            m = queue_machine(image, 1)
            observers(m, n)
            calls = []

            def callback():
                calls.append((m.reg(0), m.reg(1), m.read(DB + 0x4C), m.read(QUEUE + 0x34)))
                m.write(0x100A0120, 0x1000)
                return 0

            m.hook(0x100, callback)
            if fault == "track callback":
                m.write(0x100A0490, 0x100)
            if fault == "queue callback":
                m.write(QUERY + 4 + 0x30, 0x100)
            if fault == "disabled":
                m.write(0x100A0464, 1)
            if fault == "nested":
                m.write(DB + 0x4C, 1)
                m.write(QUEUE + 0x34, 1)
            if fault == "different mask":
                result, cost = counted(m, 0x9BD40, 0x12000000, 0, 0x2000)
            else:
                result, cost = counted(m, 0x47EA4, m.wrappers[0], QUEUE, 0, 0)
            state = [
                bytes(m.cpu.mem_read(p, size))
                for p, size in (
                    (DB, 0x400),
                    (QUEUE, 0x400),
                    (QUERY, 0xB00),
                    (STORAGE, 0xB50),
                    (0x100A0000, n * 0x400),
                    (0x12000000, 256),
                    (0x11080000, 64),
                )
            ]
            return (result, calls, state, m.dirty), cost

        for fault in (
            None,
            "track callback",
            "queue callback",
            "nested",
            "disabled",
            "different mask",
        ):
            with self.subTest(fault=fault):
                n = 32 if fault is None else 3
                before, baseline = trial(bytes(old), n, fault)
                after, cost = trial(self.image, n, fault)
                self.assertTrue(before == after, fault)
                if fault and "callback" in fault:
                    self.assertEqual(len(after[1]), 1)
                if not fault:
                    print("32 playlist listeners, single append", baseline, "->", cost)
                    self.assertLess(cost * 2, baseline)

    def test_shuffle_replacement(self):
        # In [3,1,1,4,2], sync removes both occurrences of the current
        # song. 4 has Skip when shuffling, unless explicitly queued.
        for manual in (False, True):
            m = session(self.image, shuffle=True)
            if manual:
                m.cpu.mem_write(OLD + 0x3000 + 4 * 64 + 29, b"\x80")
            m.call(0x7CBC0, UI)
            run(m, 0xD3DBC, 0xD3DC8, 0)
            m.cpu.mem_write(m.read(m.wrappers[0] + 32) + 0xA6, b"\x02")
            reload_db(m, [4, 2, 3])
            current = m.read(AUDIO + 0x2A8)
            self.assertTrue(current)
            self.assertEqual(m.read(m.read(current + 32) + 0xE4), 4 if manual else 2)
            self.assertEqual(m.read(AUDIO + 0x2778), 0)

    def test_restored_shuffle_keeps_its_keys_and_stays_editable(self):
        if int(self.image[0x766B9:0x766BB]) < 68:
            self.skipTest("introduced in r68")
        for shuffle in (False, True):
            with self.subTest(shuffle=shuffle):
                m = self.capture(shuffle=shuffle)
                reload_db(m, [4, 3, 1])
                q = m.read(QUERY + 0x44)
                self.assertTrue(q)
                # r52_queue.c refuses shuffle without assigned keys (bit 1).
                self.assertEqual(m.read(q + 0xE4) & 3, 3 if shuffle else 0)
                if not shuffle:
                    continue
                count = m.read(DEST + 0x2C) >> 16
                rows = [m.call(0x6E400, q, 39, 0, i) for i in range(count)]
                keys = [m.read(e + 36) for e in rows]
                self.assertEqual(keys, sorted(keys))
                # Apple assigns new keys here unless they are already marked.
                m.hook(0x4B5CC, lambda: self.fail("restored order was shuffled again"))
                self.assertEqual(m.call(0xD0ABC, q, 0, 0), 0)
                self.assertEqual([m.read(e + 36) for e in rows], keys)

    def test_large_queue(self):
        # Distinct storage and reversed library IDs after sync. Newly
        # imported songs cannot replace the missing rows by index.
        n = 1000
        m = session(self.image, library_size=n)
        m.write(ROOT + 0x2C, n << 16)
        entries = [0x11100000 + 64 * i for i in range(n)]
        m.write(ROOT + 256 + 12, n, *entries)
        for i, e in enumerate(entries):
            t = 0x12100000 + 256 * i
            m.write(t, DB)
            m.write(t + 0x5C, 300000)
            m.write(t + 0xE0, 7, i + 1)
            m.write(e, OLD, ROOT, 0, 0, i + 1, 0, 0, 0, t)
        m.write(AUDIO + 0x2A8, entries[719])
        m.call(0x7CBC0, UI)
        run(m, 0xD3DBC, 0xD3DC8, 0)
        reload_db(m, list(range(1100, 100, -1)))
        self.assertEqual(m.read(DEST + 0x2C) >> 16, 900)
        self.assertEqual(m.read(AUDIO + 0x2A8), m.call(0x6E400, QUEUE, 39, 0, 619))
        self.assertEqual(m.read(AUDIO + 0x2778), 157000)
        self.assertEqual(m.freed.count(m.snapshot), 1)

    def test_play_request(self):
        for seekable, elapsed, expected in ((8, 157000, 157000), (0, 157000, 0), (8, 300000, 0)):
            m = session(self.image)
            m.write(AUDIO + 0x2778, elapsed)
            m.capabilities = seekable
            m.call(0x7CBC0, UI)
            run(m, 0xD3DBC, 0xD3DC8, 0)
            reload_db(m, [4, 3, 1])
            e = m.read(AUDIO + 0x2A8)
            self.assertTrue(e)
            self.assertEqual(m.events, ["refresh"])
            self.assertEqual(m.freed.count(m.snapshot), 1)
            # Explicit Play on the same entry, through the native selection
            # path to the actual request builder at the gapless boundary.
            del m.hooks[0xA8BE8]
            for i, x in enumerate((AUDIO, e, 0)):
                m.cpu.reg_write(arm.UC_ARM_REG_R0 + i, x)
            m.cpu.emu_start(0xA8BE8, 0xA7E20, count=50000)
            self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_PC), 0xA7E20)
            self.assertEqual(m.read(m.cpu.reg_read(arm.UC_ARM_REG_SP) + 8), expected)

    def test_skip_and_cleanup(self):
        for case in (
            "missing",
            "podcast",
            "oversize",
            "allocation",
            "bad shuffle",
            "ambiguous",
            "foreign",
        ):
            with self.subTest(case=case):
                m = session(self.image, shuffle=True)
                t = OLD + 0x2100
                if case == "missing":
                    m.write(t + 0xE0, 0, 0)
                if case == "podcast":
                    m.cpu.mem_write(t + 0xA6, b"\x01")
                if case == "oversize":
                    m.write(ROOT + 0x2C, 16385 << 16)
                if case == "allocation":
                    m.hook(0x9B8E0, lambda: 0)
                if case == "bad shuffle":
                    m.write(ROOT + 512 + 16, OLD + 0x3000)
                if case == "ambiguous":
                    m.write(t + 256 + 0xE0, 7, 1)
                if case == "foreign":
                    m.write(AUDIO + 0x2A4, PLAYLIST)
                m.call(0x7CBC0, UI)
                run(m, 0xD3DBC, 0xD3DC8, 0)
                reload_db(m, [1, 2, 3, 4])
                self.assertFalse(m.read(QUERY + 0x44) or m.events)
                if m.cursor != m.snapshot:
                    self.assertEqual(m.freed.count(m.snapshot), 1)

    def test_no_stale_replay(self):
        for case in ("no disk", "new selection", "changed snapshot", "failed cue", "retry"):
            with self.subTest(case=case):
                m = session(self.image)
                m.call(0x7CBC0, UI)
                if case != "no disk":
                    run(m, 0xD3DBC, 0xD3DC8, 0)
                if case == "new selection":
                    m.write(QUERY + 0x44, PLAYLIST)
                if case == "changed snapshot":
                    m.write(m.snapshot, 1)
                if case == "failed cue":
                    m.hook(0xA8620, lambda: 1)
                if case == "retry":
                    m.call(0x7CBC0, UI)
                reload_db(m, [1, 2, 3, 4])
                self.assertEqual(m.read(QUERY + 0x44), PLAYLIST if case == "new selection" else 0)
                self.assertFalse(m.read(AUDIO + 0x2A8) or m.events)
                self.assertEqual(m.freed.count(m.snapshot), 1)

    def test_player_changed_during_cue(self):
        m = self.capture()
        released = []
        m.hook(0x537BC, lambda: released.append(m.reg(0)) or 0)

        def new_selection():
            m.write(QUERY + 0x44, PLAYLIST)
            m.write(AUDIO + 0x2A4, PLAYLIST, m.wrappers[0])
            m.write(AUDIO + 0x2778, 1000)
            return 0

        m.hook(0xE1FC4, new_selection)
        reload_db(m, [1, 2, 3, 4])
        self.assertEqual(m.read(QUERY + 0x44), PLAYLIST)
        self.assertEqual(m.read(AUDIO + 0x2778), 1000)
        self.assertEqual(m.events, [])
        self.assertEqual(released, [])
        self.assertEqual(m.freed.count(m.snapshot), 1)

    def test_failed_or_empty(self):
        for ids, imported, fail in (([2], True, None), ([3], False, None), ([1, 3, 4], True, 1)):
            m = self.capture(fail_at=fail)
            reload_db(m, ids, imported)
            self.assertFalse(m.read(QUERY + 0x44) or m.read(AUDIO + 0x2A8) or m.events)

            self.assertEqual(m.freed.count(m.snapshot), 1)

    def test_ordered_ids(self):
        def sort(image, ids, selector):
            m = Library(image, [])
            m.instruction_limit = 2000000
            m.write(PLAYLIST, 0, 0x706C7374, DB, DB)
            table = 0x10040000
            entries = [0x10050000 + i * 64 for i in range(len(ids))]
            m.write(table + 12, len(ids), *entries)
            for i, e in enumerate(entries):
                m.write(e + 16, ids[i])
                m.write(e + 36, len(ids) - i)
            hits = []
            m.cpu.hook_add(UC_HOOK_CODE, lambda *a: hits.append(1), begin=0xB2054, end=0xB2054)
            result, count = counted(m, 0xD1EDC, PLAYLIST, table, selector)
            return (
                (result, m.locks, [m.read(table + 16 + 4 * i) for i in range(len(ids))]),
                count,
                len(hits),
            )

        old = bytearray(self.image)
        struct.pack_into("<I", old, 0xD1F44, 0xEBFF8042)
        for ids, selector, skip in (
            ([3, 2, 1], 4, False),
            ([1, 1, 2], 4, False),
            ([1, 3, 2], 4, False),
            ([0x80000000, 1], 4, False),
            ([1, 2, 3], 2, False),
            ([1], 4, False),
            ([1, 0x80000000, 0xFFFFFFFF], 4, True),
            (range(1, 1001), 4, True),
        ):
            with self.subTest(ids=ids, selector=selector):
                before, baseline, native_hits = sort(bytes(old), ids, selector)
                after, cost, hits = sort(self.image, ids, selector)
                self.assertEqual(before, after)
                self.assertEqual(hits, 0 if skip else native_hits)
                if skip:
                    self.assertLess(cost, baseline)
                if len(ids) == 1000:
                    print("4G ordered ID index, 1000 rows", baseline, "->", cost, "instructions")
                    self.assertLess(cost * 10, baseline)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("candidate", type=Path)
    Resume.image = load_image(p.parse_args().candidate)
    unittest.main(argv=["verify_usb_resume"], verbosity=2)
