"""Execute the packaged 4G mixed Search and native library navigation."""
import struct
import sys
import unittest
from pathlib import Path
from unicorn import UC_HOOK_CODE

from native_fixture import DB, PLAYLIST, QUERY, load_image
from verify_actions_playback import UI, playback_machine
from verify_r52_ui import screen
from verify_r54 import LIST, MODEL, OUT, RENDERER, action, done, item, rows, select, turn
from verify_r55 import press
from verify_r56 import long_list, query
from verify_r57 import CLIP, FRAMEBUFFER, Editor, pixels

MIX, FOLDER, ENTRY = 0x10075000, 0x10076000, 0x10077000
NAMES = ('A Band', 'A Book', 'A Cast', 'A Singer', 'A Record', 'A Mix')
RESULTS = ['A Singer', 'A Record', 'A Mix', 'A Band - A Singer', 'A Book - A Singer', 'A Cast - A Singer']


def native_names(m, names, offset=0xb0):
    """Exercise Apple's actual string handle, pin, lookup and release paths."""
    table = DB+offset
    base = 0x100a4000 + {0xb0: 0, 0xdc: 0x4000, 0x134: 0x8000, MIX+0xac-DB: 0xc000}[offset]
    m.write(table, 0x73747263)
    m.write(table+8, base)
    m.write(table+0x10, base+4, len(names))
    m.write(base, base+0x20, base+0x800)
    for i, name in enumerate(names):
        raw = name.encode('utf-16le')
        m.write(base+0x20+8*i, i*0x400, len(raw))
        m.cpu.mem_write(base+0x800+i*0x400, raw)
    m.hooks.pop(0x76af8, None)
    m.hooks.pop(0x76c90, None)
    return table


def metadata(m, i, label):
    address = 0x10080000 + (i-1)*0x400
    raw = label.encode('utf-16le')
    m.cpu.mem_write(address, raw)
    m.strings[i] = (address, raw, label)


def mixed(image, origin=2075):
    m = playback_machine(image, origin)
    for i, label in enumerate(NAMES, 1):
        metadata(m, i, label)
    for i, entry in enumerate(m.wrappers):
        t = m.read(entry+0x20)
        m.write(t+0x24, i+1, 4)
        m.write(t+0x30, 5)
        m.cpu.mem_write(t+0x12, b'\1')
        m.cpu.mem_write(t+0xa6, bytes([int(i == 2)]))
        m.cpu.mem_write(t+0xb0, (b'F00\\A.mp3', b'F01\\B.m4B', b'F02\\C.m4b')[i]+b'\0')
        m.cpu.mem_write(t+0xd4, b'\1')
    for obj in (MIX, PLAYLIST):
        m.write(obj+4, 0x706c7374, 0, DB)
    m.write(MIX+0x24, FOLDER)
    m.write(MIX+0xd8, 6)
    m.cpu.mem_write(FOLDER+0x1d, b'\1')
    m.write(FOLDER+0x20, ENTRY)
    m.cpu.mem_write(FOLDER+0x2e, b'\1\0')
    m.write(ENTRY, MIX)
    m.write(ENTRY+0x20, m.read(m.wrappers[2]+0x20))
    m.write(QUERY+0xa80, 2)
    m.write(m.read(QUERY+0xa7c)+4, MIX)
    copy = m.hooks[0x76c90]
    def string():
        if m.reg(0) == MIX+0xac:
            assert m.reg(1) == 6
            _, data, _ = m.strings[6]
            m.cpu.mem_write(m.reg(2), struct.pack('<H', len(data)//2)+data)
            return 0
        return copy()
    m.hook(0x76c90, string)
    del m.hooks[0x6bdac]
    lookup = m.hooks[0x6e400]
    m.hook(0x6e400, lambda: ENTRY if m.reg(0)==MIX and not m.reg(3) else lookup())
    m.hook(0xe24d0, lambda: 0)
    m.hook(0xa2b60, lambda: 0)
    m.hook(0xacd10, lambda: 0)
    m.write(0x1041a218, 1)
    m.hook(0x64a48, lambda: RENDERER)
    m.write(MODEL, 0x22fd4)
    m.write(LIST+0x1c, 0x621a)
    select(m, 0)
    m.run(1923, m.event)
    m.run(2563, m.event)
    press(m)
    return m


def icon(m, row):
    m.write(MODEL+0x14, row, UI, LIST)
    assert m.call(0x22fd4 + m.read(0x23024), MODEL, 0x424d6170, 0x3368, OUT)
    return m.read(OUT)


class ResultsDisplay(Editor):
    def call(self, pc, *args):
        if pc == 0xba5f0:
            # Native row widgets cache their fonts during construction.
            self.hook(0x9f9bc, lambda: 0)
            super().call(0x1cb84)
        return super().call(pc, *args)

    def paint_list(self):
        frame = (0, 0, 108, 150)
        for node in (self.display_root, self.viewport, self.menu):
            self.write(node+0x58, *frame)
            self.write(node+0x78, *frame)
        self.write(CLIP, *frame)
        self.cpu.mem_write(FRAMEBUFFER-16, b'\xa5'*16 + bytes(2560) + b'\xa5'*16)
        self.write(self.menu+0xa0, rows(self))
        del self.hooks[0x3be44]  # let the stock layout resolve each sibling
        del self.hooks[0x38f714]  # undo the editor fixture's paint stub
        table = self.read(self.menu)
        self.call(table+self.read(table+0x60), self.menu, self.read(self.menu+0x8c), CLIP)
        return pixels(self)


class LibrarySearch(unittest.TestCase):
    def test_native_lookup_bounds_pins_and_releases_on_early_exit(self):
        m = long_list(self.image, [0, 1, 2]*12)
        table = native_names(m, ['x'*255+'a', 'track', 'no'])
        m.write(table+0x24, 2)  # another reader has the table pinned
        calls = []
        for pc in (0x98b20, 0xdfa48, 0x76c90, 0x76af8):
            m.cpu.hook_add(UC_HOOK_CODE, lambda cpu, at, size, data: calls.append(at),
                           begin=pc, end=pc)
        action(m, 51)
        self.assertEqual(calls.count(0x76c90), 0)
        self.assertEqual(calls, [0x98b20]+[0x76af8]*14+[0xdfa48])
        self.assertEqual(m.read(table+0x24), 2)
        self.assertEqual(item(m, 5), 'track')
        self.assertEqual(action(m, 69), 1)
        self.assertEqual(rows(m), 12)
        self.assertEqual(m.read(table+0x24), 2)

    def test_refining_sparse_matches_skips_completed_ranges(self):
        m = long_list(self.image, [0]+[1]*1022+[2])
        metadata(m, 3, 'AB')
        action(m, 51)
        action(m, 55)
        for _ in range(7):
            m.tick()
        self.assertEqual(item(m, 2), 'AB - AB')
        turn(m, 1)
        action(m, 51)
        self.assertEqual(item(m, 1), 'AB - AB')
        self.assertEqual(action(m, 69), 1)
        self.assertEqual(rows(m), 1)
        select(m, 0)
        action(m, 51)
        targets = []
        m.hook(0xc6b54, lambda: targets.append(m.reg(1)))
        self.assertEqual(action(m, 52), 1)
        self.assertEqual(targets, [1023])

    def test_native_tables_release_between_sources_and_before_storage(self):
        m = mixed(self.image)
        action(m, 50)
        tables = [native_names(m, NAMES, offset) for offset in (0xdc, 0x134, MIX+0xac-DB, 0xb0)]
        t = m.read(m.wrappers[1]+0x20)
        m.cpu.mem_write(t+0x12, b'\0')
        seen = []
        def load():
            self.assertEqual(m.reg(0), t)
            self.assertFalse(any(m.read(table+0x24) for table in tables))
            seen.append(t)
            m.cpu.mem_write(t+0x12, b'\1')
            return 0
        m.hook(0xacd10, load)
        action(m, 51)
        self.assertEqual(action(m, 69), 1)
        self.assertEqual(seen, [t])
        self.assertEqual([item(m, i) for i in range(rows(m))], RESULTS)
        self.assertFalse(any(m.read(table+0x24) for table in tables))

    def test_failed_metadata_copy_cannot_publish_or_open_a_stale_name(self):
        m = mixed(self.image)
        done(m)
        original = m.hooks[0x76c90]
        def failed():
            original()  # stale buffer contents on error
            return -50
        m.hook(0x76c90, failed)
        for i in range(6):
            self.assertEqual(item(m, i), 'Unavailable')
        for i in range(3):
            select(m, i)
            press(m)
            self.assertEqual(screen(m), 2564)
        self.assertFalse(m.audio_requests)

    def test_native_name_handles_invalid_odd_lengths_and_unaligned_utf16(self):
        m = long_list(self.image, [0, 1, 2])
        table = native_names(m, ['A', 'A', 'CafÉA'])
        base = m.read(table+8)
        m.write(base+0x20, 0xffffffff, 2)  # invalidated handle
        m.write(base+0x28, 0x400, 3)
        m.write(base+0x30, 0x801, 10)
        m.cpu.mem_write(base+0x1001, 'CafÉA'.encode('utf-16le'))
        action(m, 51)
        self.assertEqual(action(m, 69), 1)
        self.assertEqual((rows(m), item(m, 0)), (1, 'CafÉA'))
        self.assertEqual(m.read(table+0x24), 0)

    def test_refining_after_done_considers_unseen_sixth_result(self):
        m = mixed(self.image)
        done(m)
        self.assertEqual(action(m, 53), 1)
        turn(m, 5)
        turn(m, 5)
        turn(m, 5)
        turn(m, 3)  # AS occurs only in the final podcast
        press(m)
        self.assertEqual((query(m), item(m, 1)), ('AS', RESULTS[-1]))
        done(m)
        self.assertEqual((rows(m), item(m, 0)), (1, RESULTS[-1]))

    def test_replaced_item_at_lock_is_not_loaded(self):
        m = mixed(self.image)
        action(m, 50)
        m.cpu.mem_write(m.read(m.wrappers[0]+0x20)+0x12, b'\0')
        def replace():
            m.locks.append('lock')
            m.write(m.read(QUERY+0xaac), m.wrappers[2])
            return 0
        m.hook(0x98b48, replace)
        m.hook(0xacd10, lambda: self.fail('loader received the displaced track'))
        action(m, 51)
        self.assertEqual(m.locks[-1], 'unlock')
        self.assertEqual(item(m, 1), 'Unavailable')
        self.assertFalse(m.audio_requests)

    def test_selected_arrow_reverses_ink_and_stays_aligned_beside_clear_and_done(self):
        m = Editor(self.image)
        m.rotate(-3)
        arrow = m.paint()
        m.rotate(1)
        clear = m.paint()
        # The center of a back arrow has an eleven-pixel stem, white
        # when highlighted and black when the next key is selected.
        for y in (116, 117):
            self.assertTrue(all((y, x) not in arrow and (y, x) in clear
                                for x in range(69, 80)))
        self.assertTrue(any((y, 69) in arrow for y in range(111, 115)))

    def test_back_arrow_removes_one_character_and_keeps_focus(self):
        m = mixed(self.image)
        press(m)
        self.assertEqual(query(m), 'AA')
        turn(m, -3)
        press(m)
        self.assertEqual((query(m), item(m, 1)), ('A', RESULTS[0]))
        press(m)
        self.assertEqual(query(m), 'Search')
        self.assertFalse(m.audio_requests)

    def test_substrings_in_each_category_and_back_to_typing(self):
        m = mixed(self.image)
        for sub, label in zip(('ing', 'eco', 'mix', 'and', 'ook', 'ast'), RESULTS):
            with self.subTest(sub=sub):
                action(m, 50)
                key = 0
                for ch in sub:
                    dest = ord(ch)-ord('a')
                    while key != dest:
                        delta = max(-5, min(5, dest-key))
                        turn(m, delta)
                        key += delta
                    press(m)
                self.assertEqual(query(m), sub.upper())
                done(m)
                self.assertEqual((rows(m), item(m, 0)), (1, label))
                press(m, 0x6e)
                self.assertEqual(action(m, 67), 1)
                self.assertEqual(query(m), sub[:-1].upper())
        self.assertFalse(m.audio_requests)

    def test_preview_pixels_match_result_bitmaps(self):
        m = ResultsDisplay(self.image)
        m.write(MODEL, 0x22fd4)
        m.write(LIST+0x1c, 0x621a)
        m.write(QUERY+0xa8c, 0x100a3000, 1)
        m.write(QUERY+0xa9c, 0x100a3004, 1)
        m.write(0x100a3000, 1, 2)
        m.cpu.mem_write(0x100a2012, b'\1')
        action(m, 50)
        action(m, 51)
        preview = m.paint()
        self.assertEqual(action(m, 69), 1)
        self.assertEqual(rows(m), 3)
        native = m.paint_list()
        for i in (0, 1):
            p = icon(m, i)
            bitmap = bytes(m.cpu.mem_read(p+28, 44))
            expected = {(y, x) for y in range(11) for x in range(12)
                        if bitmap[4*y+x//8] & (0x80 >> (x % 8))}
            actual = {(y, x) for y in range(11) for x in range(12)
                      if (21+13*i+y, 2+x) in preview}
            self.assertTrue(expected)
            self.assertEqual(actual, expected)
            # Row zero is highlighted, so its foreground pixels are white.
            rendered = {(y, x) for y in range(11) for x in range(12)
                        if ((4+18*i+y, 3+x) in native) == bool(i)}
            self.assertEqual(rendered, expected)
            self.assertTrue(any(((y, x) in native) == bool(i) for y in range(i*18, (i+1)*18)
                                for x in range(18, 80)))
        self.assertEqual(icon(m, 2), 0)
        self.assertTrue(any(y >= 36 and 6 <= x < 18 for y, x in native))

    def test_only_matching_cold_records_are_loaded_and_never_during_paint(self):
        m = mixed(self.image)
        done(m)
        normal, book = icon(m, 3), icon(m, 4)
        tracks = [m.read(e+0x20) for e in m.wrappers]
        for t in tracks:
            m.cpu.mem_write(t+0x12, b'\0')
        m.cpu.mem_write(tracks[1]+0xb0, b'F01\\B.AA\0')
        loads = []
        def load():
            self.assertEqual(m.locks[-1], 'lock')
            loads.append(m.reg(0))
            m.cpu.mem_write(m.reg(0)+0x12, b'\1')
            return 0
        m.hook(0xacd10, load)
        action(m, 50)
        turn(m, 1)
        press(m)  # B matches Band and Book, but not Cast
        done(m)
        self.assertEqual(loads, tracks[:2])
        self.assertEqual(m.locks[-1], 'unlock')
        for _ in range(2):
            self.assertEqual([item(m, i) for i in range(rows(m))], RESULTS[3:5])
            self.assertEqual([icon(m, i) for i in range(2)], [normal, book])
        self.assertEqual(loads, tracks[:2])

    def test_mixed_page_boundary_keeps_track_indices_relative_to_songs(self):
        m = mixed(self.image)
        index = 0x100a0000
        m.write(index, *([m.wrappers[0]]*509), m.wrappers[2])
        m.write(QUERY+0xaac, index, 510)
        action(m, 50)
        action(m, 51)
        action(m, 69)
        for _ in range(4):
            select(m, rows(m)-1)
            action(m, 51)
        self.assertEqual((rows(m), item(m, 511), item(m, 512)), (513, RESULTS[3], 'More...'))
        select(m, 512)
        action(m, 51)
        self.assertEqual((rows(m), item(m, 0)), (1, RESULTS[-1]))
        self.assertFalse(m.audio_requests)
        self.assertEqual(action(m, 53), 1)
        self.assertEqual(item(m, 1), RESULTS[0])

    def test_cold_scan_yields_after_five_loads_and_resumes_on_next_result(self):
        m = mixed(self.image)
        m.cpu.mem_write(m.read(m.wrappers[0]+0x20)+0x12, b'\0')
        index = 0x100a0000
        m.write(index, *([m.wrappers[0]]*9), m.wrappers[2])
        m.write(QUERY+0xaac, index, 10)
        loads = []
        m.hook(0xacd10, lambda: loads.append(m.reg(0)) or -50)
        action(m, 50)
        action(m, 51)
        self.assertEqual(len(loads), 2)
        action(m, 69)
        self.assertEqual((len(loads), item(m, 10)), (7, 'Searching...'))
        select(m, 10)
        action(m, 51)
        self.assertEqual((len(loads), rows(m), item(m, 12)), (9, 13, RESULTS[5]))

    def test_preview_and_done_share_order_and_do_not_duplicate_spoken_audio(self):
        m = mixed(self.image)
        self.assertEqual([item(m, i) for i in range(1, 6)], RESULTS[:5])
        done(m)
        self.assertEqual([item(m, i) for i in range(rows(m))], RESULTS)
        self.assertEqual((m.read(QUERY+0xa90), m.read(QUERY+0xaa0)), (1, 1))
        self.assertFalse(m.audio_requests)

    def test_plain_songs_and_five_distinct_monochrome_badges_on_native_results(self):
        m = mixed(self.image)
        done(m)
        images = []
        self.assertEqual(icon(m, 3), 0)
        for i in (0, 1, 2, 4, 5):
            p = icon(m, i)
            self.assertGreater(p, 0)
            top, left, h, w, stride, depth, flags, n = struct.unpack('<4I2H2I', m.cpu.mem_read(p, 28))
            self.assertEqual((top, left, stride, depth, flags, n), (0, 0, 4, 1, 0, h*4))
            self.assertTrue(8 <= h <= 13 and 8 <= w <= 14)
            images.append(bytes(m.cpu.mem_read(p+28, n)))
        self.assertEqual(len(set(images)), 5)
        self.assertEqual(icon(m, 6), 0)

    def test_artist_album_playlist_open_native_screens_and_restore_search(self):
        for row, dest, offset in ((0, 2092, 0x270), (1, 2075, 0x670),
                                  (2, 2075, 0), (2, 2060, 0)):
            with self.subTest(row=row, dest=dest):
                m = mixed(self.image, 1882)
                if dest == 2060:
                    m.write(QUERY+0x48, MIX)  # editable On-The-Go playlist
                done(m)
                select(m, row)
                self.assertEqual(action(m, 57), 0)
                press(m)
                self.assertEqual(screen(m), dest)
                if offset:
                    n = m.read(QUERY+offset) & 65535
                    self.assertEqual(bytes(m.cpu.mem_read(QUERY+offset+2, 2*n)).decode('utf-16le'), RESULTS[row])
                else:
                    self.assertEqual(m.read(QUERY+0x40), 1)
                    self.assertEqual(m.read(QUERY+0xab0), 1)
                    self.assertEqual(m.read(m.read(QUERY+0xaac)), ENTRY)
                self.assertFalse(m.audio_requests)
                landing = []
                m.write(RENDERER+0x24, LIST)
                m.write(LIST, 0x29030)
                m.write(LIST+0xa0, 6)
                m.hook(0xd10e8, lambda: landing.append(m.reg(1)) or 0)
                m.hook(0xbfdd4, lambda: 0)
                m.hook(0x9107c, lambda: 0)
                press(m, 0x6e)
                self.assertEqual(screen(m), 2564)
                self.assertEqual((query(m), landing), ('A', [row]))
                self.assertEqual(m.read(QUERY+0x40), 0)
                self.assertEqual([item(m, i) for i in range(rows(m))], RESULTS)
                press(m, 0x6e)
                press(m, 0x6e)
                self.assertEqual(screen(m), 1882)

    def test_omit_internal_podcast_playlist_but_keep_episodes(self):
        m = mixed(self.image)
        m.cpu.mem_write(MIX+0xe5, b'\x80')
        action(m, 50)
        press(m)
        done(m)
        self.assertEqual([item(m, i) for i in range(rows(m))], RESULTS[:2]+RESULTS[3:])

    def test_index_replaced_during_cold_load_invalidates_whole_page(self):
        m = mixed(self.image)
        m.cpu.mem_write(m.read(m.wrappers[0]+0x20)+0x12, b'\0')
        def replace():
            m.write(QUERY+0xaac, 0)
            return 0
        m.hook(0xacd10, replace)
        action(m, 50)
        press(m)
        self.assertEqual(item(m, 1), 'Unavailable')
        self.assertEqual(m.locks[-1], 'unlock')
        for op in (69, 52, 57, 72):
            self.assertEqual(action(m, op), 0)
        self.assertFalse(m.audio_requests)

    def test_song_book_and_podcast_play_the_original_entry(self):
        for row in (3, 4, 5):
            with self.subTest(row=row):
                m = mixed(self.image)
                done(m)
                select(m, row)
                press(m)
                self.assertEqual(m.audio_requests, [m.wrappers[row-3]])
                self.assertEqual(screen(m), 2015)

    def test_stale_catalog_rejects_actions_and_play(self):
        for field in (0xa7c, 0xa8c, 0xa9c, 0xaac):
            m = mixed(self.image)
            done(m)
            m.write(QUERY+field, 0)
            select(m, 1)
            self.assertEqual(action(m, 57), 0)
            press(m)
            self.assertEqual(screen(m), 2564)
            self.assertFalse(m.audio_requests)


if __name__ == '__main__':
    LibrarySearch.image = load_image(Path(sys.argv.pop(1)))
    unittest.main()
