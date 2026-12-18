"""Install the playback-bound Sleep Timer on monochrome 4G 4.3.1.1."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import struct
import subprocess

from elftools.elf.elffile import ELFFile

BASE, SIZE = 0x1b7800, 0x1800
REGION_SHA = '60be8cb5ee5fc622f7d4d9205e1670fabd016d91309f936075fd0f5b4e1ed5d0'
BSS, STATE_BYTES = 0x14534664, 0x100
HOOKS = (
    (0x89d80, 0xeb0b38a4, 0xeb, 'sleep_watch'),
    (0x89eec, 0xeb007815, 0xeb, 'sleep_estimate'),
    (0x89f2c, 0xeb007805, 0xeb, 'sleep_terminal'),
    (0x89c60, 0xe5c509b1, 0xea, 'sleep_unlock'),
    (0x1165bc, 0xeb0904b5, 0xeb, 'sleep_drain'),
    (0xca398, 0xea005a36, 0xea, 'sleep_choice'),
    (0xa9e40, 0xeb00000b, 0xeb, 'sleep_stop'),
)


def compile_code(directory, endings=False, disc=False):
    zig = Path(next(iter(importlib.util.find_spec('ziglang').submodule_search_locations))) / 'zig'
    script, output = directory / 'sleep.ld', directory / 'r52_sleep.elf'
    objects = []
    for ext in ('.c', '.S'):
        obj = directory / ('sleep' + ext + '.o')
        subprocess.run(['clang', '--target=armv4t-none-eabi', '-mcpu=arm7tdmi', '-marm', '-Oz',
                        '-Wall', '-Wextra', '-Werror', '-ffreestanding', '-fno-builtin',
                        *(['-DR61'] if endings else []),
                        *(['-DR64'] if disc else []),
                        '-c', str(Path(__file__).with_suffix(ext)), '-o', str(obj)], check=True)
        objects.append(str(obj))
    script.write_text(f"""
        gapless_monitor = 0x358018;
        gapless_drain = 0x357898;
        auto_advance = 0xa7f48;
        iterator_exit = 0x89c64;
        set_timer = 0xe0c78;
        normal_stop = 0xa9e74;
        SECTIONS {{
            .text {BASE} : {{ *(.text.arm_timer) *(.text*) *(.rodata*) . = ALIGN(4); }}
            .bss {BSS} (NOLOAD) : {{ *(.bss*) *(COMMON) }}
            .data : {{ *(.data*) }}
            /DISCARD/ : {{ *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) }}
        }}
        ASSERT(sleep_arm == {BASE} && sleep_state == {BSS}, "sleep entry and mode")
        ASSERT(SIZEOF(.bss) <= {STATE_BYTES} && SIZEOF(.data) == 0, "sleep state layout")
    """)
    subprocess.run([str(zig), 'ld.lld', '-m', 'armelf', '-T', str(script),
                    '-e', 'sleep_arm', '-o', str(output), *objects], check=True)
    raw = output.read_bytes()
    elf = ELFFile(io.BytesIO(raw))
    code = elf.get_section_by_name('.text')
    if code['sh_addr'] != BASE or not 0 < code['sh_size'] <= SIZE:
        raise ValueError('unexpected r52 sleep overlay layout')
    symbols = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()
               if s['st_info']['type'] in ('STT_FUNC', 'STT_OBJECT') and s['st_shndx'] != 'SHN_UNDEF'}
    return code.data(), raw, symbols


def install(image, directory, *, endings=False, disc=False):
    """Patch the parent's mutable r51 OSOS. The parent owns the BSS endpoint."""
    if hashlib.sha256(image[BASE:BASE + SIZE]).hexdigest() != REGION_SHA:
        raise ValueError('unexpected r51 sleep overlay region')
    for at, expected, *_ in HOOKS:
        if struct.unpack_from('<I', image, at)[0] != expected:
            raise ValueError(f'unexpected r51 sleep word at {at:#x}')
    code, raw, symbols = compile_code(directory, endings, disc)
    edits = {}
    for at, _, opcode, name in HOOKS:
        displacement = symbols[name] - at - 8
        if displacement % 4 or not -(1 << 25) <= displacement < 1 << 25:
            raise ValueError(f'invalid sleep branch at {at:#x}')
        edits[at] = opcode << 24 | (displacement >> 2 & 0xffffff)
    image[BASE:BASE + len(code)] = code
    for at, value in edits.items():
        struct.pack_into('<I', image, at, value)
    return {
        'r52_sleep.elf': raw,
        'r52-sleep-symbols.json': (json.dumps(symbols, indent=2) + '\n').encode(),
        'r52-sleep-edits.json': (json.dumps(list(edits)) + '\n').encode(),
    }
