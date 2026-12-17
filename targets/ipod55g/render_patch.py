"""Install the 25.1.3 UI branches only against traced ARM code and tables."""
import hashlib
import struct

from layout import TEXT
from pomodoro_patch import branch

CONTRACTS = (
    # Slide setup, clock, eased positions, timer, repaint and compositor.
    (0x202100, 0x202c28, '644af99a6d854da5f38ffd34e47b77dccc77ae92eaef1c7c2f561c2d31b31adc'),
    (0x202c88, 0x202da0, '82eb24b520a440d45e28173c560d4496af1e7804285e149a8d5d80a83aaaaf17'),
    (0x202ea8, 0x203024, 'bfbfa34dc35bf3b99c19d6c95482a2e1880f12fa89073b22850901f2b4e08414'),
    (0x500d34, 0x500f36, 'b132d4eeeae27b8e4b552af3260ceb3dd386e9304d806e6fbfc04b2ca61b1da2'),
    (0xa0b10, 0xa0b14, 'ad5ab717318cea07036adc23a78b1e18d19d232ca7a135dc8e82597649b8332e'),
    (0x282860, 0x282870, 'bcf36e1ca84efee500b6f486d68d0e56267f091d461c6855323b8729e0301725'),
    (0x2190f4, 0x21910c, 'b4233fed2a42c79f3c067e518408d61bcb92eeea3639ee59d385b2cb46d1811b'),
    (0xccebc, 0xcced0, '74aab8586d75eb2cd0ab2fcafdd0fa442ce003960e156423bd8bd82d09f83e9f'),
    (0x210114, 0x2101dc, 'dbf0083b9764022137ff4a0cc399f8132734b0b426dc2c69e4ad4e3a33b77f44'),
    (0x2190a4, 0x2190d8, '5a3982d0e27932a5971af6c281c582507304d3b919f5df67ad075dd0cc56046b'),
    (0x82694, 0x826b0, '67aa6e4de1f7bfe7dc90e35214631827207277cc62bce4dc868b330310f47cc0'),
    (0x7d050, 0x7d180, 'ce20bf90fcc8c65fc453361f275bf56dec528514c337db049c9509be5a46569a'),
    # Type 13 delivery walks the list, visibility binding and base view.
    (0x23b704, 0x23b97c, 'b24f1a0d0059503f5a40bd328098bd4b3d161f924b4dbeb236441bc9b3977afa'),
    (0x17e974, 0x17e9f0, '4f27dac49687cf51b7c83442437295b2c052b039244ae02f29b8a5712e06e8bd'),
    (0x21ae14, 0x21ae74, '8989db0bf95f468ea70ef1c31b827599622d353a78c65dfafac2cf5ecbd7bb95'),
    # Listener dispatch, linked iterator, vector access and opaque fill.
    (0x14a29c, 0x14a41c, '42f6475225a268c8adae72de9aeb97bda9dc988b39752bf0357f56c6edbe30f4'),
    (0x21e750, 0x21e760, '92d18bb496318e3ac0d9762e195108a03b9285bdfe7e866a371bcacaa14ee6dc'),
    (0x17cacc, 0x17ce14, 'da4a68a455582c2652b6455c550b0b975c5db64e59ef461a0dca0f46287a4551'),
    (0x253020, 0x253038, '7cdc664c445a7de7b0dd549bfe15b435e55c53531a0adf145dd2d7b7ecfcde9e'),
    (0x255e6c, 0x255e84, 'bdf01c062bbb0e75d6c7fcce656144d799b1a7bd092f37439877f6e3aaa54f88'),
    (0x255f68, 0x255f70, 'ad1df9f579a087aa956d75d5a8ddce90092c2704e14b5c58ec4779f5bbc9103c'),
    (0x256150, 0x25617c, 'e5e9a9954e065e153bd94cab52caefa49b85bb970c62143ce5f2ba7255057223'),
    (0x2561e8, 0x256298, '2398c7ce709814af6f853716c76eb3d84b12a6ba838e6e76103b9537eabf933d'),
    (0x2562dc, 0x256340, 'bfa8ebc57827fa0fc3821e2969e2fafd8d42413f1e04fdbd2eb1f6473974ece9'),
    (0x67677c, 0x676824, '4dbc4eb896d399710a123414709e47021c98f1f28848cf1fbf0b4e3ce3e802f9'),
    (0x1210a0, 0x121274, 'f4150486bc257d3dae389311d03ee6d14f052eb74f544b5ca39c338ddfe3ae74'),
    # Clipping, strides, masks, aligned and shifted copies, AND and word reversal.
    (0x11d88c, 0x11dcac, '16842e9a6c3274015a30fd9b2c697114f23329aac752c539c12be9b6b622437c'),
    (0xc54f8, 0xc5dd8, 'fb7c4f2f8b2382ef42b1c3a61c12a4c09427e3e577fae1d80e65295e98e26d9f'),
    (0x11e60c, 0x11e62c, '5daa798bc780c5ba60fa377eb6cfcd264555031c0ddcc9eadd3dba77a11a4a23'),
    # Packed glyph loop, coverage lookup and blend.
    (0x109758, 0x109844, '1294fc6ba1af0b7727498f796f05feee0831e680cec45967583dd825e5b8d47e'),
    (0x109900, 0x109e88, '6a6b594d018c58b9f737e351b1d2e086ea70bef71057962a1adb9651e3504577'),
    (0x4f3eb4, 0x4f3ed4, '0e3e53d0fb00467e70be7087048bcb71ecc5399223ad5e13fff8b2d4fd02734e'),
    (0xca7c8, 0xca884, '3b5007000cc1abe082441ed89584663a7a36c5d76a2c142a4515d9b88224415d'),
    (0x1213a0, 0x1213a4, '379bec29dccd0a93c94826144d7ef6e42fab64ef195a3b8313a16926f66f388f'),
    # Color unpack, alpha blend and the two four-byte stores.
    (0x11dfa8, 0x11e16c, '58cb24a9c6d95826cfbbc38378c489c5d75a3c9b8ca3fe8cfd59c7a0282018d1'),
    (0x21f000, 0x21f0f4, 'cde2d20072f7a6f8628db9992dd58eaed7516630be1f2ef05931271c28145888'),
    (0x21f1d0, 0x21f20c, '49e52359e28706c9d88a6e219fcbbc8e2038280acd486dcab386808b9367d53e'),
    # Bitmap loop, RGB565 packing, 4-bit expansion and embedded BMap span.
    (0x1166cc, 0x116820, '92db429d920494be94291fe2e90ebd40cdd207cc4cb59d56973e11263654f1a4'),
    (0x21f0f4, 0x21f16c, '2859e0dc2b7aa5adba70639d7d62c4bf6f5e6434e8a18dc567b851b9feffdedf'),
    (0x256360, 0x256388, '8ef008fbd5dacb92cf7898da0f1e6e1d68ffb65af2c35645cd2a22f39dd356cd'),
    (0x4f3ea4, 0x4f3eb4, 'a8faed6abbf35c12a4b26e40f6feb19d736d90045c83b9f9a31f638d323e6811'),
    (0x3385f4, 0x4ac098, '1988e4b9652ebef01274361510d22121dcb5f3145c5a159ed57d0c86b1662512'),
)


def apply(image, symbols):
    for start, end, expected in CONTRACTS:
        if hashlib.sha256(image[start:end]).hexdigest() != expected:
            raise ValueError(f'unexpected native render contract at {start:#x}')

    repaint = symbols['ipod55g_slide_repaint']
    if (repaint != symbols['ipod55g_start_end'] or repaint & 3 or
            not TEXT <= repaint < repaint+440 == symbols['ipod55g_slide_repaint_end']
            <= symbols['__extension_end'] <= len(image)):
        raise ValueError('invalid slide repaint placement')
    edits = {
        # Pass the final destination to the native RGBA writer, then unwind.
        0x11e0cc: 0xe1a00004,  # mov r0, r4
        0x11e0d4: 0xe8bd807c,  # pop {r2-r6, pc}
        # Blend into r0 directly. 21f000 reads both colors before storing
        # (at zero opacity it copies r0 onto itself). Keep the saved frame.
        0x21f0d8: branch(0x21f0d8, 0x21f000, link=True),
        0x21f0dc: 0xe8bd8038,  # pop {r3-r5, pc}
    }
    for at, name in ((0x23b704, 'ipod55g_list_event'),
                     (0x202f80, 'ipod55g_slide_repaint'),
                     (0x14a2f8, 'ipod55g_listener_start'),
                     (0x14a370, 'ipod55g_dispatch_cell'),
                     (0x14a378, 'ipod55g_listener_next'), (0x121200, 'ipod55g_fill'),
                     (0x11d990, 'ipod55g_single_column'),
                     (0x109840, 'ipod55g_black_text'),
                     (0x11db34, 'ipod55g_copy_rect'), (0x109e2c, 'ipod55g_glyph_pair'),
                     (0x116768, 'ipod55g_blend_bitmap'), (0x11db30, 'ipod55g_copy_shifted'),
                     (0xc5884, 'ipod55g_cover_and'), (0xc5abc, 'ipod55g_cover_and_shifted')):
        target = symbols[name]
        if not TEXT <= target < symbols['__extension_end']:
            raise ValueError(f'invalid render target {name}')
        opcode = branch(at, target, link=at in (0x14a2f8, 0x14a378, 0x202f80))
        if at == 0x109e2c:
            opcode = (opcode & 0x0fffffff) | 0x80000000  # Preserve BHI for the odd tail.
        elif at == 0x11db30:
            opcode = (opcode & 0x0fffffff) | 0x10000000  # Preserve BNE for nonzero shift.
        edits[at] = opcode
    for at, value in edits.items():
        struct.pack_into('<I', image, at, value)
