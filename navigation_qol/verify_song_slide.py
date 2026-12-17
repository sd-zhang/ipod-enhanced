"""Songs Center through playback notification, Now Playing and slide timers.

Use Apple's event payload, task routing, Music UI handler, Renderer and slide
controller. The fixture supplies the disk queue, decoder, task scheduler,
widget lookup, visibility, raster and clock. Delay only delivery of the
event that the audio start itself posts. No Back command precedes Center.
"""

import argparse
from pathlib import Path
import unittest
from native_fixture import DB, QUERY, RENDERER, NativeMachine, load_image
from verify_actions_playback import playback_machine, UI
from verify_native import RETURN, arm

CURVE = [160, 157, 145, 128, 105, 80, 56, 34, 16, 4, 0]


def open_song(image, delivery, kind=0, change=False, unrelated=False, both_visible=False):
    R = RENDERER
    m = playback_machine(image, 2075)
    m.cpu.mem_map(0x60005000, 0x1000)  # r68 reads the microsecond counter.
    m.call(0x95374)
    m.call(0xE2D40, UI)
    assert m.run(2075) == 0xC0000002
    aud, seg, vt, screen, songs, playing, labels, other, group, app, ev, task = range(
        0x10060000, 0x10090000, 0x4000
    )
    # Query registration and initialized delivery flag of 3.1.1.
    assert m.read(0x10393910) & 0xFF == 1
    if delivery == "inline":
        m.write(0x10393910, 0)
    m.write(DB + 4, aud)
    m.write(playing + 0x1C, 0x2626)
    m.write(labels + 0x1C, 0x3312)
    m.write(other + 0x1C, 0x3313)
    m.write(group + 0x1C, 0xFF20)
    m.write(m.read(m.wrappers[1] + 32) + 0xA4, kind << 16)
    m.hook(m.method_address(26, 0x139), lambda: kind)
    m.write(aud, DB)
    m.write(0x1041F138, UI)
    m.write(UI + 12, task)
    m.write(QUERY + 0x3C, 0x89280)
    assert m.call(0x4A8DC, aud + 0x238) == 0
    assert m.call(0x4A888, QUERY + 4, 0x4DF74, QUERY) == 0
    assert m.call(0x97650, aud + 0x238, QUERY + 4) == 0
    # Visible and hidden panel bits from the stock View 2626 tree.
    for obj in (screen, songs, playing, labels, other, group):
        m.write(obj, vt)
        m.write(obj + 0x58, 0, 0, 110, 160)
        m.write(obj + 0x10, screen if obj in (songs, playing) else group)
    m.write(R, 0x23D7C)
    m.write(R + 0x18, screen)
    m.write(R + 0x20, songs)
    m.write(app + 8, app + 0x400)
    m.write(ev + 4, m.read(0x812F0))
    for offset in (0x50, 0x90, 0xD0, 0xE4, 0xE8, 0x10):
        m.write(vt + offset, 0x400 + offset)
        m.hook(vt + 0x400 + offset, lambda: 0)
    visible = [labels]
    m.write(labels + 0x20, 0x4A00)
    m.write(other + 0x20, 0x5A00)
    queries = []

    def selected_panel():
        assert (m.reg(0), m.reg(1), m.reg(2)) == (group, 0x1800, 0x800)
        queries.append(visible[0])
        return visible[0]

    m.hook(vt + 0x4E4, selected_panel)

    def visibility():
        p = m.reg(0)
        if p in (labels, other):
            m.write(p + 0x20, 0x4A00 if m.reg(1) else 0x5A00)
            if m.reg(1):
                visible[0] = p
        return 0

    m.hook(vt + 0x490, visibility)
    m.hook(vt + 0x410, lambda: screen if m.reg(0) == screen else 0)
    m.hook(
        0x63F30, lambda: {0x3312: labels, 0x3313: other, 0x2626: playing, 0x261D: group}[m.reg(2)]
    )
    m.hook(0x851D8, lambda: 0)
    for addr in (
        0x13BB88,
        0xAD740,
        0xD1930,
        0xD1770,
        0xCDD84,
        0xD3AA0,
        0xD2BD0,
        0xCA994,
        0x48240,
        0x9107C,
    ):
        m.hook(addr, lambda: 0)
    t = 1000000
    m.hook(0x87CEC, lambda: t)
    m.hook(0x9F9BC, lambda: task)

    # Let the native audio start post plsp after selecting the entry.
    def start():
        m.write(aud + 0x2A8, m.reg(1))
        return 0

    m.hook(0xA92D8, start)
    m.hook(0xA7C5C, lambda: m.write(m.reg(3), seg) or 0)
    for addr in (
        0x791A8,
        0x92D2C,
        0x8B7B4,
        0x8B7DC,
        0x78924,
        0xDC9BC,
        0xE19E4,
        0xE1C20,
        0xDCE9C,
        0xDCC74,
        0xE1FC4,
        0x6EAF4,
        0x6C06C,
        0xDC280,
        0xA0AE8,
        0xD1C3C,
        0x6C298,
        0xFB108,
    ):
        m.hook(addr, lambda: 0)
    m.hook(0x6BAB4, lambda: 1)
    m.hook(0x6C280, lambda: R)
    updates = []
    m.hook(0x39B2C, lambda: updates.append((m.reg(1), m.reg(2))) or 0)
    pending = []
    m.hook(0xC7DC0, lambda: pending.append((m.reg(1), m.reg(0))) or 0)
    for address in (0xA8BE8, 0xE0DE4, m.method_address(3, 0x99), m.method_address(3, 0x8A)):
        del m.hooks[address]

    def active():
        return m.cpu.mem_read(screen + 0x98, 1)[0]

    assert m.run(2076, m.event) == 0xC0000002
    assert m.read(aud + 0x2A8) == m.wrappers[1]
    assert m.read(R + 0x20) == playing and active()
    assert visible[0] == (other if kind else labels)
    assert len(pending) == int(delivery != "inline")

    if change:
        m.write(m.read(m.wrappers[1] + 32) + 0xA4, (1 - kind) << 16)
    if both_visible:
        # On the first reveal of View 2626, both children can have 0x4a00.
        # The parent still selects the first matching child, 3312.
        assert visible[0] == labels
        m.write(other + 0x20, 0x4A00)
    if unrelated:
        m.write(playing + 0x1C, 0x260E)

    def deliver():
        dest, event = pending.pop()
        assert dest == UI and m.read(m.read(event + 8) + 4) == 0x33000020
        before = list(updates)
        queries.clear()
        assert m.call(0x80FF0, dest, event) == 1
        assert updates == before + before
        # A hidden destination can go directly to native cancellation.
        # A real switch on an ambiguous first reveal must query again after it.
        assert len(queries) == (2 if both_visible and change else 1), queries
        assert visible[0] == (other if kind ^ change else labels)
        if active():
            assert m.read(R + 0xDC) == screen

    assert (0x53747220, 0x3320) in updates
    if delivery == "early":
        deliver()
    m.call(0xE5258, app)
    result = []
    for tick in range(11):
        if tick:
            t += 30000
            if active():
                m.call(0x812B4, screen, ev)
        if delivery == tick:
            deliver()
        result.append(m.read(screen + 0x204) if active() else 0)
    assert not pending and not active()
    return result


class SongSlide(unittest.TestCase):
    def test_custom_show_and_missing_widget_return_to_music_ui(self):
        for kind in (0, 1):
            for custom in (False, True):
                m = NativeMachine(self.image)
                table, screen = 0x10004000, 0x10006000
                m.write(RENDERER, table if custom else 0x23D7C)
                m.write(RENDERER + 0x18, screen)
                m.write(table + 0xAC, 0x200)
                calls = []
                m.hook(table + 0x200, lambda: calls.append((m.reg(0), m.reg(1))) or 0)
                m.hook(0x63F30, lambda: calls.append((m.reg(0), m.reg(1), m.reg(2))) or 0)
                # Stop just as Music UI resumes. Seed its enclosing return.
                m.hook(0xE0EB0, lambda: m.cpu.reg_write(arm.UC_ARM_REG_LR, RETURN))
                m.call(0xE0E80, RENDERER, kind)
                panel = 0x3312 + kind
                self.assertEqual(calls, [(RENDERER, panel) if custom else (RENDERER, screen, panel)])

    def test_stock_queued_refresh_cuts_the_slide(self):
        self.assertEqual(open_song(self.stock, "early"), [0] * 11)
        self.assertEqual(open_song(self.stock, 0), [0] * 11)

    def test_refresh_before_first_paint_keeps_full_slide(self):
        self.assertEqual(open_song(self.image, "early"), CURVE)

    def test_both_panel_types_keep_timer_and_metadata(self):
        for kind in (0, 1):
            for delivery in (0, 4, 10, "inline"):
                with self.subTest(kind=kind, delivery=delivery):
                    self.assertEqual(open_song(self.image, delivery, kind), CURVE)

    def test_real_panel_switch_still_cancels(self):
        for kind in (0, 1):
            self.assertEqual(open_song(self.image, 0, kind, change=True), [0] * 11)

    def test_first_reveal_uses_parent_selection_when_both_panels_are_visible(self):
        self.assertEqual(open_song(self.image, 0, both_visible=True), CURVE)
        self.assertEqual(open_song(self.image, 0, change=True, both_visible=True), [0] * 11)

    def test_other_destination_keeps_stock_behavior(self):
        self.assertEqual(open_song(self.image, 0, unrelated=True), [0] * 11)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    SongSlide.stock = load_image(Path("iPod_4.3.1.1.ipsw"))
    SongSlide.image = load_image(args.candidate)
    unittest.main(argv=["verify_song_slide"], verbosity=2)
