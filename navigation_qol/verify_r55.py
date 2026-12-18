"""4G r55 native UI regressions. Supply hardware, storage and notifications."""
import json
import struct
import sys
import unittest
from pathlib import Path

from native_fixture import DB, PLAYLIST, QUERY, load_image
from verify_actions import pascal
from verify_actions_playback import UI, playback_machine
from verify_playlist_cache import copied
from verify_r52_chrono import choose, songs
from verify_r52_queue import QUEUE, live_queue
from verify_r52_ui import screen
from verify_r54 import RENDERER, action, done, item, rows, search, select, strip, turn

OTG = 0x10072000


def press(m, key=0x6f):
    m.run(m.binding(3, key) >> 2, m.event)


def hold(m):
    m.run(m.binding(2, 0x6f) >> 2, m.event)
    assert m.binding(3, 0x6f) >> 2 == 1888
    press(m)
    assert screen(m) == 2567


def artist_songs(image, mode):
    m = playback_machine(image, 2075)
    m.hook(0xe24d0, lambda: 0)
    m.hook(m.method_address(26, 0xe4), lambda: 0)
    m.write(0x1041a218, 1)
    m.hook(0x64a48, lambda: RENDERER)
    m.hook(m.method_address(3, 0xaf), lambda: 0)
    for i, w in enumerate(m.wrappers):
        track = m.read(w + 0x20)
        m.write(track + 0x24, i+1, 1)
        m.cpu.mem_write(track + 0x7a, struct.pack('<H', (2005, 2000, 2002)[i]))
        m.write(w, PLAYLIST)
        m.write(w + 0x10, i+1)
    pascal(m, QUERY + 0x270, 'A')
    m.call(0xe2dac, UI, 3)
    choose(m, mode)
    m.call(0xe033c, UI)
    assert m.call(0xc5430, UI, 0)
    m.call(0xe2d40, UI)
    m.run(2075)
    m.write(QUERY + 0x48, OTG)
    for obj in (OTG, PLAYLIST):
        m.write(obj + 4, 0x706c7374)
        m.write(obj + 0xc, DB)
    m.write(OTG + 0x24, OTG + 0x900)
    m.cloned = []

    def clone():
        assert (m.reg(1), m.reg(2), m.reg(3)) == (OTG, 0, 0)
        assert m.locks[-1] == 'lock'
        m.cloned.append(m.wrappers.index(m.reg(0)))
        return OTG + 0x500

    m.hook(0x47ea4, clone)
    m.cpu.mem_write(DB + 0xb46, b'\0')
    return m


def hold_song(m, row):
    select(m, row)
    m.hook(m.method_address(3, 0xaa), lambda: row)
    hold(m)


def from_search(image):
    m = search(image)
    if strip(image):
        turn(m, 1)
    press(m)
    select(m, 0)
    if strip(image):
        done(m)
    else:
        press(m)
    assert item(m, 0) == 'B - B'
    hold(m)
    m.run(2571, m.event)
    assert screen(m) == 2075
    return m


class Shortcuts(unittest.TestCase):
    def test_artist_all_adds_the_highlighted_song_in_each_order(self):
        for mode, order in enumerate(([0, 1, 2], [1, 2, 0], [0, 2, 1])):
            with self.subTest(mode=mode):
                m = artist_songs(self.image, mode)
                self.assertEqual(songs(m), order)
                for row in range(3):
                    hold_song(m, row)
                    m.run(2568, m.event)
                    self.assertEqual(screen(m), 2075)
                self.assertEqual(m.cloned, order)
                self.assertEqual(m.cpu.mem_read(DB + 0xb46, 1), b'\1')
                self.assertEqual(m.locks.count('lock'), m.locks.count('unlock'))
                self.assertFalse(m.audio_requests)

    def test_failed_artist_add_preserves_playlist(self):
        for fault in ('full', 'allocation', 'replaced', 'changed', 'disabled', 'changed_at_lock'):
            with self.subTest(fault=fault):
                m = artist_songs(self.image, 1)
                hold_song(m, 0)
                if fault == 'full':
                    m.write(OTG + 0x92c, 1000 << 16)
                elif fault == 'allocation':
                    m.hook(0x47ea4, lambda: 0)
                elif fault == 'replaced':
                    entry = m.wrappers[1]
                    m.write(entry + 0x10, m.read(entry + 0x10) + 1)
                elif fault == 'changed':
                    m.write(m.read(QUERY + 0xaac), m.wrappers[2])
                elif fault == 'changed_at_lock':
                    def change_row():
                        m.locks.append('lock')
                        m.write(m.read(QUERY + 0xaac), m.wrappers[2])
                    m.hook(0x98b48, change_row)
                else:
                    m.hook(0x756a8, lambda: 0)
                m.run(2568, m.event)
                self.assertFalse(m.cloned)
                self.assertEqual(m.cpu.mem_read(DB + 0xb46, 1), b'\0')
                self.assertEqual(m.locks.count('lock'), m.locks.count('unlock'))
                self.assertEqual(screen(m), 2567)

    def test_reordered_row_runs_native_append_and_refresh(self):
        # Use the real playlist clone, links and observers in addition
        # to checking the original wrapper at the UI/VM boundary above.
        m = live_queue(self.image)
        prefs = m.read(QUERY)
        m.write(UI, 0x26294)
        m.write(0x1041a218, 1)
        m.hook(0x64a48, lambda: RENDERER)
        m.write(QUERY + 0x44, 0, QUEUE)
        m.write(prefs + 0xb34, 1 << 27)
        pascal(m, QUERY + 0x270, 'A')
        m.write(m.read(QUERY + 0xaac), *reversed(m.wrappers))
        select(m, 0)
        for op in (20, 58, 59):
            self.assertEqual(action(m, op), 1)
        self.assertEqual(copied(m), [1, 2, 3, 4, 5, 5])
        self.assertEqual(m.refreshed, [UI])
        self.assertEqual(m.cpu.mem_read(prefs + 0xb46, 1), b'\1')
        self.assertFalse(m.requests)

    def test_nested_album_artist_and_back_to_search(self):
        m = from_search(self.image)
        for _ in range(2):
            hold(m)
            m.run(2572, m.event)
            self.assertEqual(screen(m), 2092)
            self.assertEqual((m.read(QUERY + 0x270) & 65535, m.read(QUERY + 0x670) & 65535), (1, 0))
            press(m, 0x6e)
            self.assertEqual(screen(m), 2075)
            self.assertEqual((m.read(QUERY + 0x270) & 65535, m.read(QUERY + 0x670) & 65535), (0, 1))
            self.assertEqual(songs(m), [1])
        press(m, 0x6e)
        self.assertEqual((screen(m), rows(m), item(m, 0)), (2564, 1, 'B - B'))
        press(m)
        self.assertEqual(m.playback_entries, [(1, 0)])

    def test_nested_hold_menu_releases_each_branch_once(self):
        m = from_search(self.image)
        self.assertEqual(m.read(self.ui['live']), self.ui['base'])
        frames = []
        for _ in range(3):
            hold(m)
            m.run(2572, m.event)
            self.assertEqual(screen(m), 2092)
            frames.append(m.read(self.ui['live']))
            m.hook(m.method_address(3, 0xaa), lambda: 1)
            m.run(2093, m.event)
            self.assertEqual(screen(m), 2075)
        self.assertEqual(len(set(frames)), 3)
        m.run(2120, m.event)
        self.assertEqual(screen(m), 1882)
        self.assertEqual(m.read(self.ui['live']), 0)
        self.assertEqual(m.read(self.ui['draft']), 0)
        self.assertNotIn(self.ui['base'], m.freed)
        for frame in frames:
            self.assertEqual(m.freed.count(frame), 1)
        self.assertEqual(songs(m), [0, 1, 2])
        self.assertTrue(all(status == 1 for status in m.callback_status))

    def test_nested_allocation_failure_keeps_parent_and_allows_retry(self):
        m = from_search(self.image)
        hold(m)
        m.hook(0x9b8e0, lambda: 0)
        m.run(2572, m.event)
        self.assertEqual(screen(m), 2567)
        self.assertEqual(songs(m), [1])
        m.hook(0x9b8e0, m.allocate)
        m.run(2572, m.event)
        self.assertEqual(screen(m), 2092)
        press(m, 0x6e)
        press(m, 0x6e)
        self.assertEqual((screen(m), item(m, 0)), (2564, 'B - B'))


if __name__ == '__main__':
    path = Path(sys.argv.pop(1))
    Shortcuts.image = load_image(path)
    Shortcuts.ui = json.loads((path.with_suffix('.artifacts') / 'r52-ui-symbols.json').read_bytes())
    unittest.main()
