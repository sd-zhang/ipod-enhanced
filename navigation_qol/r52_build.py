"""Build monochrome r52 through r68 over the exact released r51 firmware."""
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from elftools.elf.elffile import ELFFile
from disc_build import ROOT, MEMBER, read_archive, repack, word
from r52_resources import install_resources
from verify_resources import directory

sys.path.insert(0, str(ROOT / 'gapless'))
BASE = ROOT / 'build/ipod4g-r51-attempt-05/iPod_4.3.1.1-gapless-navigation-complete-r51.ipsw'
BASE_SHA = '076d2dbddaaa930bc2c0b13f654a5322e251626efbb3710b3e6e9c1101a04d26'
IMAGE_SHA = 'd07829c545c7efb1b0d238aadb51d4a0f3b0f70727ae18e9f2b9c14e9d83ac6a'
CODE, CODE_END, RAM = 0x366e00, 0x36c3b0, 0x14534800
RAM_OLD = 0x1453465c
REVISIONS = tuple(range(52,69))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def report(data):
    return (json.dumps(data, indent=2) + '\n').encode()


def payload(member):
    start, size = 512 + word(member, 0x420c), word(member, 0x4210)
    return member[start:start + size]


def compile_ui(root, exports, revision):
    zig = Path(next(iter(importlib.util.find_spec('ziglang').submodule_search_locations))) / 'zig'
    objects = []
    for name in ('r52_ui.c', 'otg.c'):
        obj = root / (name + '.o')
        subprocess.run(['clang', '--target=armv4t-none-eabi', '-mcpu=arm7tdmi', '-marm',
                        '-Os', '-ffreestanding', '-fno-builtin', '-fno-unwind-tables',
                        '-fno-asynchronous-unwind-tables', '-DR52_SELECTION',
                        *(['-DSEARCH_PIN'] if revision >= 53 else []),
                        *(['-DR54'] if revision >= 54 else []),
                        *(['-DR55'] if revision >= 55 else []),
                        *(['-DR56'] if revision >= 56 else []),
                        *(['-DR57'] if revision >= 57 else []),
                        *(['-DR58'] if revision >= 58 else []),
                        *(['-DR59'] if revision >= 59 else []),
                        *(['-DR60'] if revision >= 60 else []),
                        *(['-DR61'] if revision >= 61 else []),
                        *(['-DR62'] if revision >= 62 else []),
                        *(['-DR63'] if revision >= 63 else []),
                        *(['-DR64'] if revision >= 64 else []),
                        '-Wall', '-Wextra', '-Werror', '-c', str(ROOT / 'navigation_qol' / name),
                        '-o', str(obj)], check=True)
        objects.append(str(obj))
    slide = ''
    if revision >= 67:
        obj = root / 'song_slide.o'
        subprocess.run(['clang', '--target=armv4t-none-eabi', '-mcpu=arm7tdmi', '-marm',
                        '-c', str(ROOT / 'navigation_qol/song_slide.S'), '-o', str(obj)], check=True)
        objects.append(str(obj))
        slide = ('slide_lookup = 0x63f30; slide_normal = 0xd0774; '
                 'slide_show = 0xd0788; slide_apply = 0xd07f4;\n')
    # Separate load segments avoid a 2.5 MiB hole in the host ELF.
    dispatch = '.song_dispatch 0xe0e84 : AT(0) { *(.song_dispatch) } ' if revision >= 67 else ''
    text_load = f'AT({CODE}) ' if revision >= 67 else ''
    script = root / 'ui.ld'
    required = ('queue_command', 'queue_token', 'queue_count', 'queue_title',
                'queue_current', 'chrono_set', 'sleep_arm', 'sleep_available')
    if revision < 60:
        required += ('queue_stats',)
        if revision >= 54:
            required += ('queue_forget',)
    if revision >= 54:
        required += ('chrono_get',)
    if revision >= 59:
        required += ('queue_speaker',)
    if revision >= 62:
        required += ('recent_build',)
    script.write_text('pomo_snapshot = 0x384104;\n' + slide +
                      ''.join(f'{name} = {exports[name]};\n' for name in required) +
                      f'SECTIONS {{ {dispatch}.text {CODE} : {text_load}{{ *(.text*) *(.rodata*) *(.song_slide) . = ALIGN(4); }} '
                      f'.bss {RAM} (NOLOAD) : {{ *(.bss*) *(COMMON) . = ALIGN(4); }} '
                      '.data : { *(.data*) } /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment*) } }\n'
                      'ASSERT(SIZEOF(.data) == 0, "unexpected UI initialized state")\n')
    output = root / 'r52-ui.elf'
    subprocess.run([str(zig), 'ld.lld', '-m', 'armelf', '-T', str(script), '-e', 'enhanced_album',
                    '-o', str(output), *objects], check=True)
    raw = output.read_bytes()
    elf = ELFFile(io.BytesIO(raw))
    code, state = elf.get_section_by_name('.text'), elf.get_section_by_name('.bss')
    if (code['sh_addr'] != CODE or CODE + code['sh_size'] > CODE_END or
            state['sh_addr'] != RAM or not 0 < state['sh_size'] <= 0x2000):
        raise ValueError('4G UI code or state exceeds reserved range')
    symbols = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()
               if s['st_info']['type'] in ('STT_FUNC', 'STT_OBJECT') and s['st_shndx'] != 'SHN_UNDEF'}
    return raw, code.data(), symbols, RAM + state['sh_size']


def install_ui(image, root, exports, revision):
    search_pin = revision >= 53
    raw, code, symbols, end = compile_ui(root, exports, revision)
    image[CODE:CODE + len(code)] = code
    edits = []

    def replace(at, old, new):
        if word(image, at) != old:
            raise ValueError(f'unexpected r51 instruction at {at:#x}')
        struct.pack_into('<I', image, at, new)
        edits.append(at)

    replace(0x1e0068, 0x381a98, symbols['enhanced_album'])
    replace(0x256c0, 0x384618 - 0x25670, symbols['enhanced_property'] - 0x25670)
    replace(0x262e4, 0x7492c - 0x26294, symbols['music_property'] - 0x26294)
    replace(0x23a98, 0x732d0 - 0x23a48, symbols['timer_property'] - 0x23a48)
    replace(0x23024, 0x38e698 - 0x22fd4, symbols['row_property'] - 0x22fd4)
    replace(0x4b0, RAM_OLD, end)
    replace(0x20428, 0xcd74c, 0xcd74c + end - RAM_OLD)
    replace(0x766b8, 0x00313572, int.from_bytes(f'r{revision}\0'.encode(), 'little'))
    if revision >= 66:
        # Opposite-direction reversal with a pending final timer event.
        # r7 = elapsed_ms - duration_ms. Backdate the new start only while
        # negative. A future start wraps the first unsigned elapsed sample.
        # Even the full 32-bit microsecond interval times 125 after conversion
        # to ms fits a signed word. MULS supplies N directly to ADDMI.
        replace(0xd2ef0, 0xe0020791, 0xe0120791)
        replace(0xd2ef4, 0xe0800182, 0x40800182)
    if revision >= 67:
        # The two Music UI show calls share one dispatch and return to e0eb0.
        dispatch = ELFFile(io.BytesIO(raw)).get_section_by_name('.song_dispatch')
        old = (0xe5901000, 0xe59120ac, 0xe0822001, 0x0a000003, 0xe59f11b8,
               0xe1a0e00f, 0xe1a0f002, 0xea000002, 0xe59f11ac, 0xe1a0e00f, 0xe1a0f002)
        if dispatch['sh_addr'] != 0xe0e84 or dispatch['sh_size'] != len(old) * 4:
            raise ValueError('invalid song panel dispatch')
        for i, original in enumerate(old):
            replace(0xe0e84 + i * 4, original, word(dispatch.data(), i * 4))
    if search_pin:
        # Vacant 260a immediately follows the Clock shortcuts. Extend
        # their getter by one key and route writes to Apple's toggle.
        branches = [(0x6b230, 0xea000029, symbols['search_home_mask']),
                    (0xcc234, 0xea0002e8, 0xccd74)]
        if revision >= 54:
            # cc198..cc1fc admit only 2601..260b here. 2601 is the only
            # case outside the 2602..260b jump table at cc20c.
            branches += [(0x6b20c, 0xea000032, symbols['queue_home_mask']),
                         (0x7337c, 0xea0002a7, 0x73d8c),
                         (0xcc210, 0xea0002f1, 0xccd74)]
            # Reset Home preserves Alarm Backlight and Artist sort (bits
            # 24, 27 and 28). Factory reset still clears the entire mask.
            replace(0x38a84c, 0xe2011401, 0xe2011419)
        if revision >= 62:
            # 25ff is the unused slot between the native 25fe and
            # 2600 settings. Only that slot reaches cc1b4.
            branches += [(0x6b204, 0xea000034, symbols['recent_home_mask']),
                         (0x73374, 0xea0002a9, 0x73d8c),
                         (0xcc1b4, 0xea000308, 0xccd74)]
        for at, old, dest in branches:
            distance = dest - at - 8
            if distance % 4 or not -(1 << 25) <= distance < 1 << 25:
                raise ValueError('invalid Main Menu preference branch')
            replace(at, old, 0xea000000 | ((distance >> 2) & 0xffffff))
        replace(0x384e8c, 0xe35c0002, 0xe35c0003)
    if revision >= 56:
        # Keep the r52 lift/accelerator path for all ordinary lists. This
        # BL is inside the ARM disc dispatcher, after native acceleration.
        site = 0x38ff20
        def branch(target):
            offset = target - site - 8
            if offset % 4 or not -(1 << 25) <= offset < 1 << 25:
                raise ValueError('invalid wheel destination')
            return 0xeb000000 | ((offset >> 2) & 0xffffff)
        if exports['wheel_dispatch'] != 0x362e8c:
            raise ValueError('unexpected wheel dispatcher')
        replace(site, branch(exports['wheel_dispatch']), branch(symbols['search_wheel']))
        replace(0x29054, 0x35c128 - 0x29030, symbols['search_event'] - 0x29030)
        replace(0x29090, 0x38f714 - 0x29030, symbols['search_draw'] - 0x29030)
    usage = install_resources(image, search_pin=search_pin, revised=revision >= 54,
                              nested=revision >= 55, strip=revision >= 56, editor=revision >= 57,
                              mixed=revision >= 58, queue_first=revision >= 59, recent=revision >= 62,
                              disc=revision >= 64)
    usage.update(ui_bytes=len(code), added_state_bytes=end - RAM_OLD)
    return {'r52-ui.elf': raw, 'r52-ui-symbols.json': report(symbols),
            'r52-ui-edits.json': report(edits)}, usage


def protect(image):
    """Only dead script storage is reclaimable. Exclude all live directory spans."""
    if digest(image) != IMAGE_SHA or len(image) != 0x390000:
        raise ValueError('wrong r51 OSOS')
    root = 0x1a507c
    base = root + word(image, root + 4)
    blocks = ((0x1b58c0, 0x1b7700), (0x1b7800, 0x1bfff0), (0x360e00, CODE_END),
              (0x37d160, 0x37fbc8))
    for header, entries in directory(image).values():
        table = root + word(image, header + 12)
        stop = table + 12 * len(entries)
        spans = [(table, stop)]
        spans.extend((base + off, base + off + n) for _, off, n in
                     struct.iter_unpack('<III', image[table:stop]))
        if any(lo < end and hi > start for lo, hi in spans for start, end in blocks):
            raise ValueError('live resource intersects r52 storage')


def transform(base, root, revision=52):
    import r52_audio
    import r52_queue
    import r52_wheel
    import r52_chrono
    import r52_sleep
    if revision not in REVISIONS:
        raise ValueError('unsupported preview revision')
    protect(base)
    image = bytearray(base)
    artifacts, exports = {}, {}
    for module in (r52_audio, r52_wheel, r52_chrono, r52_queue, r52_sleep):
        path = root / module.__name__
        path.mkdir()
        if module is r52_queue:
            result = module.install(image, path, revised=revision >= 54, speaker=revision >= 59,
                                    plain=revision >= 60, resume=revision >= 65,
                                    keyed=revision >= 68)
        elif module is r52_chrono:
            result = module.install(image, path, revised=revision >= 54, recent=revision >= 62,
                                    scan=revision >= 64)
        elif module is r52_sleep:
            result = module.install(image, path, endings=revision >= 61, disc=revision >= 64)
        else:
            result = module.install(image, path)
        for key, data in result.items():
            if key.endswith('-symbols.json'):
                exports.update(json.loads(data))
        artifacts.update(result)
    if revision >= 68:
        import slide_priority
        path = root / 'slide_priority'
        path.mkdir()
        artifacts.update(slide_priority.install(image, path))
    files, usage = install_ui(image, root, exports, revision)
    artifacts.update(files)
    if len(image) != len(base) or image[-4:] != base[-4:]:
        raise ValueError('r52 grew outside the r51 image')
    return bytes(image), artifacts, usage


def inherited(image, revision=52):
    files = {}
    for pattern in ('*.elf', '*-symbols.json', '*-layout.json', '*-edits.json',
                    'diagnostics-cleanup.json', 'about-version.json'):
        for path in BASE.with_suffix('.artifacts').glob(pattern):
            raw = path.read_bytes()
            if path.suffix == '.elf':
                section = ELFFile(io.BytesIO(raw)).get_section_by_name('.text')
                pos, at, n = section['sh_offset'], section['sh_addr'], section['sh_size']
                if at + n > len(image):
                    raise ValueError(f'out of range overlay {path.name}')
                raw = raw[:pos] + image[at:at + n] + raw[pos + n:]
            if path.name == 'about-version.json':
                raw = report(dict(json.loads(raw), revision=revision, display_version=f'3.1.1 / r{revision}'))
            files[path.name] = raw
    return files


def build(output, revision=52):
    art = output.with_suffix('.artifacts')
    if any(p.exists() or p.is_symlink() for p in (output, art)):
        raise ValueError('choose a fresh output to preserve evidence')
    if digest(BASE.read_bytes()) != BASE_SHA:
        raise ValueError('r51 archive pin')
    infos, members, comment = read_archive(BASE)
    with TemporaryDirectory() as tmp:
        image, files, usage = transform(payload(members[MEMBER]), Path(tmp), revision)
    members[MEMBER] = bytes(repack(read_archive(ROOT / 'iPod_4.3.1.1.ipsw')[1][MEMBER], image))
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        archive = Path(tmp) / 'candidate.ipsw'
        with ZipFile(archive, 'w') as z:
            z.comment = comment
            for info in infos:
                z.writestr(info, members[info.filename])
        if read_archive(archive)[1:] != (members, comment):
            raise ValueError('IPSW readback mismatch')
        art.mkdir()
        for name, data in (inherited(image, revision) | files).items():
            (art / name).write_bytes(data)
        os.link(archive, output)
    sha = digest(output.read_bytes())
    (art / 'build.json').write_bytes(report(dict(source_sha256=BASE_SHA, sha256=sha,
        osos_sha256=digest(image), osos_bytes=len(image), headroom=0,
        about_revision=revision, flashed=False, **usage)))
    return sha


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--revision', type=int, choices=REVISIONS, default=52)
    args = parser.parse_args()
    print(build(args.output, args.revision))
