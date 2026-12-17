"""4G Search input, live results and Playing Next through the assembled ARM and Pixo code."""
import struct
import sys
import unittest
from pathlib import Path

from native_fixture import QUERY, load_image
from verify_actions_playback import UI, playback_machine
from verify_r52_ui import screen
from verify_r54 import LIST, MODEL, OUT, RENDERER, action, done, editor, item, rows, search, select, turn
from verify_r55 import press
from verify_resources import directory


def query(m):
    assert m.call(0x26294 + m.read(0x262e4), UI, 0x53747220, 0x6233, OUT)
    return bytes(m.cpu.mem_read(m.read(OUT), 36)).split(b'\0')[0].decode()


def raster(image, delta=0, clip=(20, 0, 128, 150)):
    import verify_disc_render as lcd
    frame = (20, 0, 128, 150)
    m = lcd.raster_machine(image, clip, frame, frame, frame)
    l = lcd.LIST
    m.write(l+0x1c, 0x621a)
    m.write(l+0x90, MODEL)
    m.write(MODEL+0x58, 20, 0, 38, 150)
    m.write(l+0xa0, 2)
    m.hook(0x38f714, lambda: 0)  # supply the underlying list, paint the strip natively
    if delta:
        turn(m, delta)
    m.call(0x29030 + m.read(0x29090), l, 0, lcd.CLIP)
    return lcd.pixels(m)


def long_list(image, vector):
    from verify_letters import TASK
    m = search(image)
    index = 0x100a0000
    m.write(index, *(m.wrappers[i] for i in vector))
    m.write(QUERY+0xaac, index, len(vector))
    m.write(LIST, 0x29030)
    m.write(LIST+0x20, 0x800)
    m.write(LIST+0x8c, MODEL)
    m.write(LIST+0xa0, 2)
    m.write(MODEL+0x18, UI, LIST)
    m.write(RENDERER+0x24, LIST)
    m.hook(0x39b2c, lambda: 0)
    m.hook(0x9107c, lambda: 0)
    m.hook(0x6c218, lambda: 1000)
    m.hook(0x87654, lambda: 0)
    m.hook(0x79c9c, lambda: 0x100b0000)
    m.write(0x100b0000, 0x100b0100)
    m.write(0x100b0118, 0x1000)
    m.hook(0x100b1100, lambda: 0)
    m.write(TASK+0x1c, TASK+0x100)
    m.hook(0x9f9a8, lambda: TASK)
    m.timers = []
    for pc, name in ((0xcdd84, 'interval'), (0xd2bd0, 'start'), (0xd3aa0, 'stop')):
        m.hook(pc, lambda name=name: m.timers.append((name, m.reg(0), m.reg(1))))
    def tick():
        event = 0x100b0200
        m.write(event+4, 0x74696d65, m.read(LIST+0xe4)+48)
        return m.call(0x29030 + m.read(0x29054), LIST, event)
    m.tick = tick
    action(m, 50)
    return m


class Search(unittest.TestCase):
    def test_typing_stops_at_five_hits_and_done_resumes_at_the_next_song(self):
        m = long_list(self.image, [0]*512 + [1])
        reads = []
        lookup = m.hooks[0x76c90]
        m.hook(0x76c90, lambda: reads.append(m.reg(1)) or lookup())
        self.assertEqual(action(m, 51), 1)
        action(m, 55)
        self.assertEqual(reads, [1]*5)
        self.assertEqual(rows(m), 6)
        self.assertFalse(m.timers)
        self.assertEqual(m.read(LIST+0xe4), 0)
        self.assertEqual(action(m, 69), 1)
        action(m, 55)
        for _ in range(4):
            self.assertEqual(m.timers[-1][0], 'start')
            m.tick()
        self.assertEqual(reads, [1]*512)
        self.assertEqual(rows(m), 513)
        select(m, 512)
        action(m, 51)
        self.assertEqual(reads[-1], 2)
        self.assertEqual(item(m, 0), 'No More Matches')

    def test_sparse_preview_pauses_timer_and_edits_do_not_reuse_stale_matches(self):
        m = long_list(self.image, ([1]*75+[0])*40)
        calls = []
        lookup = m.hooks[0x76c90]
        m.hook(0x76c90, lambda: calls.append(m.reg(1)) or lookup())
        action(m, 51)
        action(m, 55)
        for _ in range(2):
            m.tick()
        self.assertEqual(len(calls), 380)
        self.assertEqual(m.timers[-1][0], 'stop')
        m.tick()
        self.assertEqual(len(calls), 380)
        action(m, 51)
        action(m, 55)
        self.assertEqual(item(m, 1), 'Searching...')
        action(m, 67)
        action(m, 55)
        self.assertEqual(item(m, 1), 'A - A')
        action(m, 67)
        action(m, 55)
        turn(m, 1)
        action(m, 51)
        self.assertEqual(item(m, 1), 'B - B')
        action(m, 50)
        turn(m, 2)
        action(m, 51)
        self.assertEqual(item(m, 1), 'Searching...')

    def test_raster_preserves_clip_and_inverts_active_key(self):
        a = raster(self.image)
        if editor(self.image):
            self.assertTrue(all(87 <= y < 126 and 3 <= x < 147 for y, x in a))
            self.assertTrue(135 < sum(9 <= x < 21 and 108 <= y < 125 for y, x in a) < 204)
            self.assertNotEqual(a, raster(self.image, 1))
            self.assertNotEqual(a, raster(self.image, -1))
            self.assertEqual({(y, x) for y, x in a if 12 <= x < 96},
                             raster(self.image, clip=(20, 12, 128, 96)))
            return
        self.assertTrue(all(20 <= y < 38 and 0 <= x < 150 for y, x in a))
        self.assertTrue(all((37, x) in a for x in range(150)))
        self.assertEqual(sum(68 <= x < 82 and y < 37 for y, x in a), 211)
        self.assertNotEqual(a, raster(self.image, 1))
        self.assertNotEqual(a, raster(self.image, -1))
        self.assertEqual({(y, x) for y, x in a if 62 <= x < 96},
                         raster(self.image, clip=(20, 62, 128, 96)))

    def test_sparse_match_progresses_without_more_clicks(self):
        m = long_list(self.image, [1]*1040 + [0])
        self.assertEqual(action(m, 51), 1)
        action(m, 55)
        self.assertEqual(item(m, 1), 'Searching...')
        for _ in range(8):
            self.assertEqual(m.timers[-1][0], 'start')
            self.assertEqual(m.tick(), 1)
        self.assertEqual(item(m, 1), 'A - A')
        self.assertEqual(m.timers[-1][0], 'stop')
        self.assertEqual(action(m, 69), 1)
        select(m, 0)
        self.assertEqual(action(m, 51), 0)
        targets = []
        m.hook(0xc6b54, lambda: targets.append(m.reg(1)))
        self.assertEqual(action(m, 52), 1)
        self.assertEqual(targets, [1040])

    def test_restarting_a_missed_scan_keeps_the_first_new_result_in_view(self):
        m = long_list(self.image, [0]*10 + [1]*200 + [0]*3)
        action(m, 51)
        action(m, 69)
        action(m, 55)
        m.tick()
        self.assertEqual((rows(m), item(m, 10)), (11, 'Searching...'))
        select(m, 10)
        revealed = []
        m.hook(0xd10e8, lambda: revealed.append(m.reg(1)))
        m.hook(0xbfdd4, lambda: 0)
        m.write(LIST+0xa0, 13)
        m.run(2565, m.event)
        self.assertEqual((rows(m), item(m, 10)), (13, 'A - A'))
        self.assertEqual(revealed, [10])
        self.assertFalse(m.audio_requests)
        m.run(2566, m.event)
        self.assertEqual(revealed, [10, 0])

    def test_extending_a_query_skips_rejected_titles_and_deleting_reconsiders_them(self):
        m = long_list(self.image, [1]*290 + [0, 2] + [1]*20)
        m.strings[3] = (m.strings[3][0], 'AB'.encode('utf-16le'), 'AB')
        calls = []
        lookup = m.hooks[0x76c90]
        m.hook(0x76c90, lambda: calls.append(m.reg(1)) or lookup())
        action(m, 51)
        action(m, 55)
        m.tick()
        m.tick()
        calls.clear()
        turn(m, 1)
        action(m, 51)
        # r58 rechecks the two hits without revisiting the rejected tail.
        self.assertEqual(calls, [1, 3] if self.image[0x766b8:0x766bc] in (b'r58\0', b'r59\0', b'r60\0', b'r61\0', b'r62\0', b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0') else [1, 3]+[2]*20)
        self.assertEqual(item(m, 1), 'AB - AB')
        action(m, 67)
        self.assertEqual(item(m, 1), 'Searching...')
        action(m, 55)
        m.tick()
        m.tick()
        self.assertEqual(item(m, 1), 'A - A')

    def test_stale_or_hidden_search_never_continues_the_scan(self):
        for change in ('hidden', 'replaced', 'other', 'deleted'):
            with self.subTest(change=change):
                m = long_list(self.image, [1]*150 + [0])
                action(m, 51)
                action(m, 55)
                if change == 'hidden':
                    m.write(LIST+0x20, 0)
                elif change == 'replaced':
                    m.write(QUERY+0xaac, 0x100c0000)
                elif change == 'other':
                    m.write(RENDERER+0x24, 0)
                else:
                    action(m, 67)
                    action(m, 55)
                m.timers.clear()
                m.hook(0x76c90, lambda: self.fail('stale title lookup'))
                self.assertEqual(m.tick(), 1)
                self.assertFalse(m.timers)

    def test_hold_before_match_and_dense_page_boundary(self):
        m = long_list(self.image, [1]*135 + [0]*513)
        action(m, 51)
        action(m, 55)
        self.assertEqual(action(m, 69), 1)
        self.assertEqual(item(m, 0), 'Searching...')
        for _ in range(5):
            m.tick()
        self.assertEqual((rows(m), item(m, 512)), (513, 'More...'))
        select(m, 512)
        self.assertEqual(action(m, 51), 1)
        self.assertEqual((rows(m), item(m, 0)), (1, 'A - A'))
        self.assertEqual(action(m, 53), 1)
        self.assertEqual(item(m, 1), 'Searching...')

    def test_one_strip_live_results_and_dedicated_keys(self):
        m = search(self.image)
        self.assertEqual(rows(m), 6 if editor(self.image) else 2)
        self.assertEqual([m.binding(3, key) >> 2 for key in (0x59, 0x5a)], [2591, 2592])
        press(m)
        self.assertEqual((query(m), item(m, 1)), ('A', 'A - A'))
        press(m)
        self.assertEqual((query(m), item(m, 1)), ('AA', 'No Matches'))
        press(m, 0x59)
        press(m, 0x5a)
        self.assertEqual(query(m), 'A_')
        press(m, 0x59)
        select(m, 0)
        done(m)
        self.assertEqual((screen(m), rows(m), item(m, 0)), (2564, 1, 'A - A'))
        self.assertFalse(m.audio_requests)
        self.assertEqual(m.binding(3, 0x5a) >> 2, 1931)
        press(m, 0x6e)
        self.assertEqual((query(m), item(m, 1)), ('A', 'A - A'))
        press(m, 0x6e)
        self.assertEqual(screen(m), 2075)
        self.assertEqual(m.binding(3, 0x59) >> 2, 1932)

    def test_wheel_events_move_the_strip_without_moving_the_list(self):
        from verify_letters import WheelMachine
        m = long_list(self.image, [0, 1, 2])
        m.hook(0x348, lambda: WheelMachine.divide(m))
        m.write(LIST+0x90, 0x10097000)
        m.write(0x10097058, 20, 0, 38, 150)
        m.write(LIST+0x58, 20, 0, 128, 150)
        dirty = []
        m.hook(0x9100c, lambda: dirty.append(struct.unpack('<4i', m.cpu.mem_read(m.reg(1), 16))))
        clicks = []
        m.hook(0x625f4, lambda: clicks.append(m.reg(0)))
        event = 0x100b0200
        for delta in (5, 5, -5):
            m.write(event+4, 0x5765656c)
            m.cpu.mem_write(event+8, struct.pack('<BBhI', 1, 0, delta, 100))
            self.assertEqual(m.call(0x86670, LIST, event), 1)
            action(m, 51)
        self.assertEqual(query(m), 'BCB')
        self.assertEqual(clicks, [1, 1, 1])
        self.assertEqual(dirty, [(107, 0, 128, 150) if editor(self.image) else (20, 0, 38, 150)]*3)

    def test_matcher_folds_ascii_and_preserves_separator_boundaries(self):
        m = search(self.image)
        def names(*titles):
            for i, title in enumerate(titles, 1):
                m.strings[i] = (m.strings[i][0], title.encode('utf-16le'), title)
        names('AAa bA', 'aba', 'abéa')
        for delta in (0, 1, -1):
            turn(m, delta)
            action(m, 51)
        self.assertEqual((rows(m), item(m, 1)), (6 if editor(self.image) else 2, 'aba - aba'))
        action(m, 50)
        for op in (51, 68, 51):
            if op == 68:
                turn(m, 1)
            action(m, op)
        self.assertEqual((query(m), item(m, 1)), ('A B', 'AAa bA - AAa bA'))
        names('A'*255, 'a'*254+'b', 'No')
        action(m, 50)
        for _ in range(30):
            action(m, 51)
        turn(m, 1)
        action(m, 51)
        self.assertEqual((query(m), rows(m)), ('...AAAAAAAB', 6 if editor(self.image) else 2))
        self.assertEqual(action(m, 69), 1)
        select(m, 0)
        self.assertEqual(action(m, 57), 1)
        added = []
        m.hook(0x756a8, lambda: 1)
        m.hook(0xb200c, lambda: added.append(m.reg(1)) or 1)
        self.assertEqual(action(m, 59), 1)
        self.assertEqual(added, [1])

    def test_empty_queue_shortcut_uses_native_music_and_back(self):
        self.assertEqual(directory(self.image)['Str '][1][0x6220], b'Playing Next\0')
        m = playback_machine(self.image, 1882)
        m.hook(m.read(0x1e0068), lambda: 0)
        m.run(2587, m.event)
        self.assertEqual(screen(m), 2072)
        press(m, 0x6e)
        self.assertEqual(screen(m), 1882)
        self.assertFalse(m.audio_requests)


if __name__ == '__main__':
    path = Path(sys.argv.pop(1))
    Search.image = load_image(path)
    unittest.main()
