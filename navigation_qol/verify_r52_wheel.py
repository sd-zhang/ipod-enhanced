"""Exercise 4G contact changes from packet decode through list dispatch.

As in verify_wheel_input, packets, clock, OS scheduling and display services
are supplied. The delivery tests also run the native input ring and UI queue.
"""
import argparse
import struct
import unittest
from pathlib import Path

from unicorn import UC_HOOK_CODE

from native_fixture import load_image
from verify_disc_fast_scroll import active, wheel_fixture
from verify_letters import EVENT, LIST, MODEL, ROW
from verify_resources import directory, records, resource_key, word
from verify_song_scroll import physical_input, songs_fixture, virtual
from verify_wheel_input import WheelInputMachine
from verify_wheel_recovery import (
    BUFFER, EVENT_POOL, Input, MESSAGE, NODE, PENDING, PUBLISHER, RECEIVER,
    RING, UI, WHEEL,
)


def lift(m, run_producer=True):
    m.packet(0x8000001a)
    if run_producer:
        m.call(0x862dc)


def touch(m, pause=25, reposition=0):
    m.now += pause - 25
    m.write(0x60005010, m.now * 1000)
    m.position = (m.position + reposition) % 96
    m.packet(0xc000001a | m.position << 16)
    m.call(0x862dc)


def dispatch(m, event=EVENT):
    if event == EVENT:
        m.write(event + 4, WHEEL, 0, 0)
    m.hook(0x5d4e4, lambda: m.reg(0))  # event runtime type
    m.hook(0x813a8, lambda: 0)
    return m.virtual(0x24, event)


def enable_queues(m):
    # The fixture normally supplies the input-task notification boundary.
    # Use the actual post, lazy event and rejection paths for release too.
    del m.hooks[0xb1394]
    for address in (0x9f5d8, 0x9fce4, 0x9fcdc, 0x87b88, 0x87d60):
        m.hook(address, lambda: 0)
    m.write(0x103c9f2c, RECEIVER)
    m.cpu.mem_write(0x1039da19, b'\x01')
    m.write(RING + 4, BUFFER, 0, 0, 0, 255)
    m.write(EVENT_POOL, MESSAGE, MESSAGE)
    Input.make_ui_room(m)
    m.queued_bytes = lambda: Input.queued_bytes(m)


class Release(unittest.TestCase):
    starts = {'names': 21, 'songs': 23, 'discs': 22, 'last': 22}

    def fixture(self, kind, mode=1, samples=8):
        if kind == 'names':
            m = WheelInputMachine(self.image, mode)
            m.write(ROW + 0x8c, 4)
            m.write(MODEL + 0x14, 4)
        else:
            discs = (1,) * 20 + (2,) * 20
            if kind != 'last':
                discs += (3,) * 20
            m = physical_input(songs_fixture(self.image) if kind == 'songs'
                               else wheel_fixture(self.image, discs), mode)
            virtual(m, 0x130, 15 if kind == 'songs' else 1, 0)
        for _ in range(samples):
            m.move()
        self.assertEqual(active(m), samples == 8)
        if samples == 8:
            self.assertEqual(m.read(ROW + 0x8c), self.starts[kind])
        m.events.clear()
        return m

    def test_lift_closes_on_ui_dispatch_without_selection_or_click(self):
        for kind, start in self.starts.items():
            with self.subTest(kind=kind):
                m = self.fixture(kind)
                state = m.read(LIST + 0xe4)
                before = bytes(m.cpu.mem_read(state, 128))
                calls = []
                for addr in (0x35c084, 0xd3aa0, 0x9107c, 0xd10e8, 0x625f4):
                    m.cpu.hook_add(UC_HOOK_CODE, lambda cpu, pc, *_: calls.append(pc),
                                   begin=addr, end=addr)
                lift(m)
                self.assertEqual(calls, [])
                self.assertEqual(bytes(m.cpu.mem_read(state, 128)), before)
                self.assertEqual(m.read(PENDING), 1)
                self.assertEqual(dispatch(m), 1)
                self.assertFalse(active(m))
                self.assertEqual(m.read(PENDING), 0)
                self.assertEqual(m.read(ROW + 0x8c), start)
                self.assertEqual(m.read(state + 120), 0)
                self.assertIn(0xd3aa0, calls)
                self.assertIn(0x9107c, calls)
                self.assertNotIn(0xd10e8, calls)
                self.assertNotIn(0x625f4, calls)
                lift(m)
                self.assertEqual(m.read(PENDING), 0)
                touch(m)
                m.move()
                self.assertEqual(m.read(ROW + 0x8c), start + 1)
                self.assertFalse(active(m))

    def test_retouch_before_ui_delivery_moves_one_row_in_both_modes(self):
        for kind, start in self.starts.items():
            for mode in (0, 1):
                for delay in (25, 300, 900):
                    with self.subTest(kind=kind, mode=mode, delay=delay):
                        m = self.fixture(kind, mode)
                        lift(m)
                        touch(m, delay)
                        m.move()
                        self.assertEqual(m.read(ROW + 0x8c), start + 1)
                        self.assertFalse(active(m))

    def test_retouch_before_producer_cannot_join_two_strokes(self):
        for kind, start in self.starts.items():
            with self.subTest(kind=kind):
                m = self.fixture(kind)
                lift(m, run_producer=False)
                touch(m, reposition=24)
                m.move()
                self.assertEqual(m.read(ROW + 0x8c), start + 1)
                self.assertFalse(active(m))

    def test_lift_during_partial_stroke_requires_64_new_counts(self):
        m = self.fixture('names', samples=7)
        lift(m)
        self.assertEqual(m.read(PENDING), 0)
        touch(m)
        for _ in range(7):
            m.move()
            self.assertFalse(active(m))
        m.move()
        self.assertTrue(active(m))

    def test_reverse_inside_letter_then_previous_run(self):
        m = self.fixture('songs')
        # The native remainder consumes the first reverse packet without
        # producing a row. Then reverse goes to B's first row, then A's.
        for expected, letter in ((23, 'B'), (20, 'B'), (0, 'A')):
            m.move(-8, 160)
            self.assertTrue(active(m))
            self.assertEqual(m.read(ROW + 0x8c), expected)
            self.assertEqual(m.read(m.read(LIST + 0xe4) + 96), ord(letter))

    def test_reverse_after_retouch_has_no_old_remainder_and_skips_headings(self):
        for kind, expected in (('names', 20), ('songs', 22), ('discs', 20)):
            with self.subTest(kind=kind):
                m = self.fixture(kind)
                lift(m)
                touch(m)
                m.move(-8)
                self.assertFalse(active(m))
                self.assertEqual(m.read(ROW + 0x8c), expected)

    def test_timeout_still_cancels_when_no_packet_arrives(self):
        for kind, start in self.starts.items():
            with self.subTest(kind=kind):
                m = self.fixture(kind)
                m.timer(999)
                self.assertTrue(active(m))
                m.timer(1)
                self.assertFalse(active(m))
                self.assertEqual(m.read(ROW + 0x8c), start)
                lift(m)
                self.assertEqual(m.read(PENDING), 0)

    def test_lift_reuses_outstanding_motion_notification_without_old_delta(self):
        for backlog in (False, True):
            with self.subTest(backlog=backlog):
                m = self.fixture('names')
                enable_queues(m)
                if backlog:
                    m.position = (m.position + 8) % 96
                    m.packet(0xc000001a | m.position << 16)
                    m.call(0x862dc)
                    self.assertEqual(m.queued_bytes(), 28)
                lift(m)
                self.assertEqual(m.queued_bytes(), 28)
                self.assertEqual(Input.publish(m, Input.raw_event(m)), 1)
                self.assertEqual(m.call(0x9f850, UI + 0x40), NODE)
                self.assertEqual(m.read(NODE + 12), MESSAGE)
                self.assertEqual(m.read(MESSAGE + 4), WHEEL)
                self.assertTrue(active(m))
                self.assertEqual(dispatch(m, MESSAGE), 1)
                self.assertFalse(active(m))
                self.assertEqual(m.read(PENDING), 0)
                self.assertEqual(m.read(ROW + 0x8c), 21)
                m.call(0xb1774, MESSAGE)

    def test_rejected_release_recovers_on_next_stroke_or_timeout(self):
        for reject in ('ring', 'pool', 'ui'):
            with self.subTest(reject=reject):
                m = self.fixture('names')
                enable_queues(m)
                if reject == 'ring':
                    Input.full_ring(m)
                lift(m)
                if reject != 'ring':
                    self.assertEqual(m.queued_bytes(), 28)
                    if reject == 'pool':
                        m.write(EVENT_POOL, 0, 0)
                    else:
                        m.write(PUBLISHER + 0x14, 0, 0)
                    self.assertEqual(Input.publish(m, Input.raw_event(m)), 0)
                self.assertEqual(m.read(PENDING), 0)
                self.assertTrue(active(m))
                if reject == 'ring':
                    m.timer()
                    self.assertFalse(active(m))
                else:
                    m.hook(0xb1394, lambda: None)
                    touch(m)
                    m.move()
                    self.assertEqual(m.read(ROW + 0x8c), 22)
                    self.assertFalse(active(m))

    def test_only_selected_music_rows_use_four_pixel_menu_timing(self):
        views = directory(self.image)['View'][1]
        for key in (0x3301, 0x3302, 0x3303, 0x3304, 0x3305,
                    0x3306, 0x3307, 0x330a, 0x330b, 0x330f):
            with self.subTest(key=hex(key)):
                normal, selected = records(views[key])
                self.assertFalse(any(word(r, 4) == 0x3180
                                     for r in records(views[resource_key(normal)])))
                label, = (r for r in records(views[resource_key(selected)])
                          if word(r, 4) == 0x3180)
                self.assertEqual(struct.unpack_from('<4I', label, 0x58), (140, 1250, 4, 25))
        for key in (0x3312, 0x3313):
            label, = (r for r in records(views[key]) if word(r, 4) == 0x3180)
            self.assertEqual(struct.unpack_from('<4I', label, 0x58), (140, 5000, 4, 25))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    Release.image = load_image(parser.parse_args().candidate)
    unittest.main(argv=[__file__], verbosity=2)
