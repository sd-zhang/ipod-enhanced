"""Execute the monochrome slide controller with a supplied clock and timer events.

The real controller sets up both views, chooses reversal or fresh animation,
computes every position and stops the slide. Bitmap capture, display, OS
timer registration and widget visibility are supplied, with no LCD timing.
"""
import argparse
import unittest
from pathlib import Path

from native_fixture import NativeMachine, load_image


def replay(image, elapsed=None, direction=1, origin=1000000, preparation=0):
    m = NativeMachine(image)
    m.cpu.mem_map(0x60005000, 0x1000)  # r68 reads the microsecond counter.
    controller, source, target, table, app, event = range(0x10001000, 0x10007000, 4096)
    for obj in (controller, source, target):
        m.write(obj, table)
        m.write(obj + 0x58, 0, 0, 110, 160)
    m.write(app + 8, app + 0x400)
    m.write(event + 4, m.read(0x812f0))
    m.write(table + 0x50, 0x200)
    m.write(table + 0x90, 0x204)
    for address in (table + 0x200, table + 0x204, 0x13bb88, 0xad740,
                    0xd1930, 0xd1770, 0xcdd84, 0xd3aa0, 0xd2bd0,
                    0xca994, 0x48240, 0x9107c):
        m.hook(address, lambda: 0)
    now = origin
    m.hook(0x87cec, lambda: now & 0xffffffff)

    def active():
        return m.cpu.mem_read(controller + 0x98, 1)[0]

    def start(old, new, axis, wait=0):
        nonlocal now
        m.call(0xd3b2c, controller)
        m.call(0xd2c80, controller, old, new, axis, 30, 300)
        now += 1000 * wait
        m.call(0xe5258, app)

    if elapsed is not None:
        start(target, source, direction ^ 1)
        # The UI may be busy when the final timer expires. Leave it queued.
        for tick in range(30, min(270, elapsed) + 1, 30):
            now = origin + 1000 * tick
            m.call(0x812b4, controller, event)
        now = origin + 1000 * elapsed

    start(source, target, direction, preparation)
    positions = []
    coordinate = controller + (0x204 if direction < 2 else 0x200)
    for tick in range(11):
        if not active():
            return positions + [0]
        positions.append(int.from_bytes(m.cpu.mem_read(coordinate, 4), 'little', signed=True))
        now += 30000
        m.call(0x812b4, controller, event)
    raise AssertionError('slide did not complete')


class Slide(unittest.TestCase):
    def test_fresh_after_slow_preparation(self):
        expected = [160, 157, 145, 128, 105, 80, 56, 34, 16, 4, 0]
        self.assertEqual(replay(self.stock), expected)
        self.assertEqual(replay(self.image, preparation=500), expected)

    def test_active_reversal_preserves_stock_curve(self):
        for direction in range(4):
            for elapsed in (0, 15, 30, 90, 149, 270, 299, 300):
                with self.subTest(direction=direction, elapsed=elapsed):
                    self.assertEqual(replay(self.image, elapsed, direction),
                                     replay(self.stock, elapsed, direction))

    def test_overdue_reversal_restarts_instead_of_cutting(self):
        self.assertEqual(replay(self.stock, 301), [0])
        for direction in range(4):
            expected = replay(self.stock, direction=direction)
            self.assertEqual(len(expected), 11)
            for elapsed in (301, 315, 400, 1000, 4294967):
                with self.subTest(direction=direction, elapsed=elapsed):
                    self.assertEqual(replay(self.image, elapsed, direction), expected)

    def test_wrapped_clock(self):
        for elapsed in (140, 300, 301, 700):
            self.assertEqual(replay(self.image, elapsed, origin=0xfffe0000),
                             replay(self.stock, min(300, elapsed)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    Slide.stock = load_image(Path('iPod_4.3.1.1.ipsw'))
    Slide.image = load_image(args.candidate)
    unittest.main(argv=['verify_slide'], verbosity=2)
