"""Verify 4G previews against r51, native region boundaries and a fresh rebuild."""
import argparse
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from elftools.elf.elffile import ELFFile
from r52_build import (BASE, BASE_SHA, IMAGE_SHA, MEMBER, ROOT, digest, inherited,
                       transform)
from verify_pattern_package import ZIP_FIELDS, artifacts, payload, read_archive, repacked_stock, word
from verify_resources import directory, records
from r52_resources import install_resources

# Neither the builder's patch manifests nor the candidate's ELF files are
# authoritative for what bytes are permitted to change.
REGIONS = {
    'r52-chrono.elf': (0x1b58c0, 0x1b7700), 'r52_sleep.elf': (0x1b7800, 0x1b9000),
    'r52_audio.elf': (0x360e00, 0x362e00), 'r52_wheel.elf': (0x362e00, 0x363e00),
    'r52-queue.elf': (0x363e00, 0x366e00), 'r52-ui.elf': (0x366e00, 0x36c3b0),
}
WORDS = (
    0x89d80, 0x89eec, 0x89f2c, 0x89c60, 0x1165bc, 0xca398, 0xa9e40,
    0x4a498, 0x4bd28, 0x38fe20, 0x38fe54, 0x38fe58, 0x38fe5c,
    0x35a0e4, 0x35a1f4, 0x35a350, 0x35a4ac, 0x35a608, 0x1d0ab8,
    0x35a7b0, 0x1d02d0, 0x1d0150, 0x35a958, 0x14967c, 0x862e8,
    0x866d4, 0x38ff20, 0x35c0b8, 0x35bb6c, 0xa71a0, 0xa71ac,
    0xa71dc, 0xa72d4, 0xa841c, 0xa860c, 0x1e0068, 0x256c0, 0x262e4,
    0x23024, 0x4b0, 0x20428, 0x766b8, 0x3571bc, 0x358ed0, 0x38c9ac,
    0x38d068, 0x38d574, 0x1a50ac, 0x1a50b4, 0x1a50bc, 0x1a50c4,
    0x1a50ec, 0x1a50f4, 0x37fbd0, 0x23a98,
)


def regions(revision):
    if revision < 68:
        return REGIONS
    return REGIONS | {'r52_wheel.elf': (0x362e00, 0x363400), 'slide-priority.elf': (0x363400, 0x363e00)}


def require(ok, issue):
    if not ok:
        raise ValueError(issue)


def check_usb(stock, image):
    # The name/entry pairs loaded at 1c2a8 and 1c468 identify these tasks
    # in Apple's 3.1.1 image. Compare against stock independently of r51.
    for name, lo, hi in (
            ('USB task registration', 0x1c200, 0x1c6b4),
            ('USBPowerSense', 0x159c34, 0x159c88),
            ('USBHandler and event loop', 0x1572bc, 0x158a1c),
            ('USB descriptor setters', 0x14c974, 0x14c990),
            ('USB descriptor setup', 0x14d4b0, 0x14f824),
            ('USB product strings', 0x1d12b8, 0x1d12d4),
            ('USB MSC initialization', 0xee3ac, 0xee4b0),
            ('USB MSC command and status', 0xad000, 0xadacc)):
        require(image[lo:hi] == stock[lo:hi], name)


def check_shortcuts(old, image, revision):
    # Compare every menu and caption with the unpinned preview. In particular
    # the indented Search label must never replace another action's caption.
    unpinned = bytearray(old)
    install_resources(unpinned)
    before, after = directory(bytes(unpinned)), directory(image)
    labels = before['Str '][1]
    added = {0x622e: '\u00a0Search\0'.encode()}
    if revision >= 54:
        added.update({0x622f: '\u00a0Playing Queue\0'.encode(), 0x6235: b'Clear Upcoming?\0'})
    if revision >= 56:
        labels = labels | {0x6220: b'Playing Next\0'}
        added[0x622f] = '\u00a0Playing Next\0'.encode()
    if revision >= 62:
        added.update({0x6250:b'Recently Added\0',0x6253:'\u00a0Recently Added\0'.encode()})
    if revision >= 64:
        added[0x6236] = b'End of Disc\0'
    require(not (added.keys() & labels.keys()), 'shortcut caption already occupied')
    require(after['Str '][1] == labels | added, 'unexpected shortcut captions')
    menus, actual = before['Menu'][1], after['Menu'][1]
    require(actual.keys() == menus.keys() | ({0x621e} if revision >= 54 else set()), 'menu set')
    if revision >= 54:
        require([(word(row, 12) >> 2, word(row, 20)) for row in records(actual[0x621e])]
                == [(1860, 0x2609), (2589, 0x622d)], 'clear confirmation')
    for key, data in menus.items():
        if key in (0x2512, 0x278f):
            rows = records(actual[key])
            home = key == 0x2512
            if revision>=62:
                first=rows.pop(1)
                require((word(first,12)>>2,*(word(first,i) for i in (20,24,32)))==
                        ((2593,0x6250,0x25ae,0x25ff) if home else (2155,0x6253,0x25ff,0x6253)),
                        'Recently Added shortcut')
            shortcuts = [(2563, 0x6223, 0x25ae, 0x260a) if home else (2155, 0x622e, 0x260a, 0x622e)]
            if revision >= 54:
                shortcuts.append((2587, 0x6220, 0x25ae, 0x2601) if home else (2155, 0x622f, 0x2601, 0x622f))
            require(rows[:9] + rows[9+len(shortcuts):] == records(data), 'existing shortcut rows')
            for row, fields in zip(rows[9:], shortcuts):
                require((word(row, 12) >> 2, *(word(row, i) for i in (20, 24, 32))) == fields,
                        'shortcut binding')
        elif revision>=64 and key==0xffffff55:
            rows = records(actual[key])
            require(rows[:7] + rows[8:] == records(data), 'existing sleep choices')
            require((word(rows[7],12), word(rows[7],20), word(rows[7],24)) ==
                    (2599*4+2, 0x6236, 0x6236), 'End of Disc binding')
        elif revision>=62 and key==0x25ee:
            first,*rest=records(actual[key])
            require((word(first,12),word(first,20))==(2593*4+2,0x6250) and rest==records(data),
                    'Recently Added first in Music')
        elif revision >= 59 and key in (0x6102, 0x6109):
            rows = records(data)
            require(records(actual[key]) == rows[-1:] + rows[:-1], 'Playing Next first')
        else:
            require(actual[key] == data, f'unrelated menu {key:#x}')


def contract(old, image, files, expected, wanted, revision):
    require(len(image) == len(old) == 0x390000, 'OSOS length')
    require(image[0x766b0:0x766bc] == f'3.1.1 / r{revision}\0'.encode(), 'About')
    require(word(image, 0x20428) - word(old, 0x20428) ==
            word(image, 0x4b0) - 0x1453465c, 'startup zero extent')
    require(files.keys() == wanted.keys(), 'artifact set')
    allowed = bytearray(old)
    extra = (0x6b230, 0xcc234, 0x384e8c) if revision >= 53 else ()
    if revision >= 67:
        guard = json.loads(files['r52-ui-symbols.json'])['song_slide']
        require(0x366e00 <= guard < 0x36c3b0 and not guard % 4, 'song slide code')
        require(word(image, 0xe0ea8) == 0xea000000 | ((guard-0xe0eb0)//4), 'panel refresh')
        require(word(image, 0xe0eac) == 0x23d7c and
                image[0xe1054:0xe105c] == bytes.fromhex('13330000 12330000'), 'panel literals')
        dispatch = ELFFile(io.BytesIO(wanted['r52-ui.elf'])).get_section_by_name('.song_dispatch')
        require(dispatch['sh_addr'] == 0xe0e84 and dispatch.data() == image[0xe0e84:0xe0eb0],
                'Music UI dispatch bounds')
        allowed[0xe0e84:0xe0eb0] = dispatch.data()
    if revision >= 68:
        symbols = json.loads(files['slide-priority-symbols.json'])
        for site, opcode, name in ((0xe52b8, 0x1b000000, 'slide_start_hook'),
                                   (0xd3b2c, 0xea000000, 'slide_stop_hook'),
                                   (0x7cdec, 0xea000000, 'slide_loop_hook')):
            require(0x363400 <= symbols[name] < 0x363e00, name)
            require(word(image, site) == opcode | (((symbols[name]-site-8)//4) & 0xffffff), name)
            extra += (site,)
        # The main CPU decoder tasks keep Apple's priority until a slide borrows.
        for site in (0x1d898, 0x1d970):
            require(image[site:site+8] == bytes.fromhex('0700a0e3080084e5'), 'decoder priority')
        state = ELFFile(io.BytesIO(wanted['slide-priority.elf'])).get_section_by_name('.bss')
        require((state['sh_addr'], state['sh_size']) == (0x145347a0, 20), 'slide loan state')
    if revision >= 66:
        extra += (0xd2ef0, 0xd2ef4)
        require(image[0xd2ef0:0xd2ef8] == bytes.fromhex('910712e0 82018040'),
                'slide reversal timing')
    if revision >= 65:
        symbols = json.loads(files['r52-queue-symbols.json'])
        for site, name in ((0x7cbec, 'usb_capture'), (0xd3dc4, 'usb_disk'),
                           (0xd3310, 'usb_loaded'), (0xd34ec, 'usb_return'),
                           (0x9bd9c, 'queue_track_notify'), (0x48090, 'queue_append_notify'),
                           (0xd1f44, 'queue_order')):
            delta = symbols[name] - site - 8
            opcode = 0x1b000000 if site == 0xd3dc4 else 0xeb000000
            require(word(image, site) == opcode | ((delta//4) & 0xffffff), name)
            extra += (site,)
    if revision >= 64:
        extra += (0x4a390, 0x4bcd4, 0x4bd20, 0x4e18c)
    if revision >= 62:
        extra += (0x6b204,0x73374,0xcc1b4)
        require(word(image,0x73374)==0xea000284 and word(image,0xcc1b4)==0xea0002ee,
                'Recently Added setting')
    if revision >= 54:
        extra += (0x6b20c, 0x7337c, 0xcc210, 0x38a84c)
        require(word(image, 0x7337c) == 0xea000282, 'Playing Queue getter')
        require(word(image, 0xcc210) == 0xea0002d7, 'Playing Queue setter')
        require(word(image, 0x38a84c) == 0xe2011419, 'preserve sort and alarm on Home reset')
    if revision >= 56:
        extra += (0x29054, 0x29090)
        symbols = json.loads(files['r52-ui-symbols.json'])
        for slot, fn in ((0x24, 'search_event'), (0x60, 'search_draw')):
            require(0x29030 + word(image, 0x29030+slot) == symbols[fn], fn)
        require(word(image, 0x38ff20) == 0xeb000000 | (((symbols['search_wheel']-0x38ff28)//4) & 0xffffff),
                'search wheel dispatcher')
    for at in WORDS + extra:
        allowed[at:at+4] = image[at:at+4]
    for lo, hi in ((0x1b9000, 0x1bfff0), (0x3714e4, 0x37fbc8)):
        allowed[lo:hi] = image[lo:hi]
    states = []
    for name, (lo, hi) in regions(revision).items():
        require(files[name] == wanted[name], name)
        elf = ELFFile(io.BytesIO(files[name]))
        text = elf.get_section_by_name('.text')
        n = text['sh_size']
        require(text['sh_addr'] == lo and n and lo + n <= hi, name + ' bounds')
        allowed[lo:lo+n] = text.data()
        state = elf.get_section_by_name('.bss')
        if state and state['sh_size']:
            address = state['sh_addr']
            states.append((address, address + state['sh_size']))
    last = 0x1453465c
    for lo, hi in sorted(states):
        require(last <= lo < hi <= word(image, 0x4b0), 'state overlap')
        last = hi
    require(last == word(image, 0x4b0), 'missing state')
    require(allowed == image, 'unapproved change outside overlays or ELF mismatch')
    require(image == expected, 'candidate differs from fresh compilation')
    for name, data in wanted.items():
        require(data == files[name], name)
    groups = directory(image)
    if revision >= 53:
        check_shortcuts(old, image, revision)
        require(word(image, 0x384e8c) == 0xe35c0003, 'Main Menu getter')
        require(word(image, 0xcc234) == 0xea0002ce, 'Main Menu setter')
        require(groups['Str '][1][0x260a] == b'Confirm\0', 'reserved caption')
        for key, count in ((0x2512, 28), (0x278f, 26)):
            require(word(groups['Menu'][1][key], 0) == count + (revision >= 54) + (revision >= 62), 'shortcut count')
    for tag in ('BMap', 'Type', 'LDTm'):
        require(groups[tag][1] == directory(old)[tag][1], tag)
    commands = groups['TCmd'][1][0x2380]
    require(word(commands, 0) == (2600 if revision >= 64 else 2599 if revision >= 62 else 2593 if revision >= 56 else 2591 if revision >= 54 else 2587), 'command range')
    require(len(commands) <= 0x37fbc8 - 0x3714e4, 'command space')
    for name, labels in ((0x6102, 7), (0x6109, 7), (0xffffff55, 9 if revision >= 64 else 8)):
        require(word(groups['Menu'][1][name], 0) == labels, 'menu row count')


def verify(candidate, test=False):
    require(digest(BASE.read_bytes()) == BASE_SHA, 'parent archive')
    a, orig, comment = read_archive(BASE)
    b, now, new_comment = read_archive(candidate)
    attrs = lambda entries: [tuple(getattr(i, f) for f in ZIP_FIELDS) for i in entries]
    require(attrs(a) == attrs(b) and comment == new_comment, 'ZIP metadata')
    old = payload(orig.pop(MEMBER))
    member = now.pop(MEMBER)
    require(orig == now and digest(old) == IMAGE_SHA, 'parent or unrelated member')
    image = payload(member)
    revision = {b'r52\0': 52, b'r53\0': 53, b'r54\0': 54, b'r55\0': 55, b'r56\0': 56, b'r57\0': 57, b'r58\0': 58, b'r59\0': 59, b'r60\0': 60, b'r61\0': 61, b'r62\0': 62, b'r63\0': 63, b'r64\0': 64, b'r65\0': 65, b'r66\0': 66, b'r67\0': 67, b'r68\0': 68}.get(image[0x766b8:0x766bc])
    require(revision is not None, 'unrecognized 4G preview')
    stock = read_archive(ROOT/'iPod_4.3.1.1.ipsw')[1][MEMBER]
    require(repacked_stock(stock, image) == member, 'firmware envelope')
    check_usb(payload(stock), image)
    with TemporaryDirectory() as tmp:
        expected, new, usage = transform(old, Path(tmp), revision)
    wanted = inherited(expected, revision) | new
    root = candidate.with_suffix('.artifacts')
    files = artifacts(root)
    for name in ('about-version.json', 'diagnostics-cleanup.json'):
        files[name] = (root/name).read_bytes()
    contract(old, image, files, expected, wanted, revision)
    receipt = json.loads((root/'build.json').read_text())
    for key, value in dict(sha256=digest(candidate.read_bytes()), source_sha256=BASE_SHA,
                           osos_sha256=digest(image), osos_bytes=len(image), headroom=0,
                           about_revision=revision, flashed=False, **usage).items():
        require(receipt[key] == value, key)
    if test:
        damaged = bytearray(image)
        damaged[0x158a0c] ^= 1  # 4G product ID in the USBHandler literal pool
        try:
            check_usb(payload(stock), damaged)
        except ValueError:
            pass
        else:
            raise ValueError('USB identity corruption accepted')
        for at in (0xe0e84, 0xe0ea8, 0xe0eac, 0xd2ef0, 0xd2ef4, 0x7cbec, 0xd3dc4, 0xd3310, 0xd34ec, 0xd1f44, 0x9bd9c, 0x48090,
                   0x6b20c, 0x7337c, 0xcc210, 0x38a84c, 0x6b230, 0xcc234, 0x384e8c, 0x20428, 0x50000, 0x1e0068, 0x1b9000, 0x3714e4, 0x38ff20,
                   0x29054, 0x29090, 0x1b7740, 0x38ffff, *((0xe52b8, 0xd3b2c, 0x7cdec, 0x1d898, 0x1d970) if revision >= 68 else ()),
                   *(lo for lo, hi in regions(revision).values())):
            damaged = bytearray(image)
            damaged[at] ^= 1
            try:
                contract(old, damaged, files, expected, wanted, revision)
            except ValueError:
                continue
            raise ValueError(f'corruption accepted at {at:#x}')
        for name in ('r52-ui.elf', 'playback.elf', 'r52-queue-symbols.json', 'about-version.json'):
            try:
                contract(old, image, files | {name: b''}, expected, wanted, revision)
            except ValueError:
                continue
            raise ValueError('damaged artifact accepted ' + name)
    print(f'Verified 4G r{revision}', digest(candidate.read_bytes()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--self-test', action='store_true')
    options = parser.parse_args()
    verify(options.candidate, options.self_test)
