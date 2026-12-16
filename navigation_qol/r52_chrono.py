"""Build 4G album order and scan helpers against the pinned r51 instructions."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import struct
import subprocess

from elftools.elf.elffile import ELFFile

SOURCE = Path(__file__).resolve().parent
START, END, MODE = 0x1b58c0, 0x1b7700, 0x14534764
REGION_SHA = 'd0510778737a8818a3dec3a0a68deb0dcec655bc6e3137468cf12522710eca2f'
HOOKS = (
    (0x4a498, 0x05a57a9c, 'chrono_albums_hook', 0x0a000000),
    (0x4bd28, 0xea0d105d, 'chrono_songs_hook', 0xea000000),
)
SCAN_HOOKS = (
    (0x4a390, 0xebffdc0e, 'index_equal_name', 0xeb000000),
    (0x4bcd4, 0xe3a05000, 'album_scan_start', 0xea000000),
    (0x4bd20, 0xe5940a70, 'album_scan_finish', 0xea000000),
    (0x4e18c, 0xebffcc8f, 'album_filter_compare', 0xeb000000),
)


def install(image: bytearray, directory: Path, *, revised=False, recent=False, scan=False) -> dict[str, bytes]:
    if hashlib.sha256(image[START:END]).hexdigest() != REGION_SHA:
        raise ValueError('unexpected 4G artist-order code region')
    hooks = HOOKS + (SCAN_HOOKS if scan else ())
    for at, old, _, _ in hooks:
        if struct.unpack_from('<I', image, at)[0] != old:
            raise ValueError(f'changed artist-order hook at {at:#x}')
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError('artist-order compilation needs a fresh directory')
    zig = Path(next(iter(importlib.util.find_spec('ziglang').submodule_search_locations))) / 'zig'
    script = directory / 'r52-chrono.ld'
    script.write_text('chrono_free = 0x9b6fc;\n'
                      f'SECTIONS {{ .text {START} : {{ *(.first) *(.text*) *(.rodata*) . = ALIGN(4); }} '
                      f'.bss {MODE} (NOLOAD) : {{ *(.bss*) *(COMMON) }} .data : {{ *(.data*) }} '
                      '/DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) } }\n'
                      'ASSERT(SIZEOF(.data)==0 && SIZEOF(.bss)==4, "unexpected chronological state")\n')
    objects = []
    for name in ('r52_chrono.c', 'r52_chrono_hooks.S'):
        obj = directory / Path(name).with_suffix('.o')
        objects.append(str(obj))
        subprocess.run(['clang', '--target=armv4t-none-eabi', '-mcpu=arm7tdmi', '-marm',
                        '-Os', '-ffreestanding', '-fno-builtin', '-fno-unwind-tables',
                        *(['-DR54'] if revised else []),
                        *(['-DR62'] if recent else []),
                        *(['-DR64'] if scan else []),
                        '-fno-asynchronous-unwind-tables', '-Wall', '-Wextra', '-Werror',
                        '-c', str(SOURCE / name), '-o', str(obj)], check=True)
    output = directory / 'r52-chrono.elf'
    subprocess.run([str(zig), 'ld.lld', '-m', 'armelf', '-T', str(script),
                    '-e', 'chrono_ensure_songs', '-o', str(output), *objects], check=True)
    raw = output.read_bytes()
    elf = ELFFile(io.BytesIO(raw))
    text, bss = (elf.get_section_by_name(name) for name in ('.text', '.bss'))
    symbols = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()
               if s['st_info']['type'] in ('STT_FUNC', 'STT_OBJECT') and s['st_shndx'] != 'SHN_UNDEF'}
    if (text['sh_addr'] != START or not 0 < text['sh_size'] <= END - START or
            symbols['chrono_ensure_songs'] != START or symbols['chrono_mode'] != MODE or
            bss['sh_type'] != 'SHT_NOBITS' or bss['sh_addr'] != MODE or bss['sh_size'] != 4):
        raise ValueError('unexpected artist-order section or ABI')
    for at, _, name, opcode in hooks:
        delta = symbols[name] - at - 8
        if delta % 4 or not -(1 << 25) <= delta < (1 << 25):
            raise ValueError('invalid artist-order branch')
        struct.pack_into('<I', image, at, opcode | ((delta >> 2) & 0xffffff))
    image[START:START + text['sh_size']] = text.data()
    return {
        'r52-chrono.elf': raw,
        'r52-chrono-symbols.json': (json.dumps(symbols, indent=2) + '\n').encode(),
        'r52-chrono-edits.json': (json.dumps([h[0] for h in hooks]) + '\n').encode(),
    }
