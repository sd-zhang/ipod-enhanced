"""4G Search, from the packaged view factory through the monochrome raster."""
import struct
import sys
import unittest
from pathlib import Path
from unicorn import UC_HOOK_CODE

from native_fixture import DB, QUERY, load_image
from r52_resources import SEARCH
from verify_actions_playback import UI
from verify_actions_widgets import ActionsDisplay
from verify_disc_render import FRAMEBUFFER, pixels
from verify_disc_package import branch_target
from verify_r54 import action, done, item, rows, search, turn
from verify_r55 import press
from verify_r56 import query

# Keep LCD services away from the live MusicUI and renderer.
SURFACE, CONTEXT, CLIP = 0x100b0000, 0x100b1000, 0x100b2000
FRAME = (20, 0, 128, 150)


class Editor(ActionsDisplay):
    def call(self, pc, *args):
        if pc == 0xba5f0:
            self.write(UI, 0x26294)
            self.write(UI + 0x1c, QUERY)
            self.write(0x1041a218, 1)
            self.hook(0x64a48, lambda: {0x3300: UI, 0x2500: self.RENDERER}.get(self.reg(0), 0))
            self.dirty, self.published = [], []
            self.hook(0x39b2c, lambda: self.published.append((self.reg(1), self.reg(2))))
            self.hook(0x9100c, lambda: self.dirty.append(
                tuple(struct.unpack('<4i', self.cpu.mem_read(self.reg(1), 16)))))
        return super().call(pc, *args)

    def __init__(self, image):
        super().__init__(image, view=SEARCH)
        self.prepare_renderer()
        self.write(QUERY+0xa70, DB)
        self.write(QUERY+0xaac, 0x100a0000, 1)
        self.write(0x100a0000, 0x100a1000)
        self.write(0x100a1020, 0x100a2000)
        self.write(0x100a2024, 1, 2)
        def label():
            text = ('Alpha' if self.reg(1) == 1 else 'Baker').encode('utf-16le')
            self.cpu.mem_write(self.reg(2), struct.pack('<H', len(text)//2) + text)
            return 0
        self.hook(0x76c90, label)
        action(self, 50)
        action(self, 56)
        self.call(0xdd19c, self.RENDERER, SEARCH, 0, 30, 300)
        self.hook(0x9f9bc, lambda: 0)
        self.call(0x1cb84)
        self.write(CONTEXT+0x90, 0, 0, 128, 160)
        self.write(CONTEXT+0xa4, 1)
        self.hook(0xc0634, lambda: CONTEXT)
        self.write(0x103cdcc8, SURFACE)
        self.write(SURFACE+4, FRAMEBUFFER, 20, 1, 0, 0, 0, 128, 160, CONTEXT+0x200)
        self.hook(0x2e384, lambda: None)
        self.hook(0xbb734, lambda: None)
        self.write(self.menu+0x58, *FRAME)
        self.write(self.menu+0x78, *FRAME)
        self.published.clear()
        self.dirty.clear()

    def paint(self, clip=FRAME):
        self.write(CLIP, *clip)
        self.cpu.mem_write(FRAMEBUFFER-16, b'\xa5'*16 + bytes(2560) + b'\xa5'*16)
        # No underlying rows on a cold open. A later list paint cannot be
        # required for the editor to become visible.
        self.hook(0x38f714, lambda: 0)
        before = self.cursor
        table = self.read(self.menu)
        self.call(table + self.read(table+0x60), self.menu, self.read(self.menu+0x8c), CLIP)
        assert self.cursor == before, 'paint allocated'
        return pixels(self)

    def rotate(self, delta):
        self.hook(0x625f4, lambda: 0)
        self.call(branch_target(self.image, 0x38ff20, 0xeb), self.menu, delta & 0xffffffff)


class SearchScreen(unittest.TestCase):
    def test_activation_publishes_and_invalidates_the_newly_shown_view(self):
        m = Editor(self.image)
        self.assertEqual(m.read(m.menu+0xa0), rows(m))
        action(m, 71)
        self.assertIn((0x564d6178, 0x621a), m.published)
        self.assertIn(FRAME, m.dirty)

    def test_first_frame_has_field_caret_and_alphabet_before_row_binding(self):
        m = Editor(self.image)
        m.write(m.menu+0x90, 0)
        m.write(m.menu+0xa0, 0)
        a = m.paint()
        self.assertTrue(all((87, x) in a for x in range(3, 147)))
        self.assertTrue(all((y, 7) in a for y in range(90, 102)))
        self.assertGreater(sum(108 < y < 125 and 22 < x < 140 for y, x in a), 70)
        self.assertFalse(any(y < 87 for y, x in a))

    def test_query_and_preview_are_drawn_and_delete_restores_pixels(self):
        m = Editor(self.image)
        before = m.paint()
        self.assertEqual(action(m, 51), 1)
        a = m.paint()
        self.assertTrue(any(y < 85 for y, x in a))
        self.assertGreater(sum(88 < y < 103 and 5 < x < 23 for y, x in a), 18)
        self.assertEqual(action(m, 68), 1)
        self.assertNotEqual(a, m.paint())
        self.assertEqual(action(m, 67), 1)
        self.assertEqual(m.paint(), a)
        self.assertEqual(action(m, 67), 1)
        self.assertEqual(m.paint(), before)

    def test_clear_and_done_are_reachable_without_traversing_the_alphabet(self):
        m = search(self.image)
        press(m)
        turn(m, -2)
        press(m)
        self.assertEqual(query(m), 'Search')
        self.assertFalse(m.audio_requests)
        turn(m, 2)
        press(m)
        turn(m, -1)
        press(m)
        self.assertEqual((rows(m), item(m, 0)), (1, 'A - A'))
        press(m, 0x6e)
        self.assertEqual(query(m), 'A')
        done(m)
        self.assertFalse(m.audio_requests)

    def test_long_query_draws_the_insertion_end_and_backspacing_brings_it_back(self):
        m = Editor(self.image)
        drawn = []
        def observe(cpu, pc, size, context):
            drawn.append(bytes(cpu.mem_read(m.reg(1), 32)).split(b'\0')[0])
        m.cpu.hook_add(UC_HOOK_CODE, observe, begin=0x5aed8, end=0x5aed8)
        for delta in (5, 5, 5, 5, 2):
            m.rotate(delta)
        for _ in range(30):
            action(m, 51)
        m.rotate(1)
        action(m, 51)
        field = (87, 0, 105, 150)
        frame = m.paint(field)
        self.assertEqual(len(drawn), 1)
        self.assertTrue(drawn[0].endswith(b'wwwx'))
        self.assertLess(len(drawn[0]), 31)
        self.assertTrue(any(all((y, x) in frame for y in range(90, 102)) for x in range(120, 146)))
        for _ in range(28):
            action(m, 67)
        m.paint(field)
        self.assertEqual(drawn[-1], b'www')

    def test_moving_only_the_keyboard_does_not_repaint_or_fetch_songs(self):
        m = Editor(self.image)
        action(m, 51)
        m.rotate(1)
        a = m.paint()
        self.assertEqual(m.dirty[-1], (107, 0, 128, 150))
        m.hook(0x76c90, lambda: self.fail('ribbon fetched metadata'))
        self.assertEqual(m.paint(m.dirty[-1]), {(y, x) for y, x in a if y >= 107})
        m.write(m.menu+0x78, 87, 25, 126, 126)
        self.assertEqual(m.paint(), {(y, x) for y, x in a if 87 <= y < 126 and 25 <= x < 126})
        m.write(m.menu+0x20, 0)
        self.assertFalse(m.paint())

    def test_space_only_separates_words(self):
        m = search(self.image)
        press(m, 0x5a)
        self.assertEqual(query(m), 'Search')
        press(m)
        press(m, 0x5a)
        press(m, 0x5a)
        turn(m, 1)
        press(m)
        self.assertEqual(query(m), 'A B')

    def test_back_from_done_restores_the_editor_and_preserves_the_query(self):
        m = Editor(self.image)
        action(m, 51)
        a = m.paint()
        self.assertEqual(action(m, 69), 1)
        self.assertFalse(m.paint())  # full list forwarded to Apple's paint entry
        self.assertEqual(action(m, 53), 1)
        self.assertEqual(m.paint(), a)


if __name__ == '__main__':
    SearchScreen.image = load_image(Path(sys.argv.pop(1)))
    unittest.main()
