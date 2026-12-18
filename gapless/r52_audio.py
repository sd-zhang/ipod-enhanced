"""Install the 4G timing and retained-output fixes over pinned r51 playback."""
import hashlib
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from alac_build import branch, compile_overlay

BASE, CAPACITY = 0x360e00, 8192
# Guard the complete r51 playback and ALAC layers, including their entry
# trampolines and ABI bindings, plus the unused part of the old TCmd copy.
REGIONS = (
    (0x356f10, 0x3124, 'a47f9e992b96ebbd66c334d1b7c4dff410b3105f0c91994434f7d978df12f194'),
    (0x38c80c, 0x1290, 'c166ce81904e64d6d6ee994a98c0bd963843563e17370cea4bbc8167ccdff17a'),
    (BASE, CAPACITY, 'bd846ab5c6b6d87f57eb954d6a250f8f0ba5bfa66093fed2493236722db45e1b'),
)
ENTRIES = {
    'gapless_lame_timing': 0x3571bc,
    'gapless_trim_eof': 0x358ed0,
    'gapless_trim_start': 0x38c9ac,
    'gapless_trim_publish': 0x38d068,
    'gapless_trim_output': 0x38d574,
}


def install(image: bytearray, directory: Path) -> dict[str, bytes]:
    if any(directory.iterdir()):
        raise ValueError('audio compilation requires a fresh working directory')
    for at, size, expected in REGIONS:
        if hashlib.sha256(image[at:at + size]).hexdigest() != expected:
            raise ValueError(f'unexpected r51 audio source at {at:#x}')
    code, raw, symbols = compile_overlay(
        directory, BASE, sources=('trim.c', 'lame_timing.c'), entries=ENTRIES,
        entrypoint='gapless_trim_start', defines=('-DGAPLESS_R52_AUDIO',))
    if not 0 < len(code) <= CAPACITY or len(code) % 4:
        raise ValueError('unexpected audio code size')
    for name in ENTRIES:
        if not BASE <= symbols[name] < BASE + len(code):
            raise ValueError(f'playback function outside overlay: {name}')
    image[BASE:BASE + len(code)] = code
    for name, at in ENTRIES.items():
        struct.pack_into('<I', image, at, branch(at, symbols[name]))
    return {
        'r52_audio.elf': raw,
        'r52_audio-symbols.json': (json.dumps(symbols, indent=2) + '\n').encode(),
        'r52_audio-edits.json': (json.dumps(list(ENTRIES.values())) + '\n').encode(),
    }
