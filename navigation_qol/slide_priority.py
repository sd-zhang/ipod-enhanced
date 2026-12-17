"""Run a moving 4G slide level with decoding while enough audio is ready."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import struct
import subprocess

from elftools.elf.elffile import ELFFile

# Tail of the dead script storage that r52_wheel.py checks against r51.
START, END = 0x363400, 0x363e00
REGION_SHA = '847c6caba63bef2d35011cfae0410df6eb2627537a66e7f2a525bfe8247af9d2'
STATE, STATE_BYTES = 0x145347a0, 20   # between the queue's and Search's state
HOOKS = (
    (0xe52b8, 0x1bffb666, 0x1b, 'slide_start_hook'),   # Preserve BLNE.
    (0xd3b2c, 0xe92d4070, 0xea, 'slide_stop_hook'),
    (0x7cdec, 0xe5954020, 0xea, 'slide_loop_hook'),
)
CONTRACTS = (
    # Interface task creation at level 0x10, then level to priority.
    (0xd290c, 0xd2954, 'ff6d48e51039a89c74102646e5b515ada9a5291ef2222b5642da6e7508b08547'),
    (0xb47ac, 0xb4818, '6fce1b894a8922f2ade0ce300c504db24a3225b8924ea34af69450f4baf8c94d'),
    # Ready list insertion, priority services and the task object.
    (0x13b5ec, 0x13ba00, '96648710cd2184bb4365da43aebaa64badf890124c5c6245e9c46ffed1a792da'),
    (0x963c8, 0x963f0, '84c734ed77fb0bf2efe519d28723e2246226ce7b5cc4bc070173d86e416d81f7'),
    (0x965e0, 0x9660c, '971f860615e4dad87e59fac3c15d3807a64be18a7db90a210eba90c3d73cfd16'),
    (0x9661c, 0x96630, '3fc5c9f609e5f247ccd96a80388e788c1a283c233031dda57c7680f4b2ed5b7a'),
    (0x14db40, 0x14db60, '647595db63ad73ddf965f7a4e5e8cc6efafa442bc138829aac86cf499a94886f'),
    (0x159d64, 0x159df8, '58abd60fb0c38b0bd4f08e986fb2a156176daec841f9c0bde7d0419730959301'),
    # Slide start, stop and first step.
    (0xe5258, 0xe52cc, 'eeaa0a9b36711d52470668590b83a49c191b061a24d7318e211ed83093d61145'),
    (0xd3b2c, 0xd3bac, 'bb0e17c5595046b682a70f4021964a0ac4d56d023679270a2bd2386f21ba31c1'),
    (0xd2c58, 0xd2c80, 'de66f47114993879f2b03ddb9ecb786e474a512af810c4152e571c75efc3f716'),
    # Task identity, message loop and Music interface pointer.
    (0x9f9bc, 0x9fa04, '816ba694c1e7d02fbbc47910cce0dc8a29d58d7049112f4d3a2323faecd25d91'),
    (0x7cdc4, 0x7ce98, 'ba0ee052b858dd4aa43ad7bb19699896fb082ba627421a53d4a77e7268b032ed'),
    (0x892c0, 0x892f0, '276ea5874f6764d2106a068321fdd3a16846d3ff54a669e991ca938788237a45'),
    (0x89364, 0x89370, 'c8027d81643dc4e16e22b024ceb55ea8ba53206243979ee09f82021f33c3f513'),
    # AAC, MP3 and PCM queue objects, then the ring and its slots.
    (0x1d85c, 0x1d934, '6e67f56ec573646daf521c1a31d687f4524bddfc7b359ca423e12a54b473b46f'),
    (0x1d934, 0x1da0c, '3936f518f82582ce9d0bdd6540637a5527e69e7c911e52c49cfd6442f3247f61'),
    (0xf95c0, 0xf97e0, '0d7be74242d1752de45ff0c3fb886e1613adcd5a0a9664a7d75aa44d7bd7219d'),
    (0x14dcd4, 0x14dd94, '4286d77e4dcc6603574a7a1040332a7b444a17c06e89d58206f4f4ec772bbe05'),
)


def compile_code(directory):
    zig = Path(next(iter(importlib.util.find_spec('ziglang').submodule_search_locations))) / 'zig'
    script, output, objects = directory / 'slide.ld', directory / 'slide-priority.elf', []
    for name in ('slide_priority.S', 'slide_priority.c'):
        objects.append(str(directory / (name + '.o')))
        subprocess.run(['clang', '--target=armv4t-none-eabi', '-mcpu=arm7tdmi', '-marm', '-Os',
                        '-ffreestanding', '-fno-builtin', '-fno-unwind-tables',
                        '-fno-asynchronous-unwind-tables', '-Wall', '-Wextra', '-Werror',
                        '-c', str(Path(__file__).with_name(name)), '-o', objects[-1]], check=True)
    script.write_text(f'SECTIONS {{ .text {START} : {{ *(.text*) *(.rodata*) . = ALIGN(4); }} '
                      f'.bss {STATE} (NOLOAD) : {{ *(.bss*) *(COMMON) }} .data : {{ *(.data*) }} '
                      '/DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) } }\n'
                      f'ASSERT(SIZEOF(.data) == 0 && SIZEOF(.bss) == {STATE_BYTES}, "slide state layout")\n')
    subprocess.run([str(zig), 'ld.lld', '-m', 'armelf', '-T', str(script),
                    '-e', 'slide_start_hook', '-o', str(output), *objects], check=True)
    raw = output.read_bytes()
    elf = ELFFile(io.BytesIO(raw))
    code = elf.get_section_by_name('.text')
    if code['sh_addr'] != START or not 0 < code['sh_size'] <= END - START:
        raise ValueError('slide priority code outside its range')
    symbols = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()
               if s['st_info']['type'] == 'STT_FUNC' and s['st_shndx'] != 'SHN_UNDEF'}
    return raw, code.data(), symbols


def install(image, directory):
    if hashlib.sha256(image[START:END]).hexdigest() != REGION_SHA:
        raise ValueError('changed 4G slide priority range')
    for start, end, digest in CONTRACTS:
        if hashlib.sha256(image[start:end]).hexdigest() != digest:
            raise ValueError(f'changed native slide or scheduling contract at {start:#x}')
    for at, expected, *_ in HOOKS:
        if struct.unpack_from('<I', image, at)[0] != expected:
            raise ValueError(f'unexpected slide hook at {at:#x}')
    raw, code, symbols = compile_code(directory)
    image[START:START + len(code)] = code
    for at, _, opcode, name in HOOKS:
        delta = symbols[name] - at - 8
        if delta % 4 or not -(1 << 25) <= delta < 1 << 25:
            raise ValueError('invalid slide branch')
        struct.pack_into('<I', image, at, opcode << 24 | (delta >> 2 & 0xffffff))
    return {
        'slide-priority.elf': raw,
        'slide-priority-symbols.json': (json.dumps(symbols, indent=2) + '\n').encode(),
        'slide-priority-edits.json': (json.dumps([at for at, *_ in HOOKS]) + '\n').encode(),
    }
