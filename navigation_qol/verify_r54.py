"""Exercise r54 against the assembled 4G image. Supply storage and hardware."""
import json
import sys
import unittest
from pathlib import Path

from native_fixture import DB, QUERY, load_image
from verify_actions_playback import UI, playback_machine
from verify_playlist_cache import counted, copied
from verify_r52_chrono import artist, UI as ARTIST_UI
from verify_r52_queue import AUDIO, HEADER, QUEUE, live_queue, ordered
from verify_r52_ui import screen
from verify_resources import directory, records, word

# The VM releases its previous atom at native_fixture.OUT on the next lookup.
# Do not publish a row count or firmware string into that slot.
OUT = 0x10094000
MODEL, LIST, RENDERER = 0x10091000, 0x10092000, 0x10093000


def action(m, n):
    return m.call(m.read(0x1e0068), UI, (-n) & 0xffffffff)


def select(m, row):
    m.hook(0x76374, lambda: row)


def item(m, row):
    m.write(MODEL + 0x14, row, UI, LIST)
    assert m.call(0x22fd4 + m.read(0x23024), MODEL, 0x53747220, 0x3367, OUT)
    return bytes(m.cpu.mem_read(m.read(OUT), 256)).split(b'\0')[0].decode()


def rows(m):
    assert m.call(0x26294 + m.read(0x262e4), UI, 0x564d6178, 0x621a, OUT)
    return m.read(OUT)


def strip(image):
    return image[0x766b8:0x766bc] in (b'r56\0', b'r57\0', b'r58\0', b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0')


def editor(image):
    return image[0x766b8:0x766bc] in (b'r57\0', b'r58\0', b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0')


def turn(m, delta):
    from verify_disc_package import branch_target
    m.write(LIST, 0x29030)
    m.write(LIST + 0x1c, 0x621a)
    m.write(LIST + 0xa0, 2)
    m.hook(0x625f4, lambda: 0)
    m.hook(0x9107c, lambda: 0)
    assert m.call(branch_target(m.image, 0x38ff20, 0xeb), LIST, delta & 0xffffffff) == 1


def done(m):
    m.run(m.binding(2, 0x6f) >> 2, m.event)
    assert m.binding(3, 0x6f) >> 2 == 1888
    m.run(1888, m.event)


def search(image):
    m = playback_machine(image, 2075)
    for i, w in enumerate(m.wrappers):
        m.write(m.read(w + 0x20) + 0x24, i+1)
        if image[0x766b8:0x766bc] in (b'r58\0', b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
            # The large-library timing tests use resident track records.
            m.cpu.mem_write(m.read(w + 0x20) + 0x12, b'\1')
    m.hook(0xe24d0, lambda: 0)
    m.write(0x1041a218, 1)
    m.hook(0x64a48, lambda: RENDERER)
    m.write(MODEL, 0x22fd4)
    m.write(LIST + 0x1c, 0x621a)
    select(m, 1)
    m.run(1923, m.event)
    m.run(2563, m.event)
    return m


class Preview(unittest.TestCase):
    def test_keyboard_stays_one_step_from_matches_and_menu_goes_back(self):
        m = search(self.image)
        if strip(self.image):
            m.run(2565, m.event)
            self.assertEqual(item(m, 1), 'A - A')
            turn(m, -1)
            m.run(2565, m.event)
            self.assertEqual((rows(m), item(m, 0)), (1, 'A - A'))
            m.run(2566, m.event)
            self.assertEqual(item(m, 1), 'A - A')
            m.run(2566, m.event)
            self.assertEqual(screen(m), 2075)
            return
        self.assertEqual((rows(m), item(m, 0)), (37, 'A'))
        m.run(2565, m.event)
        self.assertEqual((rows(m), item(m, 0), item(m, 1)), (38, 'Results (1)', 'A'))
        select(m, 0)
        m.run(2565, m.event)
        self.assertEqual((rows(m), screen(m)), (1, 2564))
        self.assertFalse(m.audio_requests)
        m.run(2566, m.event)
        self.assertEqual(item(m, 0), 'Results (1)')
        m.run(2566, m.event)
        self.assertEqual(item(m, 0), 'A')
        m.run(2566, m.event)
        self.assertEqual(screen(m), 2075)

    def test_empty_library_and_stale_index_have_no_playable_rows(self):
        m = search(self.image)
        for size, message in ((0, 'No Songs'), (10, 'Unavailable')):
            m.write(QUERY + 0xaac, 0, size)
            action(m, 50)
            self.assertEqual((rows(m), item(m, 0)), (6 if editor(self.image) else 1, message))
            select(m, 0)
            for op in (51, 52, 57):
                self.assertEqual(action(m, op), 0)
        self.assertFalse(m.audio_requests)

    def test_results_distinguish_duplicates_and_hold_targets_the_song(self):
        m = search(self.image)
        for w in m.wrappers:
            m.write(m.read(w + 0x20) + 0x24, 2)
        if strip(self.image):
            turn(m, 1)
        m.run(2565, m.event)
        select(m, 0)
        if strip(self.image):
            done(m)
        else:
            m.run(2565, m.event)
        self.assertEqual([item(m, i) for i in range(3)], ['B - A', 'B - B', 'B - C'])
        select(m, 2)
        self.assertEqual(m.binding(2, 0x6f) >> 2, 2590)
        m.run(2590, m.event)
        self.assertEqual(screen(m), 2567)
        self.assertEqual(m.binding(3, 0x6f) >> 2, 1888)
        m.run(1888, m.event)
        self.assertEqual(action(m, 23), 0x6200)
        added = []
        m.hook(0x756a8, lambda: 1)
        m.hook(0xb200c, lambda: added.append(m.reg(1)) or 1)
        m.run(2568, m.event)
        self.assertEqual(added, [2])
        self.assertEqual(screen(m), 2564)
        self.assertFalse(m.audio_requests)

    def test_search_action_uses_real_row_and_refuses_replaced_index(self):
        for stale in (False, True):
            m = live_queue(self.image)
            m.write(UI, 0x26294)
            m.write(0x1041a218, 1)
            m.hook(0x64a48, lambda: RENDERER)
            m.strings[4] = (m.strings[4][0], b'Z\0', 'Z')
            self.assertEqual(action(m, 50), 1)
            if strip(self.image):
                # Reach Z in reverse across Done, clr and the back arrow.
                steps = 2 + editor(self.image) + (self.image[0x766b8:0x766bc] in (b'r58\0', b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'))
                for delta in (-5, -5, -steps):
                    turn(m, delta)
                self.assertEqual(action(m, 51), 1)
                self.assertTrue(m.call(0x26294 + m.read(0x262e4), UI, 0x53747220, 0x6233, OUT))
                self.assertEqual(bytes(m.cpu.mem_read(m.read(OUT), 2)), b'Z\0')
                self.assertEqual(action(m, 69), 1)
                select(m, 0)
                if self.image[0x766b8:0x766bc] in (b'r58\0', b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
                    # This library reuses ID 4 for both the album and title.
                    self.assertEqual(rows(m), 2)
                    self.assertEqual(action(m, 57), 0)
                    select(m, 1)
            for row in (() if strip(self.image) else (25, 0)):
                select(m, row)
                self.assertEqual(action(m, 51), 1)
            self.assertEqual(action(m, 57), 1)
            if stale:
                # Same tracks and row numbers, new Songs index.
                m.write(LIST, *m.wrappers)
                m.write(QUERY + 0xaac, LIST)
                for op in (15, 16, 27, 28, 59):
                    self.assertEqual(action(m, op), 0, op)
                self.assertEqual(copied(m), [1, 2, 3, 4, 5])
            else:
                self.assertEqual(action(m, 27), 1)
                self.assertEqual(copied(m), [1, 2, 4, 3, 4, 5])
            self.assertFalse(m.requests)

    def test_search_length_limit_and_delete(self):
        m = search(self.image)
        select(m, 0)
        self.assertEqual(action(m, 51), 1)
        select(m, 1)
        for _ in range(30):
            self.assertEqual(action(m, 51), 1)
        if strip(self.image):
            self.assertEqual((rows(m), item(m, 1)), (6 if editor(self.image) else 2, '31 Character Limit'))
            self.assertEqual(action(m, 51), 0)
            self.assertEqual(action(m, 52), 0)
            self.assertEqual(action(m, 67), 1)
            self.assertEqual(item(m, 1), 'No Matches')
            return
        self.assertEqual((rows(m), item(m, 0), item(m, 1)), (2, 'No Matches', '31 Character Limit'))
        self.assertEqual(action(m, 51), 0)
        self.assertEqual(action(m, 52), 0)
        self.assertEqual(action(m, 53), 1)
        self.assertEqual((rows(m), item(m, 1)), (38, 'A'))

    def test_queue_title_reuses_total_and_rechecks_edits_and_playback(self):
        m = live_queue(self.image)
        if self.image[0x766b8:0x766bc] in (b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0'):
            self.assertNotIn('queue_stats', self.queue)
            self.assertNotIn('queue_forget', self.queue)
            for row in (1, 4):
                m.write(AUDIO + 0x2a8, m.items[row])
                ok, cost = counted(m, 0x26294 + m.read(0x262e4), UI, 0x53747220, 0x6232, OUT)
                self.assertEqual(ok, 1)
                self.assertLess(cost, 100)
                self.assertEqual(bytes(m.cpu.mem_read(m.read(OUT), 13)), b'Playing Next\0')
            return
        call = lambda: counted(m, self.queue['queue_stats'], UI, OUT)
        large = live_queue(self.image)
        large.instruction_limit = 2000000
        vector = 0x11200000
        large.write(HEADER + 0x2c, 2048 << 16)
        large.write(QUEUE + 0x268, vector)
        large.write(vector, 0, 2048, 2048 * 4 + 20, 2048)
        large.write(vector + 0x10, *large.items, *([large.items[3]] * 2043))
        cold, warm = [counted(large, self.queue['queue_stats'], UI, OUT) for _ in range(2)]
        self.assertEqual((cold[0], warm[0], large.read(OUT)), (2046, 2046, 2046))
        print('2048-song queue totals, first and repeat instructions', cold[1], warm[1])
        self.assertLess(warm[1], 1000)
        self.assertEqual(call()[0], 3)
        m.write(AUDIO + 0x2a8, m.items[2])
        self.assertEqual(call()[0], 2)
        m.write(m.read(m.items[4]+0x20)+0x5c, 120000)
        m.write(QUEUE+0xe0, m.read(QUEUE+0xe0)+1)
        self.assertEqual((call()[0], m.read(OUT)), (2, 3))
        token = m.call(self.queue['queue_token'], UI, 3, 0, 0)
        self.assertEqual(m.call(self.queue['queue_command'], UI, 3, 0, 3, token, 0), 1)
        self.assertEqual(ordered(m), [2, 3, 1, 4, 5])
        self.assertEqual((call()[0], m.read(OUT)), (3, 4))
        warm = call()
        self.assertEqual(m.call(self.queue['queue_command'], UI, 3, 0, 3, 0, 0), 0)
        self.assertGreater(call()[1], warm[1])
        self.assertEqual((call()[0], m.read(OUT)), (3, 4))

    def test_home_shortcut_and_safe_clear(self):
        menus = directory(self.image)['Menu'][1]
        for menu, field in ((0x2512, 32), (0x278f, 24)):
            keys = [word(r, field) for r in records(menus[menu])]
            i = keys.index(0x260a)
            self.assertEqual(keys[i+1:i+3], [0x2601, 0x2604])
        m = playback_machine(self.image, 1882)
        requested = []
        m.hook(m.read(0x1e0068), lambda: requested.append(2**32-m.reg(1)) or 1)
        m.run(2587, m.event)
        self.assertEqual(screen(m), 2560)
        m.run(2562, m.event)
        m.run(1888, m.event)
        m.run(2576, m.event)
        self.assertEqual(screen(m), 2588)
        self.assertNotIn(46, requested)
        confirm = records(menus[0x621e])
        m.run(word(confirm[0], 12) >> 2, m.event)
        self.assertEqual(screen(m), 2573)
        self.assertNotIn(46, requested)
        m.run(2576, m.event)
        m.run(word(confirm[1], 12) >> 2, m.event)
        self.assertEqual(requested.count(46), 1)
        self.assertEqual(screen(m), 2560)
        m.run(1860, m.event)
        self.assertEqual(screen(m), 1882)

    def test_artist_order_uses_native_prefs_after_restart(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'clock_pomodoro'))
        from verify_home_flow import BRIDGE, PreferencesDisk, PREFS, SETTINGS
        m = artist(self.image)
        m.call(0xe033c, ARTIST_UI)
        m.write(DB + 0xb34, 0x07081201)
        self.assertEqual(m.call(self.chrono['chrono_set'], ARTIST_UI, 2), 1)
        self.assertEqual(m.read(DB + 0xb34), 0x17081201)
        self.assertEqual(m.read(DB + 0xb44) & 255, 1)
        disk = PreferencesDisk(self.image, 0x07081201)
        disk.call(0xcb258, BRIDGE, m.read(DB + 0xb34))
        disk.call(0xe53e0, PREFS)
        disk.cpu.mem_write(PREFS + 8, bytes(0xb3c))
        disk.call(0xb5408, PREFS)
        self.assertEqual(disk.read(PREFS + 0xb34), 0x17081201)
        disk.call(0xbeb08, SETTINGS)
        self.assertEqual(disk.read(PREFS + 0xb34), 0x11081201)
        fresh = artist(self.image)
        fresh.write(DB + 0xb34, disk.read(PREFS + 0xb34))
        self.assertEqual(fresh.call(self.chrono['chrono_get'], QUERY), 2)
        getter = 0x26294 + fresh.read(0x262e4)
        self.assertEqual(fresh.call(getter, ARTIST_UI, 0x53747220, 0x6234, OUT), 1)
        self.assertEqual(bytes(fresh.cpu.mem_read(fresh.read(OUT), 13)), b'Newest First\0')


if __name__ == '__main__':
    path = Path(sys.argv.pop(1))
    Preview.image = load_image(path)
    artifacts = path.with_suffix('.artifacts')
    for area in ('queue', 'chrono'):
        setattr(Preview, area, json.loads((artifacts/f'r52-{area}-symbols.json').read_bytes()))
    unittest.main()
