"""Compile and install the monochrome 4G queue extension."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import struct
import subprocess

from elftools.elf.elffile import ELFFile

START, END = 0x363e00, 0x366e00
REGION_SHA = 'e8cd22454bd861671c1139dd9badb304992f2bb2de437a48473ca2911b86005f'
SOURCE = Path(__file__).resolve().parent


def compile_queue(directory, revised=False, speaker=False, plain=False, resume=False, keyed=False):
    zig = Path(next(iter(importlib.util.find_spec('ziglang').submodule_search_locations))) / 'zig'
    script = directory / 'r52-queue.ld'
    bss = '0x14534768' if revised else ''
    script.write_text(f'SECTIONS {{ .text {START} : {{ *(.text*) *(.rodata*) . = ALIGN(4); }} '
                      f'.bss {bss} (NOLOAD) : {{ *(.bss*) *(COMMON) }} .data : {{ *(.data*) }} '
                      '/DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) } }\n'
                      'ASSERT(SIZEOF(.data) == 0 && SIZEOF(.bss) <= 152, "unexpected queue state")\n')
    objects = []
    sources = ('r52_queue.c', 'r52_queue_hooks.S')
    if resume:
        sources += ('usb_resume.c', 'queue_notify.c', 'queue_order.S')
    for name in sources:
        obj = directory / Path(name).with_suffix('.o')
        objects.append(str(obj))
        subprocess.run(['clang', '--target=armv4t-none-eabi', '-mcpu=arm7tdmi', '-marm',
                        '-Os', '-ffreestanding', '-fno-builtin', '-fno-unwind-tables',
                        *(['-DR54'] if revised else []),
                        *(['-DR59'] if speaker else []),
                        *(['-DR60'] if plain else []),
                        *(['-DR65'] if resume else []),
                        *(['-DR68'] if keyed else []),
                        '-fno-asynchronous-unwind-tables', '-Wall', '-Wextra', '-Werror',
                        '-c', str(SOURCE / name), '-o', str(obj)], check=True)
    output = directory / 'r52-queue.elf'
    subprocess.run([str(zig), 'ld.lld', '-m', 'armelf', '-T', str(script),
                    '-e', 'queue_copy_hook', '-o', str(output), *objects], check=True)
    raw = output.read_bytes()
    elf = ELFFile(io.BytesIO(raw))
    section = elf.get_section_by_name('.text')
    if section['sh_addr'] != START or not 0 < section['sh_size'] <= END - START:
        raise ValueError('4G queue extension outside its reserved range')
    expected = {'.text', '.bss'} if resume or (revised and not plain) else {'.text'}
    if {s.name for s in elf.iter_sections() if s['sh_flags'] & 2 and s['sh_size']} != expected:
        raise ValueError('unexpected allocated queue sections')
    if any(s['sh_size'] for s in elf.iter_sections() if s['sh_type'] in ('SHT_REL', 'SHT_RELA')):
        raise ValueError('unresolved queue relocation')
    symbols = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()
               if s['st_info']['type'] == 'STT_FUNC' and s['st_shndx'] != 'SHN_UNDEF'}
    return raw, section.data(), symbols


def install(image, directory, *, revised=False, speaker=False, plain=False, resume=False, keyed=False):
    if hashlib.sha256(image[START:END]).hexdigest() != REGION_SHA:
        raise ValueError('changed 4G queue scratch range')
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError('queue compilation needs a fresh directory')
    raw, code, symbols = compile_queue(directory, revised, speaker, plain, resume, keyed)
    edits = {}

    def patch(address, before, after):
        if struct.unpack_from('<I', image, address)[0] != before:
            raise ValueError(f'unexpected queue hook at {address:#x}')
        edits[address] = after

    def hook(address, before, name):
        delta = symbols[name] - address - 8
        if delta % 4 or not -(1 << 25) <= delta < (1 << 25):
            raise ValueError('invalid queue branch')
        patch(address, before, (before & 0xff000000) | ((delta >> 2) & 0xffffff))

    patch(0xa71a0, 0xebfeb179, 0xe1a00000)  # postpone playback queue deletion
    hook(0xa71ac, 0xebffd9de, 'queue_create')
    hook(0xa71dc, 0xebfe85a5, 'queue_copy_hook')
    hook(0xa72d4, 0xebff1c49, 'queue_initial')
    hook(0xa841c, 0xeb00098b, 'queue_eligible')  # next
    hook(0xa860c, 0xeb00090f, 'queue_eligible')  # previous
    if resume:
        hook(0x7cbec, 0xeb015ad0, 'usb_capture')
        hook(0xd3dc4, 0x1bffff9a, 'usb_disk')  # BLNE for a live query
        hook(0xd3310, 0xebfe9f55, 'usb_loaded')
        hook(0xd34ec, 0xebfddd69, 'usb_return')
        hook(0xd1f44, 0xebff8042, 'queue_order')
        hook(0x9bd9c, 0xeb00ae8c, 'queue_track_notify')
        hook(0x48090, 0xeb01fdcf, 'queue_append_notify')
    for at, after in edits.items():
        struct.pack_into('<I', image, at, after)
    image[START:START + len(code)] = code
    return {'r52-queue.elf': raw,
            'r52-queue-symbols.json': (json.dumps(symbols, indent=2) + '\n').encode(),
            'r52-queue-edits.json': (json.dumps(list(edits)) + '\n').encode()}
