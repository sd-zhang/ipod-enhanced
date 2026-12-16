"""Check selected timing and both retained MP3 orders through native EOF.

The generated MP3s go through the Apple decoder in a separate context. File
I/O, task scheduling, decoded-block delivery and hardware IRQ timing are
supplied. Numbered AAC blocks exercise the native packet-counter contract.
"""
import argparse
import math
import struct
import subprocess
import tempfile
import unittest
import wave
from dataclasses import replace
from pathlib import Path

from elftools.elf.elffile import ELFFile

from alac_output import OutputMachine, REPO, image
from track_end import EndAlbum
from verify_cold_output import SAMPLE_CLOCK
from verify_mixed_album import File, MixedAlbum, RETAIL_ARENA_BYTES
from verify_mp3 import Decoder
from verify_track_metadata import METADATA, TRACK, imported
from verify_transition import DECODER, ENGINE
from verify_tx import BUFFER, DESCRIPTORS, QUEUE, RING, STACK, TX, Machine
from verify_tx import ENGINE as FIXTURE_ENGINE


class RetainedAlbum(EndAlbum):
    """Use real requests and selection, retaining one live TX across the join."""

    start = MixedAlbum.start

    def select_file(self):
        # The UI selects the next file on the CPU, then resumes the COP.
        self.m.cpu.mem_write(0x60000000, b'\x55')
        try:
            return super().select_file()
        finally:
            self.m.cpu.mem_write(0x60000000, b'\xaa')

    def song(self, frames, *, remaining=0):
        if self.incoming.kind == 10:
            return super().song(frames)
        self.frames = list(frames)
        self.m.prepare(ENGINE, DECODER)
        self.m.run(0x1164a0, 0x1164a4)
        assert not self.frames


def mp3(stock, elf, count, info=True):
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / 'input.wav'
        out = wav.with_suffix('.mp3')
        with wave.open(str(wav), 'wb') as audio:
            audio.setparams((2, 2, 44100, count, 'NONE', ''))
            audio.writeframes(b''.join(
                struct.pack('<hh', int(15000 * math.cos(i * .1)), int(13000 * math.sin(i * .17)))
                for i in range(count)))
        subprocess.run(['lame', '--silent', *([] if info else ['-t']), '-b', '320',
                        str(wav), str(out)], check=True)
        data = out.read_bytes()
    with elf.open('rb') as binary:
        blocks = Decoder(stock, ELFFile(binary)).decode(data)
    extra = 1152 if info else 0
    start = extra + 576 + 529
    padding = len(blocks) * 1152 - start - count + 529
    pcm = b''.join(blocks)[4 * start:4 * (start + count)]
    assert len(pcm) == 4 * count and any(pcm)
    return File(0, 576, count, padding, blocks, mp3_header=data[:2048],
                extra_frames=extra, reference_pcm=pcm)


def numbered(codec, delay, count, blocks, padding=0):
    size = 1024 if codec == 10 else 1152
    pcm = [struct.pack(f'<{size}I', *range(i, i + size))
           for i in range(1, blocks * size, size)]
    front = delay - 1024 if codec == 10 else delay + 529
    return File(codec, delay, count, padding, pcm,
                mp3_header=b'' if codec == 10 else b'\xff\xfb\xe0\x00' + bytes(1020),
                reference_pcm=b''.join(pcm)[front * 4:])


class Playback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tagged = mp3(cls.stock, cls.elf, 44100)
        cls.a = mp3(cls.stock, cls.elf, 10231, info=False)
        cls.b = mp3(cls.stock, cls.elf, 10123)
        cls.untimed = replace(cls.a, delay=0, count=0, padding=0, reference_pcm=b''.join(cls.a.blocks))

    def check_stream(self, *tracks):
        for frontend in (0x21eb4, 0x21f3c):
            with self.subTest(frontend=hex(frontend)):
                with self.elf.open('rb') as binary:
                    m = OutputMachine(self.stock, binary, frontend)
                fixture = EndAlbum if tracks[0].kind == 10 else RetainedAlbum
                album = fixture(m, self.installed, arena_bytes=RETAIL_ARENA_BYTES)
                m.cpu.mem_map(0x14466000, 0x1000)
                album.initialize_worker()
                album.note(0x116eb4, m.wait_poll)
                m.hold_irqs = len(tracks) > 1
                m.retention_limit = 2
                album.start(tracks[0])
                for track in tracks[1:]:
                    self.assertNotEqual(m.read(TX + 0x18), m.read(TX + 0x14))
                    album.advance(track)
                    album.song(track.blocks)
                m.hold_irqs = False
                clock = m.read(SAMPLE_CLOCK)
                album.registers()
                m.write(STACK + 0x68, 0)
                m.run(0x116554, 0x1165c0)
                self.assertEqual(m.read(SAMPLE_CLOCK), clock, 'drain advanced source clock')
                self.assertEqual(m.read(TX + 0x18), m.read(TX + 0x14), 'unretired hardware PCM')
                self.assertEqual(m.read(m.symbols['fifo_len']), 0, 'unflushed PCM after EOF')
                self.assertEqual(m.read(m.symbols['empty_mask']), 0)
                for i in range(m.read(RING + 0x1c)):
                    slot = DESCRIPTORS + 16 * i
                    if m.read(slot + 8) == 7:  # Native untrimmed producer reserves the next slot.
                        self.assertEqual(m.read(slot), m.read(ENGINE + 0x1948))
                    else:
                        self.assertEqual(m.read(slot + 8), 3)
                got = b''.join(m.output)
                want = b''.join(track.expected for track in tracks)
                lead = got.find(want)
                self.assertGreaterEqual(lead, 0,
                    f'expected {len(want) // 4} contiguous frames, got {len(got) // 4} including fill')
                self.assertEqual(lead % (4 * tracks[0].block_size), 0)
                self.assertFalse(any(got[:lead]) or any(got[lead + len(want):]))
                if tracks[0] is self.untimed:
                    self.assertEqual(lead, 0)

    def test_tagged_mp3_import(self):
        track = self.tagged
        for order in ('<', '>'):
            for delay, count, padding, length in (
                (576, 44100, track.padding, 0xf4), (0, 0, 0, 0xf4),
                (576, 11025, track.padding, 0xcb), (576, 11025, track.padding, 0xf4),
                (2048, 11025, 0, 0x184), (576, 45252, track.padding, 0xf4),
                (1728, 44100, track.padding, 0xf4),
            ):
                with self.subTest(order=order, delay=delay, count=count, length=length):
                    timing = (delay, count, 0, padding)
                    library = imported(self.installed, order, length, fields=timing)
                    fields = METADATA.unpack(library.mem_read(TRACK + 0xec, 16))
                    self.assertEqual(fields, timing if length >= 0xcc else (0,) * 4)
                    self.check_stream(replace(track, delay=fields[0], count=fields[1], padding=fields[3]))

    def test_bad_crc_cannot_supply_timing(self):
        header = bytearray(self.b.mp3_header)
        header[header.index(b'LAME') + 35] ^= 1
        self.check_stream(replace(self.b, delay=0, count=0, padding=0, mp3_header=bytes(header),
                                  reference_pcm=b''.join(self.b.blocks)))

    def test_aac_packet_count_contradicts_short_end(self):
        self.check_stream(numbered(10, 2112, 11025, 48))

    def test_mp3_decoder_continues_beyond_untagged_count(self):
        # Even a plausible, block-aligned delay + count + padding tuple can
        # belong to another file. Preserve every frame after the front cut.
        self.check_stream(numbered(0, 576, 11025, 48, 1071))
        self.check_stream(numbered(0, 2048, 11025, 48))

    def test_short_and_timed_controls(self):
        self.check_stream(self.a, self.b)
        self.check_stream(self.b, self.a)
        self.check_stream(mp3(self.stock, self.elf, 24, info=False))
        bounded = numbered(0, 576, 1032, 4, 3000)
        self.check_stream(replace(bounded, reference_pcm=bounded.expected[:1032 * 4]))
        self.check_stream(numbered(0, 576, 1031, 4, 3001))

    def test_untimed_to_timed(self):
        self.check_stream(self.untimed, self.b)

    def test_timed_to_untimed(self):
        self.check_stream(self.b, self.untimed)

    def test_reset_and_incompatible_route_do_not_inherit_drain(self):
        with self.elf.open('rb') as binary:
            m = Machine(self.stock, binary, 0x21eb4)
        m.cpu.mem_write(0, self.installed)
        m.reset(9216, wire_bytes=4608)
        m.write(FIXTURE_ENGINE + 0x2e80, QUEUE)
        m.write(QUEUE + 0xdc, BUFFER)
        m.write(m.symbols['output_started'], 1)
        m.write(m.symbols['fifo_len'], 11)
        m.cpu.mem_write(m.symbols['notes'], struct.pack('<7I', BUFFER, 3, 0, 0, 0, 0, 0))
        self.assertEqual(m.call('gapless_trim_output', 0, QUEUE), 0)
        self.assertEqual(m.read(m.symbols['output_started']), 0)
        self.assertEqual(m.read(m.symbols['fifo_len']), 0)
        for running, channels in ((0, 2), (1, 1)):
            with self.subTest(running=running, channels=channels):
                m.write(m.symbols['producer.1'], 1)
                m.write(FIXTURE_ENGINE + 0x1940, running)
                m.cpu.mem_write(QUEUE + 0x94, bytes([channels]))
                m.call('gapless_trim_start', FIXTURE_ENGINE, DECODER)
                self.assertEqual(m.read(m.symbols['producer.1']), 0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    Playback.stock = image(REPO / 'iPod_4.3.1.1.ipsw')
    Playback.installed = image(args.candidate)
    Playback.elf = args.candidate.with_suffix('.artifacts') / 'playback.elf'
    unittest.main(argv=[__file__], verbosity=2)
