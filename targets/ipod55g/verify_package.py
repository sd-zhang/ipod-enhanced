"""Independent preservation/layout audit of a built 5.5G candidate."""
import argparse
import hashlib
import json
import struct
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from elftools.elf.elffile import ELFFile
from image import load_stock, resources, script_functions, word, MEMBER, ROOT
from verify_disc_contract import audit as audit_disc_contract

TEXT = 0x7358c0


def audit_about_version(stock, image, *, required=False, revision=None):
    """Independently constrain the sole display binding; retain older candidates."""
    old, new = resources(stock), resources(image)
    at, size = old['View'][0x5fdc]
    original = stock[at:at+size]
    at, size = new['View'][0x5fdc]
    actual = image[at:at+size]
    if actual == original and 0x7141 not in new['Str ']:
        assert not required, 'missing About revision'
        return None
    assert hashlib.sha256(original).hexdigest() == '33834af6571b4f38bbf718541b72b87f55f79fd19b5ea6f4e25d521a92450fcc', 'stock About View contract'
    expected = bytearray(original)
    struct.pack_into('<II', expected, 1072, 0, 0xffffffff)
    struct.pack_into('<H', expected, 1144, 0x7141)
    assert actual == expected, 'About Version binding/layout contract'
    assert 0x7141 in new['Str '], 'missing About revision string'
    at, size = new['Str '][0x7141]
    # r21 was withdrawn and is not an accepted label.
    shown = {b'1.3 / r19\0': 19, b'1.3 / r20\0': 20, b'1.3 / r22\0': 22, b'1.3 / r23\0': 23,
             b'1.3 / r24\0': 24, b'1.3 / r25\0': 25, b'1.3 / r26\0': 26,
             b'1.3 / r27\0': 27, b'1.3 / r28\0': 28, b'1.3 / r29\0': 29,
             b'1.3 / r30\0': 30, b'1.3 / r31\0': 31, b'1.3 / r32\0': 32,
             b'1.3 / r33\0': 33, b'1.3 / r34\0': 34, b'1.3 / r35\0': 35,
             b'1.3 / r36\0': 36, b'1.3 / r37\0': 37, b'1.3 / r38\0': 38,
             b'1.3 / r39\0': 39, b'1.3 / r40\0': 40,
             b'1.3 / r41\0': 41, b'1.3 / r42\0': 42,
             b'1.3 / r43\0': 43, b'1.3 / r44\0': 44,
             b'1.3 / r45\0': 45, b'1.3 / r46\0': 46,
             b'1.3 / r47\0': 47, b'1.3 / r48\0': 48,
             b'1.3 / r49\0': 49, b'1.3 / r50\0': 50,
             b'1.3 / r51\0': 51}.get(bytes(image[at:at+size]))
    assert shown is not None, 'About revision string contract'
    # A caller that knows the declared revision must see exactly that label:
    # the accepted labels differ from one another by single bits.
    assert revision is None or shown == revision, 'About revision string contract'
    revision = shown
    assert image[0x9ee70:0x9eed8] == stock[0x9ee70:0x9eed8], 'About stock version getter preservation'
    return {'revision': revision, 'text': f'1.3 / r{revision}', 'native_view': '0x5fdc',
            'stock_version_getter_preserved': True}


SCAN_WORDS = 278
SCAN_SHA = '6d87ef87f142cc49e372f2584c71387cb71294f14229f017f8ada572f06b05f0'


def audit_playlist_cache(image, symbols):
    start = symbols['ipod55g_playlist_invalidate']
    assert TEXT <= start < symbols['__extension_end'] and start % 4 == 0, 'playlist helper placement'
    # Independently pin the entire native ownership contract, restoring only
    # the one branch word in the original outer loop for the digest check.
    original = struct.pack('<I', 0xe92d4070) + image[0x1137c8:0x1137f4]
    assert hashlib.sha256(original).hexdigest() == '9e71ead7f9464acbc5f5690098110a3b96748ab58c68190dc937989dfc42603e', 'playlist loop contract'
    assert hashlib.sha256(image[0x110208:0x110308]).hexdigest() == 'b238312f68a5631595f03deaac1a09736dc399c658f5b0332e9e1f6b9704c8c8', 'playlist leaf contract'
    result = {'native_indexes': 48, 'always_native_indexes': [6, 7, 9, 24, 48], 'stateless': True}
    if 'ipod55g_playlist_scan' in symbols:
        # Only the conditional fallback to the r9 helper is position dependent.
        scan = symbols['ipod55g_playlist_scan']
        count, digest = SCAN_WORDS, SCAN_SHA
        if 'ipod55g_wide_scan' not in symbols:
            count, digest = 298, 'af55334afa71510e31b8ce640065b6f008beae0103070578659259238994297e'
        assert symbols.get('ipod55g_wide_scan', scan) == scan, 'playlist scan placement'
        assert TEXT <= scan and scan+count*4 <= symbols['__extension_end'] and scan % 4 == 0, 'playlist scan placement'
        words = list(struct.unpack_from(f'<{count}I', image, scan))
        fallback = words.pop(count-3)
        assert hashlib.sha256(struct.pack(f'<{count-1}I', *words)).hexdigest() == digest, 'playlist scan contract'
        at = scan+4*(count-3)
        offset = fallback & 0xffffff
        if offset & 0x800000: offset -= 0x1000000
        assert fallback >> 24 == 0x1a and at+8+4*offset == start, 'playlist scan fallback'
        result['empty_scan_words'] = 244
    return result


HOLD_SITE, HOLD_HOOK_WORDS = 0xd1b40, 10
# r22 and r23 cast the vote once per track and keep the handled track's id in
# one state word. r24 casts it on every check inside the lead and keeps none.
HOLD_ONCE_WORDS, HOLD_ONCE_SHA = 88, '5f34dd022177e218e1f2b633e611583644ac84058032b84d1f2728c7fcb0bc3f'
# Stateless forms by word count: (digest, the one revision that ships it).
# r25 also casts no vote when the cache holds what a start reads, and always
# casts it for an entry the start gate will not reuse.
HOLD_FORMS = {76: ('85990d61e79dbbc9d3ad1a4bc4352e541dce0659ba5945bc8fb553a15a0506ad', 24)}
HOLD_HOOK_SHA = '0eba613d91bc20943b648aac3e916ab0d3a428365f3ee0a9fc4dc52a25bc8726'
# r25 is one block: the reuse-gate routine, the hold routine, the hold's hook
# and the gate's hook, with every branch inside block-relative. Bytes:
# (digest, offsets of the hold routine and the two hooks).
HOLD_BLOCK = {1268: ('1fd11412712149af81aa6e519dd4c21c64f2d216d603f4df6059f224ce0b1f47', (168, 1224, 1264))}
GATE_SITE, GATE_ORIGINAL = 0x87bd0, 0xeb00481f      # bl 0x99c54 in the start gate 0x87b94


def audit_handover_hold(image, symbols):
    """r22: independent pin of the disk-hold check, its call site and the native routines it calls."""
    if 'ipod55g_handover_hold_hook' not in symbols:
        assert word(image, HOLD_SITE) == 0xebfefd43, 'disk hold site'
        assert word(image, GATE_SITE) == GATE_ORIGINAL, 'start gate site'
        return None
    start, hook = symbols['ipod55g_handover_hold'], symbols['ipod55g_handover_hold_hook']
    end = symbols['__extension_end']
    gated = 'ipod55g_reuse_gate_hook' in symbols
    native = bytearray(image)
    if gated:
        block = symbols['ipod55g_reuse_gate']
        placed = (start-block, hook-block, symbols['ipod55g_reuse_gate_hook']-block)
        size = placed[2]+4
        assert size in HOLD_BLOCK and HOLD_BLOCK[size][1] == placed, 'disk hold placement'
        assert TEXT <= block and block+size <= end and block % 4 == 0, 'disk hold placement'
        assert 'ipod55g_handover_held' not in symbols, 'disk hold state'
        assert hashlib.sha256(image[block:block+size]).hexdigest() == HOLD_BLOCK[size][0], 'disk hold contract'
        struct.pack_into('<I', native, GATE_SITE, GATE_ORIGINAL)     # its branch is checked with the others
        return {'site': hex(HOLD_SITE), 'gate_site': hex(GATE_SITE), 'lead_ms': 3000, 'hold_ms': 5000,
                'vote': 'every check in the lead', 'form_revision': 25,
                'no_vote_when': 'entry reusable and complete or start cached',
                'kept_head_reusable_while_start_cached': True, 'native_read_ahead_check_unchanged': True,
                **hold_natives(native)}
    assert word(image, GATE_SITE) == GATE_ORIGINAL, 'start gate site'
    once = 'ipod55g_handover_held' in symbols
    count = HOLD_ONCE_WORDS if once else (hook-start)//4      # a stateless routine ends where its hook begins
    assert once or (count in HOLD_FORMS and hook == start+4*count), 'disk hold placement'
    assert TEXT <= start and start+4*count <= end and start % 4 == 0, 'disk hold placement'
    assert TEXT <= hook and hook+4*HOLD_HOOK_WORDS <= end and hook % 4 == 0, 'disk hold placement'
    words = list(struct.unpack_from(f'<{count}I', image, start))
    if once:
        # Two words depend on the link: the routine's literal for its state
        # word and the hook's call to the routine. Pin every other word by digest.
        state = symbols['ipod55g_handover_held']
        literal = words[82]; words[82] = 0
        assert hashlib.sha256(struct.pack(f'<{count}I', *words)).hexdigest() == HOLD_ONCE_SHA, 'disk hold contract'
        assert literal == state and TEXT <= state-0x10000000 and state-0x10000000+4 <= end and state % 4 == 0, 'disk hold state'
        assert image[state-0x10000000:state-0x10000000+4] == bytes(4), 'disk hold state'
    else:
        # Position independent; only the hook's call depends on the link.
        assert hashlib.sha256(struct.pack(f'<{count}I', *words)).hexdigest() == HOLD_FORMS[count][0], 'disk hold contract'
    words = list(struct.unpack_from(f'<{HOLD_HOOK_WORDS}I', image, hook))
    call = words[7]; words[7] = 0
    assert hashlib.sha256(struct.pack(f'<{HOLD_HOOK_WORDS}I', *words)).hexdigest() == HOLD_HOOK_SHA, 'disk hold hook contract'
    offset = call & 0xffffff
    if offset & 0x800000: offset -= 0x1000000
    assert call >> 24 == 0xeb and hook+28+8+4*offset == start, 'disk hold hook call'
    revision = None if once else HOLD_FORMS[count][1]
    return {'site': hex(HOLD_SITE), 'lead_ms': 3000, 'hold_ms': 5000, 'vote': 'once per track' if once else 'every check in the lead',
            'form_revision': revision, 'no_vote_when': 'entry complete',
            'native_read_ahead_check_unchanged': True, **hold_natives(native)}


def hold_natives(image):
    """The native routines the hold calls or relies on, with the gate's call as stock has it."""
    for (first, last), digest in (((0x91054, 0x91164), '94f97e71232e8d3eddb82fd52e447978c18bafd03dc2e3a61dff527e42ee4159'),
                                  ((0x99ca4, 0x99ce4), 'bfa5eb5d9eea97bc50a70c79ca6baf470c6dfb84499caee77a7a779a7e89b019'),
                                  ((0x904d4, 0x90564), '1294f6a8ddccf88830276e46d36dcc7269c1f78097d57aa9ccad271b147b6448'),
                                  ((0x94d80, 0x94e08), 'cffa7310623c01d1ca3e4203b7e8ccdd633812cda3e41f51c1f5aed443e453b6'),
                                  ((0x94e6c, 0x94ee8), '2614e0ba326efcc6d74e627e9681604bc6ad0a3a14a5ccde55072086193e3a31'),
                                  # The call that posts the vote and the task that receives it on queue 0x14.
                                  ((0xa6770, 0xa67b0), '50c6319fa283200196e6f65784714adfb9191387d3eda2de0470173190848250'),
                                  ((0x284b0c, 0x284e4c), '5bc35c1f77434b2513a26aef8b974b96b9079285d7395cbb0c0579ba26cb46ba'),
                                  # r25's cached-start test: first-node and spanning-node lookups, nth node, containment.
                                  ((0x99bc4, 0x99c54), 'e3352b7dbc2498f5b9cf89ee32425dc3b5abfd2af3e4f83c5e1c3203be3cdd4e'),
                                  ((0x99c54, 0x99ca4), '2df5c200a64d1cdcb2ff7d113b4700ed8a6a894c9bd0c149b3660dc5571ea52f'),
                                  ((0x904a8, 0x904d4), '81133a07da799673a4ff2d8778006f4c1fe6007aa328e982a7c3cd156818b802'),
                                  # The start routine and its gate, which reuses a cached entry or loads it again.
                                  ((0x87b94, 0x87c2c), 'a0997044889e83cfc27b01c4456b254de6d1b8aa1514b61e1de229c817428389'),
                                  ((0x92750, 0x92838), 'e9e06622fa56cf9cbef8ddf0fe520216e51ae57f27e2a5f7665b3443b3c73224')):
        assert hashlib.sha256(image[first:last]).hexdigest() == digest, f'disk hold native contract {first:#x}'
    return {}


# The two requests in native 0x1153d4, for the whole file and for a prefix, and the slide's range lookup.
SKIP_WHOLE, SKIP_PREFIX, SKIP_WINDOW = (0x115438, 0xebff9c2f), (0x1154fc, 0xebff9bfe), (0xb08fc, 0xebffa4d4)
# Code bytes: (digest, offsets of the window routine and the two hooks, the
# one revision that ships it, the request it replaces). r23 walks the file
# before it knows a block is free; r24 asks the pool first; both replace the
# request for the whole file, for a following track only. r25 replaces the
# prefix request, so a track about to play is covered too, reads an ID3v2
# tag header and keeps an MP4 head as a detached view.
SKIP_FORMS = {1472: ('f2b4119cdc50b6962de85d315e76f99c93986658917646e3565e799ef7249b97', (1140, 1444, 1468), 23, SKIP_WHOLE),
              1468: ('f063f6017ff2a5d167b80dee90441d4787ae2e34d9de74544820e5fb65671f27', (1136, 1440, 1464), 24, SKIP_WHOLE),
              1888: ('17262e96a938b0d16b719f4eebe7b46525409febe3525398430c0e99d1255bbb', (1372, 1868, 1884), 25, SKIP_PREFIX)}
# r23 and r24 end in a one-word hook. r25's window hook is five words: it also
# presets the slide's r8, which one stock path reads before setting.
SKIP_WINDOW_HOOK_WORDS = {25: 5}


def skip_sites(symbols):
    """(site, original word, hook symbol) for the read-ahead form these symbols describe."""
    code_bytes = symbols['ipod55g_read_ahead_window_hook']-symbols['ipod55g_read_ahead_request']+4
    assert code_bytes in SKIP_FORMS, 'read-ahead skip placement'
    return ((*SKIP_FORMS[code_bytes][3], 'ipod55g_read_ahead_request_hook'), (*SKIP_WINDOW, 'ipod55g_read_ahead_window_hook'))


def audit_read_ahead_skip(image, symbols):
    """r23: independent pin of the art-skipping read-ahead, its two call sites and the native cache routines."""
    if 'ipod55g_read_ahead_request_hook' not in symbols:
        for site, original in (SKIP_WHOLE, SKIP_PREFIX, SKIP_WINDOW):
            assert word(image, site) == original, 'read-ahead skip site'
        return None
    sites = skip_sites(symbols)
    for site, original in (SKIP_WHOLE, SKIP_PREFIX):            # the request this form does not replace is native
        assert site == sites[0][0] or word(image, site) == original, 'read-ahead skip site'
    start = symbols['ipod55g_read_ahead_request']
    # One contiguous block: both routines and their literals, then both hooks.
    # Native addresses are literals and every branch inside is block-relative.
    placed = tuple(symbols[name]-start for name in ('ipod55g_read_ahead_window', 'ipod55g_read_ahead_request_hook',
                                                    'ipod55g_read_ahead_window_hook'))
    code_bytes = placed[2]+4
    assert code_bytes in SKIP_FORMS and SKIP_FORMS[code_bytes][1] == placed, 'read-ahead skip placement'
    pinned = placed[2]+4*SKIP_WINDOW_HOOK_WORDS.get(SKIP_FORMS[code_bytes][2], 1)
    assert TEXT <= start and start+pinned <= symbols['__extension_end'] and start % 4 == 0, 'read-ahead skip placement'
    assert hashlib.sha256(image[start:start+pinned]).hexdigest() == SKIP_FORMS[code_bytes][0], 'read-ahead skip contract'
    native = bytearray(image)
    for site, original, _ in sites: struct.pack_into('<I', native, site, original)
    for (first, last), digest in (
            ((0x1153d4, 0x11550c), 'c0fd9f4cd73fc43b83816cd8b2381743f459bfa8f78d8fa39ee8342eed0bb972'),
            ((0xb08d4, 0xb0bd8), 'fabdff8135e4553e25a77a3656f728f46bdfdd93ec2da7501b57631eb8a6f872'),
            ((0xfc4fc, 0xfc644), 'bdd6b40c81753117eb255cdfa3aeae9d380ee309d6bd8357f87a242424417c51'),
            ((0x99c54, 0x99ca4), '2df5c200a64d1cdcb2ff7d113b4700ed8a6a894c9bd0c149b3660dc5571ea52f'),
            ((0x95f50, 0x95f8c), 'a2323718d38afa602dcc8285eb39c363fb417acc11de20897a91566e6131c351'),
            ((0x9c1ec, 0x9c224), '90936998d1d10dc65daad503751b635261cb3306206e06b7a4c55ff201aa71cf'),
            ((0xa29cc, 0xa2a28), 'b0339cecf9c39c0f5c12acce9d38e6153a042619e9d9e7e08090ea94d8c3823c'),
            ((0xa8d38, 0xa8dc4), 'af03a01701f92cfaf42a7f5298b46f3c74cad735a36bb7c487bd51c6a9f3e16b'),
            ((0x904a8, 0x904d4), '81133a07da799673a4ff2d8778006f4c1fe6007aa328e982a7c3cd156818b802'),
            ((0xa4400, 0xa458c), '876f56ed6cc6ad150b08ff84e93a173a01b6175de3f71dbbbcca5aa85c41a780'),
            ((0x87cec, 0x87e84), '83f5ed8ba5ba351c5510d0b2a8c42750d084ce477a2d0c8bb5ffa169a7a04d55'),
            ((0x112a5c, 0x112c9c), '7a11c1add2cbf7684a47b3d88190420433df207a3f0e6903de4e8f44d0b72d6a'),
            ((0x9aae8, 0x9ac30), 'c4fbc6451d4a9940ce1641bea836e82f06e925c689224706fabb1fdcd628295e'),
            ((0x2038b0, 0x203c40), '5e9c6ac00a4bfed27e4d83666b8a24e845c96430583905ecba602f21281664bc'),
            ((0x99bc4, 0x99c54), 'e3352b7dbc2498f5b9cf89ee32425dc3b5abfd2af3e4f83c5e1c3203be3cdd4e'),
            ((0xfd188, 0xfd294), 'cfd2cd9f6d7bfecbd11a16d2311bb8ac9e6c188a91bdebcac9375db4f6ff89fd'),
            ((0x10a4c4, 0x10a514), '73c35c5c87fd1052408dfdc0acb2bf2cf066882ad663067bdc2a184cad54b8cc'),
            ((0x10e904, 0x10e994), 'b1168b721ecc15d62d33852e02e62eda221b0b66a6d734a1ff74af0de231e34b'),
            ((0x20371c, 0x20378c), '421b502ed7b1c660461f273d90cb4e2af24d2b1ed9e0650cfef6be47bd9eef68'),
            ((0xa8c9c, 0xa8ce0), '578101a5e1b7c83f5921ef4090f6e7e0d1f4910ba5b1ae4a1751b1ceabd582ce'),
            ((0x22a054, 0x22a144), 'd64dc78c1918dc231969ee125aca793e3a73b9fab60fa2220a8304650c8da9e8'),
            ((0x2778f0, 0x278018), '6064739b3de9490489df060b6e2d66ce3c752882a34a3cf6e801f6c3107ce94e'),
            ((0x1279a4, 0x128184), 'd48241dabde941e9c01fd9a54f88794c99de8a168bd57141e8f5b9f9e8acbb74'),
            ((0xd0664, 0xd075c), '24452de49b18e0f5e00312a31d01363da27813b75503e5c4cd157b775835d843'),
    ):
        assert hashlib.sha256(native[first:last]).hexdigest() == digest, f'read-ahead skip native contract {first:#x}'
    revision = SKIP_FORMS[code_bytes][2]
    return {'sites': [hex(site) for site, _, _ in sites], 'code_bytes': code_bytes, 'form_revision': revision,
            'pool_checked_before_the_file': revision >= 24, 'id3_tags': revision >= 25, 'mp4_head_kept': revision >= 25,
            'track_about_to_play': revision >= 25, 'slide_r8_preset': revision >= 25, 'pinned_bytes': pinned,
            'stock_request_for_other_files': True}


def audit_script_globals(image, symbols):
    """Independent instruction/resource contract; never call the installer."""
    start = symbols['ipod55g_script_globals']
    assert start >= TEXT and start % 4 == 0, 'ScriptVM trampoline alignment'
    instruction = word(image, 0xd62f0)
    displacement = instruction & 0xffffff
    if displacement & 0x800000: displacement -= 0x1000000
    assert instruction >> 24 == 0xea and 0xd62f8+displacement*4 == start, 'ScriptVM branch'
    expected = (0xe59f1010, 0xe0401001, 0xe3510053, 0x359ff008,
                0xe59f2008, 0xe59ff008, 5010, 0xd6348, 0x108317b0, 0xd62f4)
    assert image[start:start+40] == struct.pack('<10I', *expected), 'ScriptVM trampoline contract'
    for at, value in ((0xd62f4, 0xe59f310c), (0xd6348, 0xe59c1000),
                      (0xd634c, 0xe59fc0bc), (0xd6350, 0xe1500001),
                      (0xd6400, 0x10822abc), (0xd6404, 0x108317b0),
                      (0xd6410, 0x10822ac0)):
        assert word(image, at) == value, 'ScriptVM native continuation/literal'
    assert struct.unpack_from('<H', image, 0x4fd746)[0] == 3961, 'ScriptVM function base'
    at, size = resources(image)['TCmd'][0x2380]
    blob = image[at:at+size]
    head = 8+4*struct.unpack_from('<H', blob, 6)[0]
    count, explicit = struct.unpack_from('<HH', blob, head)
    assert count >= explicit and 3961+count-explicit == 5010, 'ScriptVM implicit endpoint'
    ids = struct.unpack_from(f'<{explicit}H', blob, head+4)
    assert all(not 5010 <= atom < 5093 for atom in ids), 'ScriptVM function/global collision'
    directory = (head+4+2*explicit+3)&~3
    offsets = struct.unpack_from(f'<{count+1}I', blob, directory)
    body = directory+4*(count+1)
    assert offsets[0] == 0 and body+offsets[-1]+4 <= len(blob), 'ScriptVM function bounds'
    for i, (begin, end) in enumerate(zip(offsets, offsets[1:])):
        assert end-begin >= 12 and body+end <= len(blob), 'ScriptVM function bounds'
        atom = struct.unpack_from('<H', blob, body+begin)[0]
        assert atom == (3961+i if i < count-explicit else ids[i-count+explicit]), 'ScriptVM ordinal'
    assert struct.unpack_from('<HH', blob, body+offsets[-1]) == (83, 0), 'ScriptVM global interval'
    return {'implicit_globals': 83, 'explicit_globals': 0, 'stateless': True}


def audit(stock, firmware, elf_path, symbols):
    size = word(firmware, 0x4210)
    assert size >= 0x736000 and size % 0x800 == 0, 'OSOS disk length'
    image = firmware[0x5000:0x5000+size]
    assert len(image) == size and word(firmware, 0x421c) == sum(image) & 0xffffffff, 'OSOS checksum'
    prefix = bytearray(stock.firmware[:0x5000])
    struct.pack_into('<I', prefix, 0x4210, size)
    struct.pack_into('<I', prefix, 0x421c, sum(image) & 0xffffffff)
    for at in (0x4234, 0x425c):
        struct.pack_into('<I', prefix, at, word(stock.firmware, at)+size-0x736000)
    assert firmware[:0x5000] == prefix, 'container preservation'
    assert firmware[0x5000+size:] == stock.firmware[0x73b000:], 'RSRC/AUPD/suffix preservation'
    end = word(image, 0xe8)
    assert TEXT < end <= 0x800000 and end % 4 == 0, 'loaded endpoint'
    assert image[end-4:end] == bytes.fromhex('55aa55aa') and not any(image[end:]), 'marker/padding'
    assert word(image, 0x308) == word(image, 0xdec) == end-4+0x4000000, 'startup marker references'
    expected = {0xe8: end, 0x308: end-4+0x4000000, 0xdec: end-4+0x4000000}
    # Fixed, independently enumerated hook contracts; do not import installers.
    pointers = {
        0x4fcd68: ('actions_artist', 0), 0x4fcd78: ('actions_album', 0),
        0x66fb34: ('pomo_ui_command', 0), 0x66fac8: ('pomo_ui_property', 0),
        0x66fa9c: ('pomo_ui_event', 0), 0x66c94c: ('pomo_home_setting_get', 0),
        0x66c950: ('pomo_home_setting_set', 0),
    }
    endings = 'sleep_tick' in symbols
    if endings:
        pointers.update({0x66c994: ('sleep_choice', 0), 0x66c98c: ('sleep_setting', 0)})
    queue = 'actions_property' in symbols
    if queue:
        pointers.update({0x670fa8: ('actions_notify', 0), 0x670fb0: ('actions_property', 0),
                         0x670fc8: ('actions_row', 0)})
    for at in (0xa22ec, 0xa7a28, 0xb01d8, 0xb3864, 0xbb21c, 0x1135d8):
        pointers[at] = ('pomo_calendar', 0)
    for at in (0x90730, 0x9e890, 0xa22f4, 0xb38e0, 0xfff38, 0x1020d0, 0x285580):
        pointers[at] = ('pomo_calendar', 12)
    for at in (0xa641c, 0x27e948, 0x2804dc, 0x286084, 0x281334):
        pointers[at] = ('ipod55g_alarm_signal_table', 4 if at == 0x281334 else 0)
    for at, (name, offset) in pointers.items(): expected[at] = symbols[name]+offset
    expected.update({0xfff28: 0xe3540006, 0xa229c: 0xe3500006, 0x4f8904: 0x188,
                     0x151a04: 0xe1a00000})
    # Enumerate independently of the installer. Audio, preference layout and
    # localized captions remain covered by the full stock preservation check.
    for at, value in ((0x192368, 0xe3510003), (0x192394, 0x03c00002),
                      (0x192398, 0x03800001), (0x1923a4, 0x03c00001),
                      (0x1923a8, 0x03800002), (0x193804, 0xe3a00002),
                      (0x19381c, 0xe3a00003), (0x193e3c, 0x03a00003),
                      (0x193e4c, 0x03a00002)):
        assert word(image, at) == value, f'Clicker settings contract {at:#x}'
        expected[at] = value
    branches = (
        (0xd62f0, 'ipod55g_script_globals', 0xea),
        (0x1137c4, 'ipod55g_playlist_scan' if 'ipod55g_playlist_scan' in symbols
         else 'ipod55g_playlist_invalidate', 0xea),
        *(((HOLD_SITE, 'ipod55g_handover_hold_hook', 0xeb),) if 'ipod55g_handover_hold_hook' in symbols else ()),
        *(((GATE_SITE, 'ipod55g_reuse_gate_hook', 0xeb),) if 'ipod55g_reuse_gate_hook' in symbols else ()),
        *(tuple((site, name, 0xeb) for site, _, name in skip_sites(symbols)) if 'ipod55g_read_ahead_request_hook' in symbols else ()),
        (0xa22a8, 'pomo_boot_hook', 0xeb), (0x28557c, 'pomo_background_hook', 0xea),
        (0xb3764, 'pomo_set_clock', 0xea), (0xbb118, 'pomo_set_zone', 0xea),
        (0x190a4c, 'alarm_reset_main_menu', 0xea), (0xf3dc0, 'alarm_defaults', 0xea),
        (0xaf88c, 'alarm_preferences_loaded_hook', 0xea),
        (0x193488, 'pomo_home_mask', 0xeb), (0x19353c, 'pomo_home_mask', 0xeb),
        (0x1519fc, 'pomo_timer_deliver', 0xeb),
        (0x238070, 'ipod55g_clock_alarm_signal', 0x0a), (0x2381d0, 'ipod55g_clock_alarm_signal', 0x0b),
        (0x285174, 'ipod55g_alarm_worker', 0xeb), (0xc71f0, 'ipod55g_alarm_begin_hook', 0xeb),
        (0xc7220, 'ipod55g_alarm_timer_hook', 0xeb), (0xc71d4, 'ipod55g_alarm_drain', 0xeb),
        (0x285100, 'ipod55g_alarm_cancel_hook', 0xea),
        (0x284588, 'ipod55g_alarm_light_wait', 0xeb), (0x284918, 'ipod55g_alarm_light_wait', 0xeb),
        (0x266288, 'ipod55g_alarm_power', 0xea), (0x26617c, 'ipod55g_alarm_brightness', 0xea),
    )
    if endings:
        branches += ((0xd1ad8, 'sleep_at_position', 0xeb), (0xd1b18, 'sleep_at_end', 0x0a),
                     (0xa13d8, 'sleep_tick', 0x1b))
    raster = ((0x11db34, 'ipod55g_copy_rect', 0xea), (0x109e2c, 'ipod55g_glyph_pair', 0x8a))
    if 'ipod55g_blend_bitmap' in symbols:
        raster += ((0x116768, 'ipod55g_blend_bitmap', 0xea),)
    artwork = ((0x11db30, 'ipod55g_copy_shifted', 0x1a), (0xc5884, 'ipod55g_cover_and', 0xea),
               (0xc5abc, 'ipod55g_cover_and_shifted', 0xea))
    if any(name in symbols for _, name, _ in artwork):
        raster += artwork
    if any(name in symbols for _, name, _ in raster):
        base = symbols.get('ipod55g_copy_rect', 0)
        if 'ipod55g_single_column' in symbols:
            raster += ((0x11d990, 'ipod55g_single_column', 0xea),)
            length, offsets = 2768, [0, 688, 1072, 1500, 2076, 2308, 2652]
            digest = 'b9eacf454978b4641d8e4e52c64728df3492c6e16c39d993c7f03a1c2905b92c'
            if 'ipod55g_black_text' in symbols:
                raster += ((0x109840, 'ipod55g_black_text', 0xea),)
                offsets.append(length)
                length = 4184
                digest = '173798eeb8c86412451ba02c466503ba05d57d4ef34b4c173e9f2e97c1f4a363'
                assert symbols.get('ipod55g_text_pairs') == base+length-1024, 'render text table'
            assert symbols.get('ipod55g_row_blocks') == base+280, 'render row blocks'
            assert symbols.get('ipod55g_render_end') == base+length, 'render end'
        elif 'ipod55g_row_blocks' in symbols:
            length, offsets = 2572, [0, 624, 1008, 1436, 1996, 2228]
            digest = 'a6a042f417090bfcaf0266d4c592a3ec1736f22e1bdf5a4f061df67f61b572c6'
            assert symbols['ipod55g_row_blocks'] == base+172, 'render row blocks'
            assert symbols.get('ipod55g_render_end') == base+length, 'render end'
        elif 'ipod55g_copy_shifted' in symbols:
            length, offsets = 2408, [0, 460, 844, 1272, 1832, 2064]
            digest = 'a65ed6b4b5459b83c9e48a583ee88e372cda2018c9e67f416d0e6b812b1632a5'
            assert symbols.get('ipod55g_render_end') == base+length, 'render end'
        elif 'ipod55g_blend_bitmap' in symbols:
            length, offsets = 1268, [0, 460, 844]
            digest = '52b5abb6704eb0a36dac595b13bae0fc37e5660d8d1e8d5bcf0d3cedec1f92e5'
            assert symbols.get('ipod55g_render_end') == base+length, 'render end'
        else:
            length, offsets = 548, [0, 240]
            digest = 'af9a522e85a1009533e36bc9819a099da8d457422bf83294dd37a6ec2dd129cc'
        assert TEXT <= base and base+length <= symbols['__extension_end'], 'render bounds'
        assert [symbols.get(name) for _, name, _ in raster] == [base+i for i in offsets], 'render entries'
        assert hashlib.sha256(image[base:base+length]).hexdigest() == digest, 'render ARM bytes'
        for at, value in ((0x11e0cc, 0xe1a00004), (0x11e0d4, 0xe8bd807c),
                          (0x21f0d8, 0xebffffc8), (0x21f0dc, 0xe8bd8038)):
            assert word(image, at) == value, f'render color contract {at:#x}'
            expected[at] = value
        branches += raster
    if any(name in symbols for name in ('ipod55g_listener_next', 'ipod55g_fill', 'ipod55g_ui_end')):
        base = symbols['ipod55g_render_end']
        assert symbols.get('ipod55g_listener_next') == base, 'render listener placement'
        if 'ipod55g_listener_start' in symbols:
            fill, length = 156, 412
            digest = '9152d92dacf141ce08eb08bccb55b4a9dca56e2fb32c32fe962c65abf36cad39'
            assert symbols['ipod55g_listener_start'] == base+368, 'render listener start'
            branches += ((0x14a2f8, 'ipod55g_listener_start', 0xeb),)
        else:
            fill, length = 124, 336
            digest = '714be5c056bb721b989ed12c4ca96b0c6264e1f84002c6ea24bb376733b680f7'
        assert symbols.get('ipod55g_fill') == base+fill, 'render fill placement'
        assert symbols.get('ipod55g_ui_end') == base+length <= symbols['__extension_end'], 'render UI end'
        assert hashlib.sha256(image[base:base+length]).hexdigest() == digest, 'render UI ARM bytes'
        branches += ((0x14a378, 'ipod55g_listener_next', 0xeb), (0x121200, 'ipod55g_fill', 0xea))
    if any(name.startswith('ipod55g_queue_') for name in symbols):
        base = symbols['ipod55g_ui_end']
        assert symbols.get('ipod55g_queue_entry') == base, 'queue entry placement'
        assert symbols.get('ipod55g_queue_append') == base+108, 'queue append placement'
        assert symbols.get('ipod55g_queue_notify') == base+136, 'queue notify placement'
        assert symbols.get('ipod55g_queue_end') == base+432 <= symbols['__extension_end'], 'queue end'
        assert hashlib.sha256(image[base:base+432]).hexdigest() == (
            '12dfb6a3ca317f0e308a0744931b9598be1f26ddd507d6c52f464b8ce39f8439'
        ), 'queue ARM bytes'
        branches += ((0x938d8, 'ipod55g_queue_entry', 0xeb),
                     (0x939d8, 'ipod55g_songs_append' if 'ipod55g_songs_append' in symbols
                      else 'ipod55g_queue_append', 0xeb),
                     (0x105054, 'ipod55g_clone_event' if 'ipod55g_track_event' in symbols
                      else 'ipod55g_queue_notify', 0xeb))
    if 'ipod55g_list_event' in symbols or 'ipod55g_list_event_end' in symbols:
        base = symbols['ipod55g_queue_end']
        assert symbols.get('ipod55g_list_event') == base, 'list event placement'
        assert symbols.get('ipod55g_list_event_end') == base+72 <= symbols['__extension_end'], 'list event end'
        assert hashlib.sha256(image[base:base+72]).hexdigest() == (
            'f1498a5df69aa96b25b3902ea8b41cc9712e566403352c2f91523b8fdae80150'
        ), 'list event ARM bytes'
        # The branch and original entry are checked with the disc hooks.
    if any(name in symbols for name in ('ipod55g_pair_sort', 'ipod55g_clear_slot',
                                        'ipod55g_cached_match', 'ipod55g_start_end')):
        base = symbols['ipod55g_list_event_end']
        assert symbols.get('ipod55g_pair_sort') == base, 'song start sort placement'
        assert symbols.get('ipod55g_clear_slot') == base+684, 'song start clear placement'
        assert symbols.get('ipod55g_cached_match') == base+744, 'song start match placement'
        assert symbols.get('ipod55g_start_end') == base+796 <= symbols['__extension_end'], 'song start end'
        assert hashlib.sha256(image[base:base+796]).hexdigest() == (
            'ba576ce3c214645be086cbbab9b9d4e4f966757271772c27aed8da217ed52b94'
            if 'ipod55g_album_miss' in symbols else
            'bbe098e205c833e879b8e89a0c3ee9f31ebe947a3766f1dc880c2cd59f729471'
        ), 'song start ARM bytes'
        branches += ((0xff2dc, 'ipod55g_pair_sort', 0x8b),
                     (0xa8f84, 'ipod55g_clear_slot', 0xeb),
                     (0x93994, 'ipod55g_cached_match', 0xeb))
    if 'ipod55g_slide_repaint' in symbols or 'ipod55g_slide_repaint_end' in symbols:
        base = symbols['ipod55g_start_end']
        assert symbols.get('ipod55g_slide_repaint') == base, 'slide repaint placement'
        assert symbols.get('ipod55g_slide_repaint_end') == base+440 <= symbols['__extension_end'], 'slide repaint end'
        assert hashlib.sha256(image[base:base+440]).hexdigest() == (
            'd143f13798609c5d9328ca4f283a3b5e7330c6caa2571238038b07e416c1ae8b'
        ), 'slide repaint ARM bytes'
        branches += ((0x202f80, 'ipod55g_slide_repaint', 0xeb),)
    if 'ipod55g_song_slot' in symbols:
        base = symbols['ipod55g_slide_repaint_end']
        for name, offset in (('song_slot', 0), ('song_tail', 156), ('dispatch_cell', 300),
                             ('album_miss', 432), ('song_open_end', 632)):
            assert symbols.get('ipod55g_'+name) == base+offset <= symbols['__extension_end'], 'song opening placement'
        assert hashlib.sha256(image[base:base+632]).hexdigest() == (
            '5bce47af4beca2432aba9ed49a26b965c6cfec7b2acd5d3e9ecc5860f66065db'
        ), 'song opening ARM bytes'
        branches += ((0xd1dfc, 'ipod55g_song_slot', 0xeb),
                     (0x104fcc, 'ipod55g_song_tail', 0xeb),
                     (0x14a370, 'ipod55g_dispatch_cell', 0xea))
    if 'ipod55g_songs_append' in symbols:
        base = symbols['ipod55g_song_open_end']
        for name, offset in (('songs_append', 0), ('song_rank', 148), ('song_run', 172), ('forward_rank', 1968)):
            assert symbols.get('ipod55g_'+name) == base+offset, 'queue Songs placement'
        assert base+2248 <= symbols['__extension_end'], 'queue Songs end'
        assert hashlib.sha256(image[base:base+2248]).hexdigest() == (
            'e0bc2a0046f17ab2b32aa754a95b0c50ae7d88cd9ae9b50eee5dcb61a0f7c881' if 'ipod55g_slide_begin' in symbols else
            '122df7e017e0edfd10160e7c0e729b08a2763ccd0b42764b69daff1b1d64c5fb'
            if 'ipod55g_track_event' in symbols else
            '00e80ec7acd67d86ccb937126eeea20d37bc1b98dd3025f0ead51f6ea7468420'
        ), 'queue Songs ARM bytes'
        branches += ((0x196218, 'ipod55g_song_rank', 0xeb),)
    if 'ipod55g_sorted_ids' in symbols:
        base = symbols['ipod55g_song_open_end']+2248
        assert symbols['ipod55g_sorted_ids'] == base, 'queue ID check placement'
        assert base+116 == symbols.get('ipod55g_sorted_ids_end') <= symbols['__extension_end'], 'queue ID check end'
        assert hashlib.sha256(image[base:base+116]).hexdigest() == (
            'f28aca11e48c5a283b0d5753e2797e734e86f36f2ce2a9d5e989d02ea4762fcd'
        ), 'queue ID check ARM bytes'
        branches += ((0xddffc, 'ipod55g_sorted_ids', 0xeb),)
    if 'ipod55g_refresh_dispatch' in symbols:
        base = symbols['ipod55g_sorted_ids_end']
        for name, offset in (('dispatch', 0), ('select', 112), ('same', 176), ('end', 544)):
            assert symbols.get('ipod55g_refresh_'+name) == base+offset, 'Music refresh placement'
        assert hashlib.sha256(image[base:base+544]).hexdigest() == (
            'd36e403f9adc0aa284cbc867426e2fa867d42485548c04f83c792f95be94bfba'
        ), 'Music refresh ARM bytes'
        state = symbols['ipod55g_refresh_state']-0x10000000
        assert state == 0x741ce0 and state+60 == symbols.get('usb_before_stop', symbols['__extension_end']), 'Music refresh state'
        assert image[state:state+60] == bytes(60), 'Music refresh initial state'
        branches += ((0x15174c, 'ipod55g_refresh_dispatch', 0xea),
                     (0x1ebe88, 'ipod55g_refresh_select', 0xeb),
                     (0x1ea760, 'ipod55g_refresh_same', 0x0a))
    if 'usb_before_stop' in symbols:
        if 'usb_return_art' in symbols:
            site, callback, state = 0x1ed32c, 'usb_return_art', 0x742efc
            usb_hash = ('e6a0e6860f07e6f7b022c7a42fdac440bbd7bd391c04b3876c3ba997526ad8ed'
                        if 'ipod55g_slide_begin' in symbols else
                        'b858e7be3b0b1accd4273e9c098a1e1fbe916521c68bf3db88a4ce69f49dd864')
        else:
            site, callback, state = 0x1ed324, 'usb_return', 0x742eb4
            usb_hash = 'e8fb155b9c1fe4093c91154af90da2920b7aed8a23f623527c21119f50f285d2'
        for name, address in (('usb_before_stop', 0x741d1c), ('usb_disk', 0x7424a8),
                              ('usb_imported', 0x7424d0), (callback, 0x7424f4)):
            assert symbols.get(name) == address, 'USB resume placement'
        assert hashlib.sha256(image[0x741d1c:state]).hexdigest() == usb_hash, 'USB resume ARM bytes'
        assert symbols.get('ipod55g_track_event', symbols['__extension_end']) == state+0x44018, 'USB resume extent'
        assert image[state:state+0x44018] == bytes(0x44018), 'USB resume initial state'
        branches += ((0x1eda18, 'usb_before_stop', 0xeb), (0x1ec30c, 'usb_disk', 0x1b),
                     (0xb4c44, 'usb_imported', 0xeb), (site, callback, 0xeb))
    if 'ipod55g_track_event' in symbols:
        base = 0x786f14
        assert symbols['ipod55g_track_event'] == base, 'queue listener start'
        assert symbols.get('ipod55g_clone_event') == base+428, 'queue listener clone'
        assert symbols.get('ipod55g_slide_owner', symbols['__extension_end']) == base+904, 'queue listener end'
        assert hashlib.sha256(image[base:base+904]).hexdigest() == (
            'c0989a21c5bfd7aaf4856a0fd0b9a379ae724a7be54473df16199bc0f7d50a1d'
        ), 'queue listener ARM bytes'
        branches += ((0xa83e0, 'ipod55g_track_event', 0xeb),)
    if 'ipod55g_slide_begin' in symbols:
        base, size = 0x78729c, 2020
        for name, offset in (('slide_owner', 0), ('slide_running', 80), ('slide_safe', 120), ('slide_lower', 656),
                             ('slide_update', 704), ('slide_ring', 856), ('slide_flush', 996), ('slide_wake', 1204),
                             ('slide_begin', 1224), ('slide_end', 1300), ('slide_stopped', 1348), ('slide_music', 1388),
                             ('slide_idle', 1572), ('display_mutex', 1852), ('slide_start', 1920), ('slide_stop', 1936),
                             ('slide_clear', 1956), ('slide_dispatch', 1972), ('slide_bell', 2016), ('slide_priority_end', 2020)):
            assert symbols.get('ipod55g_'+name) == base+offset, 'slide loan placement'
        assert hashlib.sha256(image[base:base+size]).hexdigest() == (
            '0888c17f3e15368d4e6117df4df0c1f2ce68ae3ace2caa79fa402179c5e7b4a7'
        ), 'slide loan ARM bytes'
        assert symbols['ipod55g_slide_state'] == 0x10000000+base+size, 'slide loan state'
        assert symbols['__extension_end'] == base+size+48, 'slide loan extent'
        assert image[base+size:base+size+48] == bytes(48), 'slide loan initial state'
        assert word(image, symbols['ipod55g_slide_bell']) == symbols['ipod55g_slide_wake'], 'slide loan wakeup'
        # The main CPU decoder tasks start at Apple's priority. The loan never changes it.
        for at in (0x25db50, 0x25e398):
            assert image[at:at+8] == bytes.fromhex('0700a0e3080084e5'), 'decoder priority'
        # r47's hook stays in place behind the per-message check.
        branches = tuple(row for row in branches if row[0] != 0x15174c)
        branches += ((0x15174c, 'ipod55g_slide_dispatch', 0xea),
                     (0x202cec, 'ipod55g_slide_start', 0x1b), (0x202100, 'ipod55g_slide_stop', 0xea),
                     (0x202180, 'ipod55g_slide_clear', 0xeb), (0x203108, 'ipod55g_slide_clear', 0xeb),
                     (0x1eebcc, 'ipod55g_slide_music', 0xeb), (0x1651b8, 'ipod55g_display_mutex', 0xeb))
    for at, name, opcode in branches:
        value = word(image, at)
        delta = value & 0xffffff
        if delta & 0x800000: delta -= 0x1000000
        assert value >> 24 == opcode and at+8+delta*4 == symbols[name], f'branch {at:#x}'
        expected[at] = value
    discs = audit_disc_contract(image, stock.osos, symbols, expected)
    for i in range(8):
        at = ROOT+12+16*i
        tag = stock.osos[at:at+4][::-1].decode()
        if tag in ('View', 'Menu', 'Str ', 'TCmd'):
            count = word(image, at+4)
            directory = ROOT+word(image, at+12)
            assert count > 0 and directory % 4 == 0 and \
                ROOT+140 <= directory < directory+12*count <= end-4, 'resource directory bounds'
            # Native lookup 0x17ff94 binary-searches unsigned IDs in the
            # sparse Menu/Str/View tables. Check the raw records before the
            # dictionary parser can hide their order. TCmd has one record;
            # untouched BMap keeps its pinned stock duplicate-ID behavior.
            keys = [word(image, directory+12*j) for j in range(count)]
            assert all(a < b for a, b in zip(keys, keys[1:])), 'resource directory key order'
            expected[at+4] = count
            expected[at+12] = word(image, at+12)
    old, new = resources(stock.osos), resources(image)
    about = audit_about_version(stock.osos, image)
    compare = bytearray(stock.osos[:TEXT])
    for at, value in expected.items(): struct.pack_into('<I', compare, at, value)
    assert image[:TEXT] == compare, 'unexpected original code/data/resource edit'
    with elf_path.open('rb') as stream:
        elf = ELFFile(stream)
        for section in elf.iter_sections():
            if not section['sh_flags'] & 2 or not section['sh_size']: continue
            offset = section['sh_addr'] - (0x10000000 if section['sh_flags'] & 1 else 0)
            length = section['sh_size']
            assert TEXT <= offset < offset+length <= symbols['__extension_end'] < end, 'ELF bounds'
            data = bytes(length) if section['sh_type'] == 'SHT_NOBITS' else section.data()
            assert image[offset:offset+length] == data, 'ELF bytes/zero state'
    changed = {'View': {0x5e15}, 'Menu': {0x6016, 0x5f75, 0x5e1e, 0x6018}, 'TCmd': {0x2380}}
    recent='recent_count' in symbols
    if recent:
        changed['Menu'].add(0x5f78)
        at,n=old['Menu'][0x5f78]
        original=stock.osos[at:at+n]
        at,n=new['Menu'][0x5f78]
        menu=image[at:at+n]
        assert word(menu,0)==word(original,0)+1 and menu[44:]==original[4:], 'stock Music rows'
        assert (word(menu,8),word(menu,16),word(menu,28),word(menu,36))==(
            0x20,5107*4+2,0x7130,0x7130), 'Recently Added first'
    if endings:
        changed['Menu'].add(0xffffff04)
        at, size = old['Menu'][0xffffff04]
        original = stock.osos[at:at+size]
        at, size = new['Menu'][0xffffff04]
        picker = image[at:at+size]
        choices = [(0x7118, 5105, b'End of Track\0'), (0x7119, 5106, b'End of Album\0')]
        if 0x711a in new['Str ']:
            choices.insert(1, (0x711a, 5118, b'End of Disc\0'))
        assert word(picker,0)==6+len(choices) and size==244+40*len(choices) and picker[4:244]==original[4:], 'Sleep Timer stock choices'
        for i, (key, atom, label) in enumerate(choices):
            at, size = new['Str '][key]
            assert image[at:at+size]==label, 'Sleep Timer caption'
            expected_row = struct.pack('<10I',36,0x22,0x3eb2,atom*4+2,0,0,key,0x60000000|key,key,0)
            assert picker[244+40*i:284+40*i]==expected_row, 'Sleep Timer choice'
    if about is not None: changed['View'].add(0x5fdc)
    for tag, rows in old.items():
        assert rows.keys() <= new[tag].keys(), 'deleted resource'
        for key, (at, length) in rows.items():
            if key in changed.get(tag, set()): continue
            new_at, new_length = new[tag][key]
            assert stock.osos[at:at+length] == image[new_at:new_at+new_length], f'resource {tag}/{key:#x}'
        for key in new[tag].keys()-rows.keys():
            assert (tag in ('View', 'Menu', 'Str ') and 0x7100 <= key <= 0x7140 or
                    tag == 'Str ' and key == 0x7141 and about is not None), 'unexpected resource addition'
    before, after = script_functions(stock.osos), script_functions(image)
    assert before.keys() <= after.keys(), 'deleted script'
    assert (0x7130 in new['View'])==recent and (5107 in after)==recent, 'Recently Added revision'
    if recent:
        assert {5108,5109,5110,5117} <= after.keys(), 'Recently Added scripts'
    if endings:
        assert {5105,5106} <= after.keys(), 'Sleep Timer scripts'
        assert (5118 in after) == (0x711a in new['Str ']), 'End of Disc script'
        for atom in (5101,5104):
            assert bytes.fromhex('3b0fb4395800805871103a0002') in after[atom], 'Playing Next plain title'
    changed_scripts = {3996, 4239, 4244}
    if queue:
        changed_scripts.add(3970)
        # Two unmodified stock vetoes, then check Home before falling through.
        hold = before[3970]
        extra = bytes.fromhex('3b139235008a393a00003b0fa21207000d3b1077393a0000024305')
        body = hold[10:40]+extra+hold[40:-2]
        body += bytes(len(body)%2)
        assert after[3970] == struct.pack('<5H',3970,1,0,6,len(body))+body+b'\0\0', 'Home hold'
        assert {5101,5102,5103,5104} <= after.keys(), 'Playing Next scripts'
        for key in (0x7102,0x7109):
            at, size = new['Menu'][key]
            assert word(image,at)==7 and word(image,at+16)==5101*4+2, 'Playing Next first'
            assert word(image,at+24)==0x7110, 'Playing Next caption'
    for atom, data in before.items():
        if atom not in changed_scripts: assert after[atom] == data, f'changed stock script {atom}'
    assert all(5093 <= atom <= 5120 for atom in after.keys()-before.keys()), 'new script IDs'
    # The interpreter's original global declarations and constants must not move
    # ordinal. They follow the indexed function records as an opaque footer.
    def footer(data):
        at, length = resources(data)['TCmd'][0x2380]; b = data[at:at+length]
        h = 8+4*struct.unpack_from('<H', b, 6)[0]
        count, explicit = struct.unpack_from('<HH', b, h)
        directory = (h+4+2*explicit+3)&~3
        return b[directory+4*(count+1)+word(b, directory+4*count):]
    assert footer(stock.osos) == footer(image), 'VM global footer'
    resolver = audit_script_globals(image, symbols)
    playlist = audit_playlist_cache(image, symbols)
    handover_hold = audit_handover_hold(image, symbols)
    read_ahead = audit_read_ahead_skip(image, symbols)
    return {'original_words_allowed': len(expected), 'loaded_bytes': end,
            'native_heap_base_unchanged': word(image, 0xdf0) == 0x10800000,
            'stock_scripts_preserved': len(before)-len(changed_scripts), 'new_scripts': len(after)-len(before),
            'script_global_resolver': resolver, 'playlist_cache_invalidation': playlist,
            'disk_hold': handover_hold, 'read_ahead_skip': read_ahead,
            'clicker': {'modes': ['On', 'Off', 'Speaker', 'Headphones'],
                        'stored_flags': [3, 0, 1, 2], 'stock_audio_preserved': True},
            'album_disc_headings': discs, 'about_version': about}


def verify(candidate, stock_path):
    artifacts = candidate.with_suffix('.artifacts')
    manifest = json.loads((artifacts/'build.json').read_text())
    symbols = json.loads((artifacts/'extension-symbols.json').read_text())
    stock = load_stock(stock_path)
    data = candidate.read_bytes()
    assert hashlib.sha256(data).hexdigest() == manifest['archive_sha256'], 'archive digest'
    with ZipFile(BytesIO(data)) as archive:
        assert archive.namelist() == [MEMBER, 'manifest.plist'] and archive.testzip() is None
        assert archive.read('manifest.plist') == stock.manifest, 'updater manifest'
        firmware = archive.read(MEMBER)
    assert hashlib.sha256(firmware).hexdigest() == manifest['firmware_sha256'], 'firmware digest'
    osos = firmware[0x5000:0x5000+word(firmware, 0x4210)]
    assert hashlib.sha256(osos).hexdigest() == manifest['osos_sha256'], 'OSOS digest'
    for name, digest in manifest['source_sha256'].items():
        assert hashlib.sha256((artifacts/'source'/name).read_bytes()).hexdigest() == digest, f'frozen source {name}'
    result = audit(stock, firmware, artifacts/'extension.elf', symbols)
    declared = manifest.get('enhanced_revision')
    about = audit_about_version(stock.osos, osos, required='enhanced_revision' in manifest,
                                revision=declared if type(declared) is int else None)
    if about is not None:
        assert type(manifest.get('enhanced_revision')) is int and manifest['enhanced_revision'] == about['revision'], 'About revision manifest'
        assert manifest.get('about_version') == about['text'], 'About text manifest'
    else:
        assert 'about_version' not in manifest, 'About text without revision'
    assert ('ipod55g_playlist_scan' in symbols) == (about is not None and about['revision'] >= 20), 'playlist scan revision'
    assert ('ipod55g_handover_hold_hook' in symbols) == (about is not None and about['revision'] >= 22), 'disk hold revision'
    assert ('ipod55g_read_ahead_request_hook' in symbols) == (about is not None and about['revision'] >= 23), 'read-ahead skip revision'
    assert ('ipod55g_handover_held' in symbols) == (about is not None and about['revision'] in (22, 23)), 'disk hold vote revision'
    assert ('ipod55g_reuse_gate_hook' in symbols) == (about is not None and about['revision'] >= 25), 'start gate revision'
    guarded = about is not None and about['revision'] >= 26
    assert ('ipod55g_actions_target' in symbols) == guarded, 'Actions target revision'
    assert ('actions_property' in symbols) == (guarded and about['revision'] >= 27), 'Playing Next revision'
    assert ('sleep_tick' in symbols) == (guarded and about['revision'] >= 28), 'Sleep Timer revision'
    assert ('sleep_indicator' in symbols) == (guarded and about['revision'] >= 29), 'Sleep indicator revision'
    assert ('album_scan_hook' in symbols) == (guarded and about['revision'] >= 30), 'Album scan revision'
    assert ('recent_count' in symbols) == (guarded and about['revision'] >= 31), 'Recently Added revision'
    if 'recent_count' in symbols:
        extension = osos[TEXT:symbols['__extension_end']]
        labels = (b'Track\0', b'Album\0') if about['revision'] >= 32 else (b'Trk\0', b'Alb\0')
        assert all(label in extension for label in labels), 'Sleep label revision'
        assert (0x711a in resources(osos)['Str ']) == (about['revision'] >= 33), 'End of Disc revision'
    assert ('ipod55g_copy_rect' in symbols) == (guarded and about['revision'] >= 34), 'render revision'
    assert ('ipod55g_blend_bitmap' in symbols) == (guarded and about['revision'] >= 35), 'bitmap revision'
    assert ('ipod55g_copy_shifted' in symbols) == (guarded and about['revision'] >= 36), 'artwork revision'
    assert ('ipod55g_listener_next' in symbols) == (guarded and about['revision'] >= 37), 'UI revision'
    assert ('ipod55g_queue_entry' in symbols) == (guarded and about['revision'] >= 38), 'queue revision'
    assert ('ipod55g_list_event' in symbols) == (guarded and about['revision'] >= 39), 'list handler revision'
    assert ('ipod55g_pair_sort' in symbols) == (guarded and about['revision'] >= 40), 'song start revision'
    assert ('ipod55g_slide_repaint' in symbols) == (guarded and about['revision'] >= 41), 'slide repaint revision'
    assert ('ipod55g_row_blocks' in symbols) == (guarded and about['revision'] >= 41), 'render row blocks revision'
    for name in ('ipod55g_single_column', 'discs_fast_active_event'):
        assert (name in symbols) == (guarded and about['revision'] >= 42), 'render and list revision'
    for name in ('ipod55g_black_text', 'ipod55g_text_pairs', 'ipod55g_listener_start'):
        assert (name in symbols) == (guarded and about['revision'] >= 43), 'text and listener revision'
    for name in ('wide_scan', 'song_slot', 'song_tail', 'dispatch_cell', 'album_miss', 'song_open_end'):
        assert ('ipod55g_'+name in symbols) == (guarded and about['revision'] >= 44), 'song opening revision'
    for name in ('songs_append', 'song_rank', 'song_run', 'forward_rank'):
        assert ('ipod55g_'+name in symbols) == (guarded and about['revision'] >= 45), 'Songs revision'
    for name in ('ipod55g_sorted_ids', 'ipod55g_sorted_ids_end'):
        assert (name in symbols) == (guarded and about['revision'] >= 46), 'sorted ID revision'
    for name in ('dispatch', 'select', 'same', 'end', 'state'):
        assert ('ipod55g_refresh_'+name in symbols) == (guarded and about['revision'] >= 47), 'Music refresh revision'
    for name in ('usb_before_stop', 'usb_disk', 'usb_imported'):
        assert (name in symbols) == (guarded and about['revision'] >= 48), 'USB resume revision'
    assert ('usb_return' in symbols) == (guarded and about['revision'] == 48), 'USB artwork revision'
    assert ('usb_return_art' in symbols) == (guarded and about['revision'] >= 49), 'USB artwork revision'
    for name in ('ipod55g_track_event', 'ipod55g_clone_event'):
        assert (name in symbols) == (guarded and about['revision'] >= 50), 'queue listener revision'
    for name in ('owner', 'running', 'safe', 'lower', 'update', 'ring', 'flush', 'wake', 'begin', 'end', 'stopped',
                 'music', 'idle', 'start', 'stop', 'clear', 'dispatch', 'bell', 'state'):
        assert ('ipod55g_slide_'+name in symbols) == (guarded and about['revision'] >= 51), 'slide loan revision'
    if 'discs_fast_active_event' in symbols:
        gate = symbols['discs_fast_event']
        assert osos[gate:gate+36] == bytes.fromhex(
            'bc21d0e1 10309fe5 030052e1 ff20d005 40005203 64ffff0a 00f09fe5 81630000 04b72300'
        ), 'list gesture dispatch'
        assert symbols['discs_fast_active_event'] == gate-0x254, 'list gesture entry'
    if guarded:
        target = symbols['ipod55g_actions_target'] - 0x10000000
        assert TEXT <= target and target % 4 == 0 and target+24 <= symbols['__extension_end'], 'Actions target bounds'
        assert osos[target:target+24] == bytes(24), 'Actions target startup'
    # r26 through r30 retain the pinned r25 audio forms.
    audio_revision = 25 if guarded else declared
    hold = result.get('disk_hold')
    assert hold is None or hold['form_revision'] in (None, audio_revision), 'disk hold form revision'
    skip = result.get('read_ahead_skip')
    assert skip is None or skip['form_revision'] == audio_revision, 'read-ahead skip form revision'
    result['about_version'] = about
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--stock', type=Path, default=Path('iPod_25.1.3.ipsw'))
    args = parser.parse_args()
    print(json.dumps(verify(args.candidate, args.stock), indent=2))
