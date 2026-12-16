"""Guarded playlist invalidation and playback queue construction for 5.5G 1.3."""
import hashlib
import struct
from pomodoro_patch import branch

QUEUE_CALLS = ((0x938d8, 'ipod55g_queue_entry', 0),
               (0x939d8, 'ipod55g_queue_append', 108),
               (0x105054, 'ipod55g_queue_notify', 136))
START_CALLS = ((0xff2dc, 'ipod55g_pair_sort', 0),
               (0xa8f84, 'ipod55g_clear_slot', 684),
               (0x93994, 'ipod55g_cached_match', 744))


def apply(image, symbols):
    # Check the complete original loop and leaf, including all four special
    # cache fields. A firmware/layout change requires independent retracing.
    for start, end, digest in (
        (0x1137c4, 0x1137f4, '9e71ead7f9464acbc5f5690098110a3b96748ab58c68190dc937989dfc42603e'),
        (0x110208, 0x110308, 'b238312f68a5631595f03deaac1a09736dc399c658f5b0332e9e1f6b9704c8c8'),
        # Filtered copy, lookup, playlist validation and sort normalization.
        (0x9388c, 0x93a1c, 'bc5002ddbc254bd8f7428656aef1961210d4c8418da699b791a463eb4d2d63ad'),
        (0x9c838, 0x9c8e4, 'f6af80f3f14552eccf85584556a4119ddaae501b22bb9fe35b856af5fd04a93b'),
        (0xad56c, 0xad594, 'df8216c7ff000d61ccc54aec3055891fc7f0280c8840141cfe983edf607095ba'),
        (0xeae38, 0xeaf00, '9b6e3b6635b3aed4223331e5822811ed3e5cd84e6063755e634b3998fd22cb9c'),
        # Append, position check, native clone and event dispatch.
        (0x93504, 0x93558, 'ea7c4483cb73641383a70c54eaa55bac7e2b44c2c0275d5545338cdbb40ecfb5'),
        (0x10f49c, 0x10f4e4, 'cfefca3fe5a1b58fa133973dbdf804163724d5f6d7dbcd72b75cfc56c6b10359'),
        (0x104edc, 0x105064, '6cccf13ed7af7f711c34dd81c1b02963f59c117d7564a00cc6fbcfbe42d7cee4'),
        (0xb2bc4, 0xb2ce0, '42feb2cfbc60d5cf03ec8280ef62b1b6d96b53b695423a79476626ceafa9b13a'),
        (0xa0200, 0xa0254, 'e0728c2ca0e21a8231e035b7c9af3965fc079227c40cdf1c53f4474a4f98d970'),
        (0xe4984, 0xe49a4, '38a3dc3244c2f14a8b8d306c73cc6035f8c4dd279a9850cfed928b766e99987c'),
        (0xfc388, 0xfc3bc, '43e8345b7b63cdb33e02154aaaddd59edb55815b7ec6bff2535a619bdfe8664f'),
        (0xeaf00, 0xeaf28, 'd22fc918b0fa54cf64467d2da39dd55da17cddc85de8e514c63d890da1ed9bc4'),
        # Pool allocation and clear, query predicate, reverse index and comparator.
        (0xa8e8c, 0xa8f94, '9c26f5132e044621f91100d3b8001d313eaa25f1658791fba811e07052438cec'),
        (0xa7ed0, 0xa7f1c, 'ae230767c5b0c19e334ec585c927ddf71f6cc86d1955a6dd3a72fe27d7c9b90c'),
        (0x1142a8, 0x1145e8, 'efbbaef44fe3fbbcd15bc4387df20f32a75c845a606804ebd85af7753c53e860'),
        (0xff280, 0xff2ec, '72fe8ac107af1d3b94738b69d7e858f2523e43d53f3669a187e2cf62e975f99b'),
        (0xb65b0, 0xb65c0, 'e1bf65faf6020693875a44711e2c757b104285260a372f422a8c95857e3331cd'),
        (0xaddd8, 0xadfb8, '0bf8f0da827027cee1992d0912ac41d3bcbb35dece4b4f4a160673dcd304b14d'),
    ):
        if hashlib.sha256(image[start:end]).hexdigest() != digest:
            raise ValueError('changed native playlist cache contract')
    # r20: the native entry reaches the empty-cache scan, which falls back to
    # the r9 helper whenever any owned word is set.
    for name, size in (('ipod55g_playlist_invalidate', 644), ('ipod55g_playlist_scan', 1192)):
        target = symbols[name]
        if target < 0x7358c0 or target & 3 or target+size > len(image):
            raise ValueError('invalid playlist cache helper placement')
    start, end = symbols['ipod55g_ui_end'], symbols['ipod55g_queue_end']
    if end-start != 432 or not 0x7358c0 <= start < end <= symbols['__extension_end'] <= len(image):
        raise ValueError('invalid queue code range')
    edits = [(0x1137c4, branch(0x1137c4, symbols['ipod55g_playlist_scan']))]
    for at, name, offset in QUEUE_CALLS:
        target = symbols[name]
        if target & 3 or target != start+offset:
            raise ValueError('invalid queue helper placement')
        edits.append((at, branch(at, target, link=True)))
    base = symbols['ipod55g_list_event_end']
    if not end <= base < base+796 == symbols['ipod55g_start_end'] <= symbols['__extension_end']:
        raise ValueError('invalid song start code range')
    for at, name, offset in START_CALLS:
        target = symbols[name]
        if target & 3 or target != base+offset:
            raise ValueError('invalid song start helper placement')
        # Retain the native BLHI for the reverse index (count > 1).
        condition = image[at+3] & 0xf0
        call = branch(at, target, link=True) & 0x0fffffff
        edits.append((at, condition << 24 | call))
    for at, instruction in edits:
        struct.pack_into('<I', image, at, instruction)
    return [at for at, _ in edits]
