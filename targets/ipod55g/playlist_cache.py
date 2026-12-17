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
        # Ready-store track notification, playlist observer, masks and registration.
        (0xa838c, 0xa83f0, 'e8e39bf9bdb974152f50ece47e020dd66af369934a4a84025c198d8805146629'),
        (0xfc790, 0xfc99c, '97e7e9d5b731dcdd04b9bb2b2157a19d34c705b79220129f9e04a7b213905eb1'),
        (0x94988, 0x94a54, 'a99a329eb24a7455e2690f21963f9b8c9e1a4a1ffe96e823819b1b58aa07c42b'),
        (0x94184, 0x9421c, '897ecbd887e13042d4d29fc85f828ab38a19ad1e1a6d92ddc2da1ae5d66f41e8'),
        (0xa6b0c, 0xa6bd8, '58bab7bd90f4480858834cbe23f7c928beb1db75efd82222cb82674dc1363ebb'),
        # Main dispatch, selection, Music event, same-track refresh and clock.
        (0x151714, 0x1517d4, 'ee67755bef4e909cd5faaf0c1b45af2b8117ad536e208b266b79981bafb8ccf3'),
        (0x16b0a0, 0x16b0a8, 'd7ca41ed7b1278e1e6a91f18ee77f78608e5eb81d45e5a4c735539d8df94ccf5'),
        (0x1ebdd0, 0x1ebe98, '2fff10076cf7504879f48af4e06567b72afd73eb493c7d401494b8f8c10e8063'),
        (0x1ecfc0, 0x1ecfd4, '30e8c13fd76d4ff310d45ff845c23b141aae727c25ae0412b69d262851bb4e78'),
        (0x1ea6f8, 0x1eaacc, 'a69210e6cd658234c775a016feac520e15e016b2e2cba65510865f238b05c5f3'),
        (0x282860, 0x282870, 'bcf36e1ca84efee500b6f486d68d0e56267f091d461c6855323b8729e0301725'),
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
        # Entry allocation, link insertion and record lookup.
        (0x1059dc, 0x105a04, '750602bea0896071e1f16c176f869e5ee17e9762b546d2c3f1056a886b2f5f6d'),
        (0xd1df0, 0xd1e24, '86a16902159526f39cd26312ad1dc90c8e9f2515c99d00f079d3f33a842ab2c7'),
        (0xd6614, 0xd6778, 'db352c322229de712816ebc45eeaa3386b3c378c6115809787204596555df75a'),
        (0x9e418, 0x9e42c, '5a4dc3757710a833b3360725acf13c5ef9bb2d5bda759692328253c55a8df696'),
        # Selector 4, unsigned ID comparator, key descriptor and general sort.
        (0xddf94, 0xde014, '45b46831f17a98cd184e878cef23d1ad5f658ad4a7b18d5f2c54745bc594bd16'),
        (0x115a7c, 0x115b00, '8a8ac28291aba00eb060891e5ebd390a2d7633f7d0440d2ec2f3b2f42a41df23'),
        (0x10ffb0, 0x11001c, '32935f6250e79b044f9ea3c3c98b49128dee4306e9491d3d6d693aa1468f8443'),
        (0x2aa3e8, 0x2aa3f8, '91ca72ed8c6aa8ff1a57899318ad792a0fc24a71ce445dd886a32770ef19ef1e'),
        (0xadc20, 0xaddd8, 'beae8b36ca932f48cd6f6916bfb808b64b8ab7e0e6f36041221032771922f557'),
        (0x1174b4, 0x1174d8, '2fbab5a85583ffad447c3a6a8ca56256fbc9926e0414aaee0a8282e4092925b2'),
        (0x10d2b4, 0x10d528, 'f026d7c4d1c0581b32a61f3f6e0e6bebf4918cd0a4727f7f09ac3ec2386fb88e'),
        (0x10feb0, 0x10ffa0, 'a7a9ae93a7befcd6f0e3511ba580409c6418e68046bdc9e590954957da09f706'),
        # Queue manager, two no-op apli receivers, dirty flag, ID, pool and rank lookup.
        (0x1960b0, 0x19630c, 'c469eff819e55a05020e9bc25bdd29bf9c180857c7b9ecc31682a61f5c7deef6'),
        (0x196790, 0x196828, '4647b48c9cac6a704c4e721716e37550df71ee6753bee0aacf70d1c9c0e1c57f'),
        (0x102290, 0x1022a0, '04a7ae8263ae20d27860ef390163ff770b4ead2f6bd7f115708a52c919f2309d'),
        (0x110110, 0x110208, 'c4ca5db0485b45812456b2bae8762d1e2f09600b0a2fe92dd9d553e716e2ffde'),
        (0xb3ee0, 0xb3f4c, '28b52751abad016f804c5944e375f53ad185b8d4046d89d8024739cc22104b94'),
        (0xa01e8, 0xa0200, 'c12d48468f6553a5422266e30c66c52eac2e3690376d76f9d437fe9383c4908f'),
        (0xb6b2c, 0xb6b54, 'efe1cd95c78d1948f916a6f0354a9b018785795cfb78ab7eb1a75a763faa050e'),
        (0x9bc6c, 0x9bc88, '33dcee42b6e15bf1d4cf00fadcdfb164785bc74fa9118a3a177e337497d1df12'),
        (0x9e57c, 0x9e62c, '461d721993f56b604a9a6656877ee133d642f873108addd73df6b3bab4319218'),
        (0x1120bc, 0x112194, '1ad019cc7deff257015190f16f35f786cc2c8ae26fadcda4593d1171fa95e2da'),
        (0x116690, 0x1166cc, 'c705b82e64c2db29618b41245d7e7e31d38087106566a8534cc77658db206ebc'),
        (0x10ef3c, 0x10efec, '4b69ada53a6a624e06a0793e1cf0f53780554128210877f2f9ff1178df0e3311'),
        (0x235a54, 0x235aec, '6a27c3d9725b273b46aa74f53f639adf279927f5c243bef12dcb3abf8dc9fdb8'),
        (0xa9348, 0xa94c8, '5bb526adf9e9571f907c00d59071921a2260e41c3901e4e71fbed555a26cd6ed'),
        (0x1012b8, 0x10137c, '381c1e760b9659a96f70cda6aa74bb662424123ea7f445e2718639e2b5aa736f'),
        (0xa8f94, 0xa8ff4, '0e1bf9c44f61729043ebb29460664333d1910c681c071592718916b97f52d247'),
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
    if symbols['ipod55g_wide_scan'] != symbols['ipod55g_playlist_scan']:
        raise ValueError('invalid playlist cache helper placement')
    for name, size in (('ipod55g_playlist_invalidate', 644), ('ipod55g_playlist_scan', 1112)):
        target = symbols[name]
        if target < 0x7358c0 or target & 3 or target+size > len(image):
            raise ValueError('invalid playlist cache helper placement')
    start, end = symbols['ipod55g_ui_end'], symbols['ipod55g_queue_end']
    if end-start != 432 or not 0x7358c0 <= start < end <= symbols['__extension_end'] <= len(image):
        raise ValueError('invalid queue code range')
    edits = [(0x1137c4, branch(0x1137c4, symbols['ipod55g_playlist_scan']))]
    runs = symbols['ipod55g_song_open_end']
    if runs+2248 > symbols['__extension_end']:
        raise ValueError('invalid Songs code range')
    for name, offset in (('songs_append', 0), ('song_rank', 148), ('song_run', 172), ('forward_rank', 1968)):
        if symbols['ipod55g_'+name] != runs+offset:
            raise ValueError('invalid Songs helper placement')
    edits.append((0x196218, branch(0x196218, symbols['ipod55g_song_rank'], link=True)))
    ids = symbols['ipod55g_sorted_ids']
    if ids != runs+2248 or not ids+116 == symbols['ipod55g_sorted_ids_end'] <= symbols['__extension_end']:
        raise ValueError('invalid sorted ID helper placement')
    edits.append((0xddffc, branch(0xddffc, ids, link=True)))
    base = symbols['ipod55g_sorted_ids_end']
    for name, offset in (('dispatch', 0), ('select', 112), ('same', 176), ('end', 544)):
        if symbols['ipod55g_refresh_'+name] != base+offset:
            raise ValueError('invalid Music refresh helper placement')
    if not base+544 <= symbols['ipod55g_refresh_state']-0x10000000 <= symbols['__extension_end']-60:
        raise ValueError('invalid Music refresh state')
    edits.append((0x15174c, branch(0x15174c, symbols['ipod55g_refresh_dispatch'])))
    edits.append((0x1ebe88, branch(0x1ebe88, symbols['ipod55g_refresh_select'], link=True)))
    edits.append((0x1ea760, branch(0x1ea760, symbols['ipod55g_refresh_same']) & 0x0fffffff))
    base = symbols['ipod55g_track_event']
    # Diagnostic code moves the USB block. Release audit pins absolute placement.
    if (base != symbols['usb_before_stop']+0x11e0+0x44018 or
            symbols['ipod55g_clone_event'] != base+428 or
            base+904 != symbols['ipod55g_slide_owner']):
        raise ValueError('invalid queue listener placement')
    edits.append((0xa83e0, branch(0xa83e0, base, link=True)))
    for at, name, offset in QUEUE_CALLS:
        target = symbols[name]
        if target & 3 or target != start+offset:
            raise ValueError('invalid queue helper placement')
        if at == 0x939d8:
            target = symbols['ipod55g_songs_append']
        if at == 0x105054:
            target = symbols['ipod55g_clone_event']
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
    base = symbols['ipod55g_slide_repaint_end']
    if not 0x7358c0 <= base < base+632 == symbols['ipod55g_song_open_end'] <= symbols['__extension_end']:
        raise ValueError('invalid song opening code range')
    for name, offset in (('song_slot', 0), ('song_tail', 156), ('dispatch_cell', 300), ('album_miss', 432)):
        if symbols['ipod55g_'+name] != base+offset:
            raise ValueError('invalid song opening helper placement')
    for at, name in ((0xd1dfc, 'ipod55g_song_slot'), (0x104fcc, 'ipod55g_song_tail')):
        edits.append((at, branch(at, symbols[name], link=True)))
    for at, instruction in edits:
        struct.pack_into('<I', image, at, instruction)
    return [at for at, _ in edits]
