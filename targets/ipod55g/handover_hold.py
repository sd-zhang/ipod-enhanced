"""r22, r24, r25: hold disk power across a track's end when the next one's start is not cached."""
import hashlib
import struct

from pomodoro_patch import branch

SITE, ORIGINAL = 0xd1b40, 0xebfefd43            # bl 0x91054
GATE_SITE, GATE_ORIGINAL = 0x87bd0, 0xeb00481f  # bl 0x99c54 in the start gate 0x87b94
# Native routines called or relied on, whole: the read-ahead check, the entry
# lookup, the completeness test, the two power-client messages, the call that
# posts them to queue 0x14 and the task that receives them; for r25's
# cached-start test, the first-node and spanning-node lookups, the nth-node
# lookup and the containment test; and the start routine with its gate, which
# decides whether a cached entry is reused.
CONTRACT = ((0x91054, 0x91164), (0x99ca4, 0x99ce4), (0x904d4, 0x90564), (0x94d80, 0x94e08), (0x94e6c, 0x94ee8),
            (0xa6770, 0xa67b0), (0x284b0c, 0x284e4c), (0x99bc4, 0x99c54), (0x99c54, 0x99ca4), (0x904a8, 0x904d4),
            (0x87b94, 0x87c2c), (0x92750, 0x92838))
DIGESTS = (
    '94f97e71232e8d3eddb82fd52e447978c18bafd03dc2e3a61dff527e42ee4159',
    'bfa5eb5d9eea97bc50a70c79ca6baf470c6dfb84499caee77a7a779a7e89b019',
    '1294f6a8ddccf88830276e46d36dcc7269c1f78097d57aa9ccad271b147b6448',
    'cffa7310623c01d1ca3e4203b7e8ccdd633812cda3e41f51c1f5aed443e453b6',
    '2614e0ba326efcc6d74e627e9681604bc6ad0a3a14a5ccde55072086193e3a31',
    '50c6319fa283200196e6f65784714adfb9191387d3eda2de0470173190848250',
    '5bc35c1f77434b2513a26aef8b974b96b9079285d7395cbb0c0579ba26cb46ba',
    'e3352b7dbc2498f5b9cf89ee32425dc3b5abfd2af3e4f83c5e1c3203be3cdd4e',
    '2df5c200a64d1cdcb2ff7d113b4700ed8a6a894c9bd0c149b3660dc5571ea52f',
    '81133a07da799673a4ff2d8778006f4c1fe6007aa328e982a7c3cd156818b802',
    'a0997044889e83cfc27b01c4456b254de6d1b8aa1514b61e1de229c817428389',
    'e9e06622fa56cf9cbef8ddf0fe520216e51ae57f27e2a5f7665b3443b3c73224')


def link(site, target):
    return branch(site, target) | 0x01000000    # b -> bl


def apply(image, symbols):
    for (start, end), digest in zip(CONTRACT, DIGESTS):
        if hashlib.sha256(image[start:end]).hexdigest() != digest:
            raise ValueError('changed native disk-hold contract')
    if struct.unpack_from('<I', image, SITE)[0] != ORIGINAL:
        raise ValueError('unexpected native instruction at the disk-hold site')
    if struct.unpack_from('<I', image, GATE_SITE)[0] != GATE_ORIGINAL:
        raise ValueError('unexpected native instruction at the start-gate site')
    target, gate = symbols['ipod55g_handover_hold_hook'], symbols['ipod55g_reuse_gate_hook']
    if target < 0x7358c0 or target & 3 or target+40 > len(image):
        raise ValueError('invalid disk-hold placement')
    if gate < 0x7358c0 or gate & 3 or gate+4 > len(image):
        raise ValueError('invalid start-gate placement')
    struct.pack_into('<I', image, SITE, link(SITE, target))
    struct.pack_into('<I', image, GATE_SITE, link(GATE_SITE, gate))
    return [GATE_SITE, SITE]
