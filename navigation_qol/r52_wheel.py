"""Apply guarded 4G r52 contact, Songs reversal and selected-row timing edits."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import struct
import subprocess

from elftools.elf.elffile import ELFFile

# Part of the unreferenced script copy identified by disc_build.py.
BASE, SIZE = 0x362e00, 0x1000
REGION_SHA = 'c20989504c041b51aed015f625f5136e3df27fabf2d148f32ba11fe79676000a'
BSS, STATE_BYTES = 0x1453465c, 8
HOOKS = (
    (0x14967c, 0x05832024, 0x0a, 'wheel_lift_irq'),
    (0x862e8, 0xe8940012, 0xea, 'wheel_produce'),
    (0x866d4, 0xebffff2e, 0xeb, 'wheel_accelerate'),
    (0x38ff20, 0xebfffc9e, 0xeb, 'wheel_dispatch'),
    (0x35c0b8, 0xe586705c, 0xea, 'wheel_disarm'),
    (0x35bb6c, 0xe585002c, 0xea, 'wheel_destroy'),
)
# r51 scan compares the previous row (already decremented in r2) with
# the current initial. Cross a boundary only on the first comparison.
# A same-letter predecessor means we want the start of this run. The
# original cache loads, host-hint mask, '#' fallback and forward path stay.
REVERSE = (
    (0x38fe20, 0xe3a01001, 0xe2421001),  # sub r1,r2,#1  (first predecessor)
    (0x38fe54, 0xe3110001, 0xe1520001),  # cmp r2,r1
    (0x38fe58, 0xe3a01000, 0xe3e01000),  # mvn r1,#0     (outside valid rows)
    (0x38fe5c, 0x1afffff0, 0x0afffff0),  # beq 38fe24    (use predecessor's initial)
)
# View record offset and string property for each highlighted music row,
# including Apple's three original selected templates. No Now Playing rows.
LABELS = (
    (0x35a084, 0x3367), (0x35a194, 0x336a), (0x35a2f0, 0x336b),
    (0x35a44c, 0x336c), (0x35a5a8, 0x336d), (0x1d0a58, 0x336e),
    (0x35a750, 0x336f), (0x1d0270, 0x3370), (0x1d00f0, 0x3371),
    (0x35a8f8, 0x3374),
)


def compile_code(directory):
    zig = Path(next(iter(importlib.util.find_spec('ziglang').submodule_search_locations))) / 'zig'
    obj, script, output = (directory / name for name in ('wheel.o', 'wheel.ld', 'r52_wheel.elf'))
    subprocess.run(['clang', '--target=armv4t-none-eabi', '-mcpu=arm7tdmi', '-marm',
                    '-c', str(Path(__file__).with_suffix('.S')), '-o', str(obj)], check=True)
    script.write_text(f"""
        decode_continue = 0x149680;
        motion_continue = 0x862ec;
        motion_finish = 0x86384;
        wheel_notify = 0xc88f8;
        accelerate = 0x86394;
        fast_wheel = 0x38f1a0;
        close_letters = 0x35c084;
        close_continue = 0x35c0bc;
        destroy_continue = 0x35bb70;
        SECTIONS {{
            .text {BASE} : {{ *(.text*) *(.rodata*) . = ALIGN(4); }}
            .bss {BSS} (NOLOAD) : {{ *(.bss*) *(COMMON) }}
            .data : {{ *(.data*) }}
            /DISCARD/ : {{ *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) }}
        }}
        ASSERT(SIZEOF(.bss) == {STATE_BYTES} && SIZEOF(.data) == 0, "wheel state layout")
    """)
    subprocess.run([str(zig), 'ld.lld', '-m', 'armelf', '-T', str(script),
                    '-e', 'wheel_lift_irq', '-o', str(output), str(obj)], check=True)
    raw = output.read_bytes()
    elf = ELFFile(io.BytesIO(raw))
    code = elf.get_section_by_name('.text')
    if code['sh_addr'] != BASE or not 0 < code['sh_size'] <= SIZE:
        raise ValueError('unexpected r52 wheel overlay layout')
    symbols = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()
               if s['st_info']['type'] in ('STT_FUNC', 'STT_OBJECT') and s['st_shndx'] != 'SHN_UNDEF'}
    return code.data(), raw, symbols


def install(image, directory):
    """Patch the parent's mutable r51 OSOS. The parent owns the BSS endpoint."""
    if hashlib.sha256(image[BASE:BASE + SIZE]).hexdigest() != REGION_SHA:
        raise ValueError('unexpected r51 wheel overlay region')
    for at, label in LABELS:
        if (struct.unpack_from('<4I', image, at) != (0x64, 0x3180, 0x53747220, label)
                or struct.unpack_from('<4I', image, at + 0x58) != (140, 1250, 8, 25)):
            raise ValueError(f'unexpected r51 marquee at {at:#x}')
    edits = list(REVERSE) + [(at + 0x60, 8, 4) for at, _ in LABELS]
    for at, expected, *_ in (*HOOKS, *edits):
        if struct.unpack_from('<I', image, at)[0] != expected:
            raise ValueError(f'unexpected r51 wheel word at {at:#x}')
    code, raw, symbols = compile_code(directory)
    for at, expected, opcode, name in HOOKS:
        displacement = symbols[name] - at - 8
        if displacement % 4 or not -(1 << 25) <= displacement < 1 << 25:
            raise ValueError(f'invalid wheel branch at {at:#x}')
        edits.append((at, expected, opcode << 24 | (displacement >> 2 & 0xffffff)))
    image[BASE:BASE + len(code)] = code
    for at, _, value in edits:
        struct.pack_into('<I', image, at, value)
    return {
        'r52_wheel.elf': raw,
        'r52-wheel-symbols.json': (json.dumps(symbols, indent=2) + '\n').encode(),
        'r52-wheel-edits.json': (json.dumps([at for at, _, _ in edits]) + '\n').encode(),
    }
