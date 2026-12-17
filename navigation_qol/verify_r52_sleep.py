"""4G Sleep Timer integration through native playback and power dispatch.

Storage, OS timers and hardware power are supplied. The UI test drives the
installed classifier, request loop, timer setter, expiry and play accounting.
A separate delayed-IRQ test checks the actual final PCM and drain.
"""
import argparse
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

from unicorn import arm_const as arm

from native_fixture import APP, DB, QUERY, REPO, load_image
from verify_native import REG, STACK
from verify_r52_queue import AUDIO, HANDOFF, QUEUE, UI, live_queue

STATE, SELECTED, STATUS = 0x14534664, 0x1452f0a0, 0x1039030c
REQUEST, OWNER, OUTPUT = 0x10090000, 0x10091000, 0x10092000
ENGINE, SOURCE, DECODER = 0x100a0000, 0x100a6000, 0x100a7000


def select(m, row, cookie):
    m.write(AUDIO + 0x2a8, m.items[row])
    m.write(AUDIO + 0xc, REQUEST)
    m.write(REQUEST + 0x14, 0x74706c79)
    m.write(REQUEST + 0x24, 0x46494c45)
    m.cpu.mem_write(REQUEST + 0x2b6, b'\1')
    m.write(REQUEST + 0x2cc, cookie)
    m.write(HANDOFF, cookie & 0x7fffffff, cookie)
    m.write(HANDOFF + 40, REQUEST, cookie)
    m.write(SELECTED, cookie)
    m.write(STATUS, 0)


def player(image, row=1):
    m = live_queue(image, current=row)
    m.events = []
    m.tracks = [m.read(x + 0x20) for x in m.items]
    for i, track in enumerate(m.tracks):
        m.write(track + 0xc, 0x46494c45)
        m.write(track + 0x28, 1)
        m.write(track + 0x30, 1 if i < 3 else 2)
        m.write(track + 0x88, 1 if i < 2 else 2)
    select(m, row, 0x80000007)
    m.write(UI + 0x1868, 65535)
    m.write(OWNER + 0x18, UI)
    m.write(OUTPUT, OUTPUT + 0x100)
    m.write(OUTPUT + 0x18c, 0x100)
    m.write(AUDIO + 0x29a0, 1)
    m.hook(0x3f0d8, lambda: None)
    m.hook(0xe2454, lambda: None)
    m.hook(0x93f34, lambda: 100)
    m.hook(0xdc944, lambda: m.write(m.reg(1), 99000) or 0)
    m.hook(0xdc9e8, lambda: 0)
    m.hook(0xa7f48, lambda: m.events.append('advance'))
    m.hook(0xaaa50, lambda: 1)
    for addr in (0xd9a60, 0x960e4):
        m.hook(addr, m.allocate)
    for addr in (0xd9a50, 0xd915c, 0x96070):
        m.hook(addr, m.free)
    m.hook(0xd7980, lambda: m.allocations[m.reg(0)])
    assert m.call(0xe9a8c, 0x1041a218) == 0x1041a218
    m.write(OWNER, 0x25b54)
    m.write(UI, 0x26294)
    m.call(0xbac78, OWNER, 0x3280)
    m.call(0xbac78, UI, 0x3300)
    assert m.call(0x70290) == OWNER
    m.hook(0x6c298, lambda: APP)
    m.hook(0x6c04c, lambda: OUTPUT)
    m.hook(OUTPUT + 0x200, lambda: 0)
    m.hook(0x93ebc, lambda: m.write(m.reg(0), 123))
    m.hook(0xda640, lambda: None)
    m.hook(0xd927c, lambda: m.events.append('sleep'))
    for addr in (0xe1fc4, 0xd3aa0, 0xc7f20, 0xd1638, 0x66fc8):
        m.hook(addr, lambda: None)

    m.timer_events = []
    m.hook(0xc7f20, lambda: m.timer_events.append(m.reg(0)))
    m.hook(0x39b2c, lambda: m.timer_events.append((m.reg(0), m.reg(1), m.reg(2))))
    # Supply storage, observers and decoder services. The stopped Next,
    # queue traversal and selection run from the packaged firmware.
    for addr in (0x785a4,0xc77d4,0x8b7b4,0x8b7dc,0x8b7a0,0xa9e58,0xaa650,0x654c0,
                 0xdb35c,0x78924,0xa8620,0x97650,0xa91d4,0x16f738,0x16f86c,0x16f5fc,0x535c0,
                 0xa7acc,0x9b640):
        m.hook(addr, lambda: 0)
    m.hook(0x9d5e0, lambda: 0x100d0000)
    m.hook(0xa8be8, lambda: m.events.append('play') or 0)

    def stop():
        if not m.read(AUDIO + 0x2768):
            return 0
        assert (m.reg(0), m.reg(2)) == (AUDIO, 1)
        assert not m.cpu.mem_read(AUDIO + 0x29b1, 1)[0], 'stop within request iterator'
        m.events.append('stop')
        m.write(AUDIO + 0x2768, 0)
        return 0

    def read_string():
        assert m.reg(0) - DB in (0x134, 0xdc)
        data = m.strings[m.reg(1)][1]
        m.cpu.mem_write(m.reg(2), (len(data) // 2).to_bytes(2, 'little') + data)
        return 0

    m.hook(0xa9e74, stop)
    m.hook(0x76c90, read_string)
    return m


def end(m, forced=False, failed=False):
    m.write(ENGINE + 0xe7c, SOURCE)
    m.write(ENGINE + 0x1940, 1)
    m.write(DECODER + 0xc, int(failed))
    m.write(STACK + 0x68, int(forced))
    m.cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
    for i, val in ((0, int(not forced)), (4, ENGINE), (5, ENGINE), (7, DECODER),
                   (8, ENGINE + 0x1000)):
        m.cpu.reg_write(REG[i], val)
    m.hook(0x358ed0, lambda: m.events.append('trim'))
    m.hook(0x116e94, lambda: m.events.append('drain'))
    m.cpu.emu_start(0x11656c, 0x1165c0, count=100000)
    assert m.cpu.reg_read(arm.UC_ARM_REG_PC) == 0x1165c0
    assert m.cpu.reg_read(arm.UC_ARM_REG_SP) == STACK
    m.write(STATUS, 2)


class SleepTimer(unittest.TestCase):
    def arm(self, m, mode=1):
        self.assertEqual(m.call(self.entry, UI, mode), 1)
        self.assertEqual(m.read(STATE), mode)

    def test_stopped_successor_or_queue_end_before_sleep(self):
        if not self.endings:
            self.skipTest('r61 stopped selection')
        cases = [(1, 1), (2, 2), (4, 1), (4, 2)]
        if self.disc:
            cases += [(1, 3), (2, 3), (4, 3)]
        for row, mode in cases:
            with self.subTest(row=row, mode=mode):
                m = player(self.image, row)
                m.write(AUDIO + 0x2778, 60000)
                self.arm(m, mode)
                end(m)
                m.call(0x899d8, AUDIO)
                self.assertEqual(m.events, ['trim', 'drain', 'stop', 'sleep'])
                self.assertEqual(m.read(AUDIO + 0x2a8), m.items[row + 1] if row < 4 else 0)
                self.assertEqual(m.read(AUDIO + 0x2778), 0)
                self.assertEqual(m.read(AUDIO + 0x2768), 0)
                self.assertIn(0x27800008, m.timer_events)
                self.assertEqual(m.read(m.tracks[row] + 0x90), 1)

    def test_status_property_visibility_and_sorted_album(self):
        if not self.endings:
            self.skipTest('r61 status bar')
        full = self.image[0x766b8:0x766bc] in (b'r63\0', b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0')
        track, album = (b'Track\0', b'Album\0') if full else (b'Trk\0', b'Alb\0')
        cases = [(1, track, 1), (2, album, 4), (2, album, 18)]
        if self.disc:
            cases.append((3, b'Disc\0', 18))
        for mode, label, order in cases:
            with self.subTest(mode=mode, order=order):
                m = player(self.image)
                m.write(QUEUE + 0xa8, order)
                self.assertEqual(m.call(self.available, UI, mode), 1)
                self.arm(m, mode)
                self.assertEqual(m.timer_events, [0x27800007, (UI, 0x53747220, 0x3366)])
                self.assertEqual(m.call(0x26294 + m.read(0x262e4), UI, 0x53747220,
                                        0x3366, OUTPUT + 0x300), 1)
                self.assertEqual(m.cpu.mem_read(m.read(OUTPUT + 0x300), len(label)), label)
                self.assertEqual(m.read(UI + 0x1868), 65535)
                self.assertEqual(m.read(UI + 0x1870), 0)
                m.call(0xa9e34, AUDIO, 0)
                self.assertEqual(m.timer_events[-1], 0x27800008)
                self.assertEqual(m.read(STATE), 0)

    def test_last_pcm_then_native_expiry_once_with_repeat(self):
        for repeat in (0, 1, 2):
            with self.subTest(repeat=repeat):
                m = player(self.image)
                m.write(QUEUE + 0xdc, repeat)
                m.write(QUEUE + 0xe4, 3)
                self.arm(m)
                self.assertEqual(m.read(HANDOFF + 44), 0)
                self.assertEqual(m.call(0x899d8, AUDIO), 0)  # elapsed threshold exceeded
                self.assertEqual(m.events, [])
                end(m)
                self.assertEqual(m.events, ['trim', 'drain'])
                m.call(0x899d8, AUDIO)
                self.assertEqual(m.events, ['trim', 'drain', 'stop', 'sleep'])
                self.assertEqual(m.read(STATE), 0)
                self.assertEqual(m.read(m.tracks[1] + 0x90), 1)
                self.assertEqual(m.read(UI + 0x1868), 65535)
                self.assertEqual(m.read(QUEUE + 0xdc), repeat)

    def test_disc_continues_to_its_last_track_and_cues_next_disc(self):
        if not self.disc:
            self.skipTest('r64 disc ending')
        for first, second, third in ((0, 1, 2), (10, 10, 11)):
            m = player(self.image, 0)
            for track, number in zip(m.tracks, (first, second, third)):
                m.write(track + 0x88, number | (11 << 16))
            self.arm(m, 3)
            m.call(0x899d8, AUDIO)
            self.assertEqual(m.events, ['advance'])
            self.assertEqual(m.read(HANDOFF + 48), m.items[1])
            select(m, 1, 8)
            m.call(0x899d8, AUDIO)
            self.assertEqual(m.read(STATE), 3)
            self.assertEqual(m.read(HANDOFF + 44), 0)
            end(m)
            m.call(0x899d8, AUDIO)
            self.assertEqual(m.events, ['advance','trim','drain','stop','sleep'])
            self.assertEqual(m.read(AUDIO + 0x2a8), m.items[2])
            self.assertEqual(m.read(AUDIO + 0x2778), 0)

    def test_disc_rechecks_queue_edits_and_manual_skip(self):
        if not self.disc:
            self.skipTest('r64 disc ending')
        for manual in (False, True):
            m = player(self.image, 0)
            self.arm(m, 3)
            if manual:
                select(m, 1, 0x80000008)
                m.call(0x899d8, AUDIO)
                self.assertEqual(m.read(STATE), 0)
                self.assertNotIn('sleep', m.events)
            else:
                m.write(m.tracks[1] + 0x88, 2)
                m.write(QUEUE + 0xe0, m.read(QUEUE + 0xe0) + 1)
                m.call(0x899d8, AUDIO)
                self.assertEqual(m.events, [])
                self.assertEqual(m.read(HANDOFF + 44), 0)
                end(m)
                m.call(0x899d8, AUDIO)
                self.assertEqual(m.events, ['trim','drain','stop','sleep'])

    def test_album_spans_discs_and_allows_intermediate_handoff(self):
        for join in ('disc', 'album string alias', 'artist string alias', 'compilation'):
            with self.subTest(join=join):
                m = player(self.image)
                if join == 'compilation':
                    for track in m.tracks[1:3]:
                        m.cpu.mem_write(track + 0x11, b'\2')
                    m.write(m.tracks[2] + 0x28, 2)
                elif 'alias' in join:
                    m.write(m.tracks[2] + (0x30 if 'album' in join else 0x28), 3)
                self.arm(m, 2)
                m.call(0x899d8, AUDIO)
                self.assertEqual(m.events, ['advance'])
                self.assertEqual(m.read(HANDOFF + 44), 0x80000007)
                self.assertEqual(m.read(HANDOFF + 48), m.items[2])
                select(m, 2, 8)
                m.call(0x899d8, AUDIO)
                self.assertEqual(m.events, ['advance'])
                self.assertEqual(m.read(HANDOFF + 44), 0)
                end(m)
                m.call(0x899d8, AUDIO)
                self.assertEqual(m.events, ['advance', 'trim', 'drain', 'stop', 'sleep'])

    def test_different_artist_or_end_of_queue_with_repeat_all(self):
        for row in (1, 4):
            with self.subTest(row=row):
                m = player(self.image, row)
                m.write(m.tracks[2] + 0x28, 2)
                m.write(QUEUE + 0xdc, 1)
                self.arm(m, 2)
                end(m)
                m.call(0x899d8, AUDIO)
                self.assertEqual(m.events, ['trim', 'drain', 'stop', 'sleep'])

    def test_reject_missing_or_unsafe_context(self):
        for at, value, mode in ((SELECTED, 0, 1), (HANDOFF + 32, 1, 1),
                                (HANDOFF + 40, 0, 1), (REQUEST + 0x14, 0, 1),
                                (AUDIO + 0x2768, 0, 1), (QUERY + 0x44, 0, 1),
                                (QUEUE + 0xe4, 3, 2), (QUEUE + 0xe4, 0x240, 2),
                                (QUEUE + 0xdc, 2, 2), (UI + 0x1868, 30, 1),
                                (STATUS, 2, 1)):
            with self.subTest(at=hex(at), value=value):
                m = player(self.image)
                m.write(at, value)
                self.assertEqual(m.call(self.entry, UI, mode), 0)
                self.assertEqual(m.read(STATE), 0)
        m = player(self.image)
        m.write(m.tracks[1] + 0x30, 0)
        self.assertEqual(m.call(self.entry, UI, 2), 0)
        self.arm(m, 1)

    def test_expiry_runs_the_native_stop_and_releases_the_request(self):
        m = player(self.image)
        del m.hooks[0xa9e74]
        m.hook(0xe0d6c, lambda: m.events.append('stop'))
        m.hook(0xdcd48, lambda: None)
        m.hook(0x4d4bc, lambda: None)
        m.hook(0xc77d4, lambda: None)
        self.arm(m)
        end(m)
        self.assertEqual(m.call(0x899d8, AUDIO), 0)
        self.assertEqual(m.events, ['trim', 'drain', 'stop', 'sleep'])
        self.assertEqual(m.read(AUDIO + 0x2768), 0)
        self.assertEqual(m.read(AUDIO + 0xc), 0)
        self.assertEqual(m.freed.count(REQUEST), 1)
        m.call(0x899d8, AUDIO)
        self.assertEqual(m.events.count('sleep'), 1)

    def test_manual_skip_or_stop_or_off_cancels(self):
        for action in ('manual', 'stop', 'off', 'cancel'):
            with self.subTest(action=action):
                m = player(self.image)
                self.arm(m, 2)
                if action == 'manual':
                    select(m, 2, 0x80000008)
                    m.call(0x899d8, AUDIO)
                elif action == 'stop':
                    m.call(0xa9e34, AUDIO, 0)
                elif action == 'off':
                    m.call(0xca38c, OWNER, 65535)
                else:
                    self.arm(m, 0)
                self.assertEqual(m.read(STATE), 0)
                self.assertNotIn('sleep', m.events)

    def test_pause_keeps_timer_but_forced_or_failed_completion_cannot_sleep(self):
        for event in ('pause', 'forced', 'failed', 'no EOF', 'changed cookie'):
            with self.subTest(event=event):
                m = player(self.image)
                self.arm(m)
                if event == 'pause':
                    m.write(AUDIO + 0x2768, 2)
                    m.write(STATUS, 1)
                    m.call(0x899d8, AUDIO)
                    self.assertEqual(m.events, [])
                    self.assertEqual(m.read(STATE), 1)
                    m.write(AUDIO + 0x2768, 1)
                if event == 'changed cookie':
                    m.write(SELECTED, 999)
                if event != 'no EOF':
                    end(m, event == 'forced', event == 'failed')
                else:
                    m.write(STATUS, 2)
                m.call(0x899d8, AUDIO)
                expected = ['stop', 'sleep'] if event == 'pause' else ['advance']
                self.assertEqual(m.events[-len(expected):], expected)
                self.assertEqual(m.read(STATE), 0)

    def test_native_expiry_respects_output_and_app_veto(self):
        for app in (True, False):
            m = player(self.image)
            self.arm(m)
            if app:
                m.cpu.mem_write(APP + 0x50, b'\1')
            else:
                m.hook(OUTPUT + 0x200, lambda: 1)
            end(m)
            m.call(0x899d8, AUDIO)
            self.assertEqual(m.events, ['trim', 'drain', 'stop'])
            self.assertEqual(m.read(STATE), 0)

    def test_original_minute_choices_cancel_custom_sleep(self):
        for minutes in (15, 30, 60, 90, 120):
            m = player(self.image)
            m.hook(0xd263c, lambda: None)
            m.hook(0xcdd84, lambda: m.events.append((m.reg(0), m.reg(1))))
            m.hook(0xd2bd0, lambda: None)
            self.arm(m)
            m.call(0xca38c, OWNER, minutes)
            self.assertEqual(m.read(STATE), 0)
            self.assertEqual(m.events, [(OWNER + 0x70, min(minutes, 30) * 60000)])
            self.assertEqual(m.read(UI + 0x1868), minutes if minutes <= 30 else minutes - 30)

    def test_preflight_does_not_displace_a_running_sleep_timer(self):
        m = player(self.image)
        m.write(UI + 0x1868, 15)
        for shuffle in (False, True):
            m.write(QUEUE + 0xe4, 3 if shuffle else 0x40)
            self.assertEqual(m.call(self.available, UI, 2), int(not shuffle))
            if self.disc:
                self.assertEqual(m.call(self.available, UI, 3), int(not shuffle))
            self.assertEqual(m.call(self.available, UI, 1), 1)
            self.assertEqual(m.read(UI + 0x1868), 15)
            self.assertEqual(m.read(STATE), 0)
            self.assertEqual(m.read(HANDOFF + 44), 0x80000007)
        m.call(0xca38c, OWNER, 65535)
        self.arm(m)
        before = bytes(m.cpu.mem_read(STATE, 32))
        self.assertEqual(m.call(self.available, UI, 2), 0)
        self.assertEqual(bytes(m.cpu.mem_read(STATE, 32)), before)
        end(m)
        m.call(0x899d8, AUDIO)
        self.assertEqual(m.events, ['trim', 'drain', 'stop', 'sleep'])

    def test_retired_request_cannot_advance_before_the_protected_one(self):
        m = player(self.image)
        retired = REQUEST + 0x400
        m.write(AUDIO + 0xc, retired)
        m.write(retired, REQUEST)
        m.write(retired + 0x14, 0x74706c79)
        m.cpu.mem_write(retired + 0x23e, b'\1')
        self.arm(m)
        m.call(0x899d8, AUDIO)
        self.assertEqual(m.events, [])
        end(m)
        m.call(0x899d8, AUDIO)
        self.assertEqual(m.events, ['trim', 'drain', 'stop', 'sleep'])

    def test_album_rechecks_changed_order_and_replaced_neighbor(self):
        for row in (1, 2):
            m = player(self.image, row)
            self.arm(m, 2)
            m.write(QUEUE + 0xe4, 3)
            m.call(0x899d8, AUDIO)
            self.assertEqual(m.read(STATE), 0)
            self.assertEqual(m.events, ['advance'])
        m = player(self.image)
        self.arm(m, 2)
        # Move the first song of the next album immediately after the
        # selected song. Count and current entry remain unchanged.
        if self.move:
            token = m.call(self.token, UI, 3, 3, 0)
            self.assertEqual(m.call(self.move, UI, 3, 3, 3, token, 0), 1)
        else:
            order = [m.items[i] for i in (0, 1, 3, 2, 4)]
            for i, item in enumerate(order):
                m.write(item + 8, order[i + 1] if i + 1 < len(order) else 0)
            m.write(m.read(QUEUE + 0x268) + 0x10, *order)
            m.write(QUEUE + 0xe0, m.read(QUEUE + 0xe0) + 1)
        m.call(0x899d8, AUDIO)
        self.assertEqual(m.events, [])
        end(m)
        m.call(0x899d8, AUDIO)
        self.assertEqual(m.events, ['trim', 'drain', 'stop', 'sleep'])

    def test_full_ring_drains_before_completion_is_visible(self):
        # The legacy track_end helper gets its module directory from argv[1].
        gapless = REPO / 'gapless'
        with patch.object(sys, 'argv', [__file__, str(gapless)]), \
                patch.object(sys, 'path', [str(gapless / 'tests'), *sys.path]):
            import track_end
            from verify_mixed_album import File
        stock = load_image(REPO / 'iPod_4.3.1.1.ipsw')
        pcm = struct.pack('<26624I', *range(1, 26625))
        data = [pcm[i:i + 4096] for i in range(0, len(pcm), 4096)]
        track = File(10, 2112, 25000, 536, data)
        for frontend in (0x21eb4, 0x21f3c):
            with self.subTest(frontend=hex(frontend)):
                ui = player(self.image)
                select(ui, 1, 7)
                self.arm(ui)
                machines = []

                class ArmedDrain(track_end.DrainMachine):
                    def __init__(self, *args):
                        super().__init__(*args)
                        self.cpu.mem_write(STATE, bytes(ui.cpu.mem_read(STATE, 32)))
                        machines.append(self)

                    def retire_one(self):
                        assert not self.read(STATE + 4), 'published before final IRQ'
                        super().retire_one()

                with patch.object(track_end, 'DrainMachine', ArmedDrain):
                    blocked = track_end.end_track(stock, self.image, self.elf, track,
                                                  frontend, delayed=True)
                self.assertGreater(blocked, 0)
                marker = machines[0].read(STATE + 4)
                self.assertEqual(marker, 7)
                ui.write(STATE + 4, marker)
                ui.write(STATUS, 2)
                ui.call(0x899d8, AUDIO)
                self.assertEqual(ui.events, ['stop', 'sleep'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    SleepTimer.image = load_image(args.candidate)
    artifacts = args.candidate.with_suffix('.artifacts')
    symbols = artifacts / 'r52-sleep-symbols.json'
    SleepTimer.elf = artifacts / 'playback.elf'
    entrypoints = json.loads(symbols.read_bytes())
    SleepTimer.endings = 'sleep_cancel' in entrypoints
    SleepTimer.disc = SleepTimer.image[0x766b8:0x766bc] in (b'r64\0', b'r65\0', b'r66\0', b'r67\0', b'r68\0')
    SleepTimer.entry = entrypoints['sleep_arm']
    SleepTimer.available = entrypoints['sleep_available']
    queue = artifacts / 'r52-queue-symbols.json'
    symbols = json.loads(queue.read_bytes()) if queue.exists() else {}
    SleepTimer.move = symbols.get('queue_command')
    SleepTimer.token = symbols.get('queue_token')
    unittest.main(argv=[sys.argv[0]], verbosity=2)
