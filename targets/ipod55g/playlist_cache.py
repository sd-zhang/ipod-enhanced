"""Guarded native playlist sort-index invalidation optimization for 5.5G 1.3."""
import hashlib
import struct
from pomodoro_patch import branch


def apply(image, symbols):
    # Check the complete original loop and leaf, including all four special
    # cache fields. A firmware/layout change requires independent retracing.
    for start, end, digest in (
        (0x1137c4, 0x1137f4, '9e71ead7f9464acbc5f5690098110a3b96748ab58c68190dc937989dfc42603e'),
        (0x110208, 0x110308, 'b238312f68a5631595f03deaac1a09736dc399c658f5b0332e9e1f6b9704c8c8'),
    ):
        if hashlib.sha256(image[start:end]).hexdigest() != digest:
            raise ValueError('changed native playlist cache contract')
    # r20: the native entry reaches the empty-cache scan, which falls back to
    # the r9 helper whenever any owned word is set.
    for name, size in (('ipod55g_playlist_invalidate', 644), ('ipod55g_playlist_scan', 1192)):
        target = symbols[name]
        if target < 0x7358c0 or target & 3 or target+size > len(image):
            raise ValueError('invalid playlist cache helper placement')
    struct.pack_into('<I', image, 0x1137c4, branch(0x1137c4, symbols['ipod55g_playlist_scan']))
    return [0x1137c4]
