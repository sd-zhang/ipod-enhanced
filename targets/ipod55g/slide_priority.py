"""Run a moving slide level with 25.1.3 decoding while enough audio is ready."""
import hashlib
import struct

from image import word
from layout import TEXT

# site, original word, native target or None, opcode, replacement symbol
CALLS = (
    (0x202cec, 0x202ea8, 0x1b, 'ipod55g_slide_start'),    # Preserve BLNE.
    (0x1eebcc, 0x1eccdc, 0xeb, 'ipod55g_slide_music'),
    (0x1651b8, 0xbfdcc, 0xeb, 'ipod55g_display_mutex'),
)
# The stores that clear an active slide, in the stop and the destructor.
CLEARS = ((0x202180, 0xe5c450b0), (0x203108, 0xe5c400b0))
CONTRACTS = (
    # Slide stop after its entry, activation, start, clock and destructor.
    (0x202104, 0x2021cc, '5591b67f0338b12abacaa4f663594998033a735b83c0e0c269ef19ceb1ebb046'),
    (0x2028c0, 0x2028ec, 'ef3f2a98b653c06bbdc81848aa28a4e1604788777d5037671613bb54c27b5036'),
    (0x202c88, 0x202d04, '17a2f8fdd0e1ef801d303cf8062b2f1d37998f411ba9ca859d898f89655226c1'),
    (0x202ea8, 0x202ed0, 'd681e6a10d5dc7a019ae7964fd78e9fa4cbe3711c06fed1912d901ff4ec59a65'),
    (0x2030e4, 0x203128, '07a69808d6254f6332b3a6850c31ff2a15ed2f2b3d5f4b7d4bff0ef3461303a4'),
    # Interface task creation, entered at level 0x10.
    (0x16b0b0, 0x16b104, 'c486a39bfcb58efe789cb524a13ad12f4291671b776746a626db2882c75930e1'),
    # Level to kernel level, then kernel level to priority.
    (0xc6b90, 0xc6c50, '95de90bccb948f5f86b004cb00c7250e2a92fcdf605a1fb21c47b08cfe49d2ce'),
    (0x116e64, 0x116edc, 'e4fd6849f7d32bd772fb783f1ae06356cc21b6939dbe594fac5be79d97a4d978'),
    # Ascending ready list insertion.
    (0x27e808, 0x27e85c, 'd22504e8ac022187b1c7495c84b493fa8efd47a70ecd526e79cc8146179a8637'),
    # Mutex wait with inheritance, then release.
    (0x27f9f4, 0x27fae4, '0e757abcb156175650756b4507c88d7a171304074896fd4e993828acca859cdd'),
    (0x27fb38, 0x27fc58, '0f6d600a3a0c709692d9170f6703c96ecfc23066bce1461ad4db493d64756f6d'),
    # Mutex mode, priority change and the four wrappers.
    (0x27fc70, 0x27fc94, 'd050488a4e0bd8b152e74f0e6c6972d351f6e097372f9060d0ae84bbd9064745'),
    (0x280ee4, 0x280f18, '9b70a8361d55b52fdc9305b991a590a2868afc9ccdd2288a303f4da1cc24095d'),
    (0x267724, 0x267828, '17c89a3d7b80b438856acb69f9a94220f7fb1c0546b78123334c5fde55f36ea3'),
    (0xa6198, 0xa61b8, '49b8340ed1f19275ec637a946e9453f4ffb6638642994ad7253d6d86ccc718de'),
    (0xa61f8, 0xa622c, '0fb93a4a101b0adbe51c5554c8ff5ff9f43bf50d75aba343c5f9245521607bfd'),
    (0xa63b8, 0xa63e0, 'eb486dca7baf5032bf16c0814167a66f48a5820ba8ebfebea3b48b499047653c'),
    (0xa6420, 0xa6434, '8986259070e6a4108e4837b28523577968e0e5ff2a2794f10dd79e5d3a62f28f'),
    # Mutex creation, display lock owner and worker.
    (0xa0c00, 0xa0c38, 'b8d700b22800ab08fe1f2011dce8a6eb1fa382133b0886c8d316e32166b16105'),
    (0xbfdcc, 0xbfde8, 'b32656cf5f978034efec09bddcc240e5dffb504466c60d83f8c20a0db6b038ee'),
    (0x164d0c, 0x164d54, 'ce07359580c5131b5ad448071fd0fc7425fe347474066d112940648095ed0e04'),
    (0x165164, 0x16523c, 'a5236cf364e416bb90278a4ea3900a91de3c4c4894002ecb90b0dbe922ea4250'),
    # Task identity, posting and Apple's own bridge.
    (0xd6aac, 0xd6afc, '268509db7d3e22d469e89bed6b46c6654e29a3a4ed23df1378debf04f77ca852'),
    (0x13d6d4, 0x13d77c, '4181a8e753eea4700db172a922dbe647b09aa0106b076c30dfab8ff2f0137e05'),
    (0x1e93b4, 0x1e94fc, '82d7ecf83315395c403cc33ed6cee125ae31691e774f86e4052a882894ed833a'),
    # Message pool, queue call and the MsgS handler, which skips a null event.
    (0x120db8, 0x120dec, '445e36225563a3ff4d1976e04e85794ab0b17ec4235d5c0562115f40331c88ee'),
    (0x120e7c, 0x120ea4, '9770671f376737ccffe8758f1a828f05f57b1a197799249745dfdcbb3234b26c'),
    (0x1516e4, 0x15170c, 'c71a18d13a6aa472f481a7726c574714b327bbb4285f632d246b424ea6077602'),
    (0x1517d4, 0x15188c, '42044967453163c17c2eb3ce87145cb9ed991241aa03f4351b371e377682ff61'),
    (0x151c10, 0x151c24, '6ff4d2bcc81daf83cbae3abb3d414c53f8c8d911ada024a7080bb12a936ca43d'),
    (0x13d368, 0x13d3bc, 'eee89404c70bdf9a6dc13fed51f55b092468ae639bf9e2d20e02b8c70b91edac'),
    (0x2a9be8, 0x2a9bf4, '7613d7dbcb1a8e04a3cfd0397252a55892381880659c0c277046ecbdf7ca8af7'),
    (0x670f84, 0x670f88, '4568309d5b543b751f1d112adc90cacea42430b7dbb6f642568ce81ec8d61ad1'),
    # Music event receipt, then both held cases.
    (0x1eebb8, 0x1eebe0, 'a09a1c0b7b11a59022accb262faea396d09283b13e1681e26ede7bf3cdd9b4db'),
    (0x1ecfc0, 0x1ed010, 'de23af17114eef53fbb18a7814ae5560351bea6fc727b86962386ba749af1e6a'),
    # The engine's format block at +0x2e1c. Its first user fills it at 249410.
    # The MP3 parser writes 0 at +24, the MP4 parser 10 for AAC and 11 for ALAC.
    (0x249410, 0x24947c, '987ca9dfa7c4d39d4692a012cc899527af8f85d3481818099d3e57d7d4f7b667'),
    (0x24b458, 0x24b4b0, '5639324104f426b3c3239bfc6825faf0b3684bac799f9842b26ae8cfe0896f44'),
    (0x25f968, 0x25f9b8, 'eb845d3c8a821d54a0e46b97a69666abbe7408dbf7f312fe0cf5e27802a4e2ea'),
    (0x2780a8, 0x2780c8, '361e59e565f55dc93d73ecffa691eaf1698b5922e9ccf773d758837fb76b8322'),
    (0x2781a0, 0x2781ac, '267fe90333de07f892481d05e59832a6c6915276622ceb0f1df4767f0224970c'),
    # Elapsed time and length, PCM queue, ring slots and states.
    (0x9bb30, 0x9bb64, '9bcb7bf1ce84047eb30aa32ba6452ebbd934e53331c41fcd66138faa71110ca4'),
    (0x240614, 0x24084c, '7a91bb66dd6966a882b7056649b3eccc13d3f088141eac9518a54260560db21f'),
    (0x1c6dac, 0x1c6e88, 'ab57f7b0fc3b889c933d18d3f9424fc0feb1a5dd801a32b175230e92a030d843'),
    (0x732720, 0x7338a0, '68d58bd0d11003f2e9913fe62a42cd0cd0e1994f960e9ef0ca2b4756d928d478'),
    # Task start and stop, then the MP3 and AAC decoder task objects.
    (0x1b1cb8, 0x1b1d20, 'ab312f9188e3e384da4ccb689e1ffb759de5887582eb5238c823ba5144737d7a'),
    (0x1b1d6c, 0x1b1df0, '88513f907518da8497a147e0807637a0dbecff3b394794e856248ef35379e2f0'),
    (0x25db24, 0x25dbe8, '42a1859f738d6f41dab3d3e0e87a0ba2f271bec3e2d3648c3006f9c4d21db6a3'),
    (0x25e36c, 0x25e434, 'd76cb1cf7d85c5ba962d8190f21c692baec24d18ea3d9c575f65ae53d4d98eae'),
)


def _branch(site, target, opcode):
    return opcode << 24 | ((target - site - 8) // 4 & 0xffffff)


def apply(image, symbols):
    for start, end, digest in CONTRACTS:
        if hashlib.sha256(image[start:end]).hexdigest() != digest:
            raise ValueError(f'changed native slide or scheduling contract at {start:#x}')
    edits = {}
    for site, original, opcode, name in CALLS:
        if word(image, site) != _branch(site, original, opcode):
            raise ValueError(f'unexpected slide call at {site:#x}')
        edits[site] = _branch(site, symbols[name], opcode)
    if word(image, 0x202100) != 0xe92d407c:
        raise ValueError('unexpected slide stop entry')
    edits[0x202100] = _branch(0x202100, symbols['ipod55g_slide_stop'], 0xea)
    for site, original in CLEARS:
        if word(image, site) != original:
            raise ValueError(f'unexpected slide clear at {site:#x}')
        edits[site] = _branch(site, symbols['ipod55g_slide_clear'], 0xeb)
    # r47 already owns the message loop. Run before it and continue there.
    if word(image, 0x15174c) != _branch(0x15174c, symbols['ipod55g_refresh_dispatch'], 0xea):
        raise ValueError('unexpected message loop hook')
    edits[0x15174c] = _branch(0x15174c, symbols['ipod55g_slide_dispatch'], 0xea)
    for name in ('slide_owner', 'slide_running', 'slide_safe', 'slide_lower', 'slide_update', 'slide_ring',
                 'slide_flush', 'slide_wake', 'slide_begin', 'slide_end', 'slide_stopped', 'slide_music',
                 'slide_idle', 'display_mutex', 'slide_start', 'slide_stop', 'slide_clear', 'slide_dispatch',
                 'slide_bell'):
        target = symbols['ipod55g_' + name]
        if target % 4 or not TEXT <= target < symbols['ipod55g_slide_priority_end'] <= symbols['__extension_end']:
            raise ValueError(f'bad slide target {name}')
    for site, value in edits.items():
        struct.pack_into('<I', image, site, value)
