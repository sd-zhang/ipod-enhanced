"""r23: read-ahead that skips embedded cover art in metadata-first MP4 files; r25: also in ID3v2 tags."""
import hashlib
import struct

from handover_hold import link

# site: (original bl, hook symbol)
SITES = {0x1154fc: (0xebff9bfe, 'ipod55g_read_ahead_request_hook'),     # bl 0xfc4fc, the prefix request in 0x1153d4
         0xb08fc: (0xebffa4d4, 'ipod55g_read_ahead_window_hook')}       # bl 0x99c54 in 0xb08d4
# Native routines changed at one call each, called, or whose behavior the
# two-range layout relies on: request, slide, range request, nth range,
# range removal, pool free bytes, ordered insert, block allocation,
# containment, and the file close/tell/open/read/seek wrappers. r25 adds what
# the kept head and the ID3 rule rely on: the cache read, first-node and
# containing-node lookups, the slide's detach helper, entry teardown, the
# loader's pending test, the keep-region control and its request wrapper, the
# MP4 parser that issues it, the MP3 header routine, the MP3 decoder's open
# and the header dispatch; and 0x87cec, the one caller that loads a new entry,
# whose arguments decide what r5 holds at the prefix request, and the reclaim
# 0x112a5c with its caller 0x9aae8, which can alter a head while it is still a range.
CONTRACT = ((0x1153d4, 0x11550c), (0xb08d4, 0xb0bd8), (0xfc4fc, 0xfc644), (0x99c54, 0x99ca4), (0x95f50, 0x95f8c),
            (0x9c1ec, 0x9c224), (0xa29cc, 0xa2a28), (0xa8d38, 0xa8dc4), (0x904a8, 0x904d4), (0xa4400, 0xa458c),
            (0x87cec, 0x87e84), (0x112a5c, 0x112c9c), (0x9aae8, 0x9ac30),
            (0x2038b0, 0x203c40), (0x99bc4, 0x99c54), (0xfd188, 0xfd294), (0x10a4c4, 0x10a514), (0x10e904, 0x10e994),
            (0x20371c, 0x20378c), (0xa8c9c, 0xa8ce0), (0x22a054, 0x22a144), (0x2778f0, 0x278018), (0x1279a4, 0x128184),
            (0xd0664, 0xd075c))
DIGESTS = (
    'c0fd9f4cd73fc43b83816cd8b2381743f459bfa8f78d8fa39ee8342eed0bb972',
    'fabdff8135e4553e25a77a3656f728f46bdfdd93ec2da7501b57631eb8a6f872',
    'bdd6b40c81753117eb255cdfa3aeae9d380ee309d6bd8357f87a242424417c51',
    '2df5c200a64d1cdcb2ff7d113b4700ed8a6a894c9bd0c149b3660dc5571ea52f',
    'a2323718d38afa602dcc8285eb39c363fb417acc11de20897a91566e6131c351',
    '90936998d1d10dc65daad503751b635261cb3306206e06b7a4c55ff201aa71cf',
    'b0339cecf9c39c0f5c12acce9d38e6153a042619e9d9e7e08090ea94d8c3823c',
    'af03a01701f92cfaf42a7f5298b46f3c74cad735a36bb7c487bd51c6a9f3e16b',
    '81133a07da799673a4ff2d8778006f4c1fe6007aa328e982a7c3cd156818b802',
    '876f56ed6cc6ad150b08ff84e93a173a01b6175de3f71dbbbcca5aa85c41a780',
    '83f5ed8ba5ba351c5510d0b2a8c42750d084ce477a2d0c8bb5ffa169a7a04d55',
    '7a11c1add2cbf7684a47b3d88190420433df207a3f0e6903de4e8f44d0b72d6a',
    'c4fbc6451d4a9940ce1641bea836e82f06e925c689224706fabb1fdcd628295e',
    '5e9c6ac00a4bfed27e4d83666b8a24e845c96430583905ecba602f21281664bc',
    'e3352b7dbc2498f5b9cf89ee32425dc3b5abfd2af3e4f83c5e1c3203be3cdd4e',
    'cfd2cd9f6d7bfecbd11a16d2311bb8ac9e6c188a91bdebcac9375db4f6ff89fd',
    '73c35c5c87fd1052408dfdc0acb2bf2cf066882ad663067bdc2a184cad54b8cc',
    'b1168b721ecc15d62d33852e02e62eda221b0b66a6d734a1ff74af0de231e34b',
    '421b502ed7b1c660461f273d90cb4e2af24d2b1ed9e0650cfef6be47bd9eef68',
    '578101a5e1b7c83f5921ef4090f6e7e0d1f4910ba5b1ae4a1751b1ceabd582ce',
    'd64dc78c1918dc231969ee125aca793e3a73b9fab60fa2220a8304650c8da9e8',
    '6064739b3de9490489df060b6e2d66ce3c752882a34a3cf6e801f6c3107ce94e',
    'd48241dabde941e9c01fd9a54f88794c99de8a168bd57141e8f5b9f9e8acbb74',
    '24452de49b18e0f5e00312a31d01363da27813b75503e5c4cd157b775835d843')


def apply(image, symbols):
    for (start, end), digest in zip(CONTRACT, DIGESTS):
        if hashlib.sha256(image[start:end]).hexdigest() != digest:
            raise ValueError('changed native read-ahead contract')
    for site, (original, name) in SITES.items():
        if struct.unpack_from('<I', image, site)[0] != original:
            raise ValueError(f'unexpected native instruction at read-ahead site {site:#x}')
        target = symbols[name]
        if target < 0x7358c0 or target & 3 or target+4 > len(image):
            raise ValueError('invalid read-ahead hook placement')
    for site, (_, name) in SITES.items():
        struct.pack_into('<I', image, site, link(site, symbols[name]))
    return sorted(SITES)
