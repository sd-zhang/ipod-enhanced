"""Install only the four MusicUI calls for 25.1.3 USB queue restoration."""
import struct

from image import word
from layout import TEXT

CALLS = (
    (0x1eda18, 0xb4fac, 0xeb, 'usb_before_stop'),
    (0x1ec30c, 0xb4fe4, 0x1b, 'usb_disk'),  # Preserve BLNE on a live query.
    (0xb4c44, 0xa0450, 0xeb, 'usb_imported'),
    (0x1ed32c, 0x1bfb94, 0xeb, 'usb_return_art'),
)


def apply(image, symbols):
    edits = {}
    for site, original, opcode, name in CALLS:
        expected = opcode << 24 | ((original-site-8)//4 & 0xffffff)
        if word(image, site) != expected:
            raise ValueError(f'unexpected USB resume call at {site:#x}')
        target = symbols[name]
        if not TEXT <= target < symbols['__extension_end'] or target % 4:
            raise ValueError(f'bad USB resume target {name}')
        edits[site] = opcode << 24 | ((target-site-8)//4 & 0xffffff)
    for site, branch in edits.items():
        struct.pack_into('<I', image, site, branch)
