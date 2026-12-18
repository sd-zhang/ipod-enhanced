"""Meaningful corruption tests of the independent package preservation audit."""
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from build import compose
from image import load_stock, repack, resources, word, ROOT
from verify_package import audit


class PackageAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.stock = load_stock(Path('iPod_25.1.3.ipsw'))
        image, cls.symbols, cls.elf = compose(cls.stock, Path(cls.tmp.name))
        cls.firmware = repack(cls.stock, image)

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def audit(self, data): return audit(self.stock, data, self.elf, self.symbols)

    def mutate_osos(self, at):
        data = bytearray(self.firmware); data[0x5000+at] ^= 1
        size = word(data, 0x4210)
        struct.pack_into('<I', data, 0x421c, sum(data[0x5000:0x5000+size]) & 0xffffffff)
        return data

    def test_unmodified_candidate_passes(self):
        self.assertGreater(self.audit(self.firmware)['stock_scripts_preserved'], 1000)

    def test_usb_resume_hooks_code_and_empty_session(self):
        self.assertIn('usb_before_stop', self.symbols)
        for at in (0x1eda18, 0x1ec30c, 0xb4c44, 0x1ed32c, self.symbols['usb_before_stop'],
                   self.symbols['ipod55g_track_event']-4):
            with self.subTest(at=hex(at)), self.assertRaisesRegex(AssertionError, 'branch|USB resume'):
                self.audit(self.mutate_osos(at))

    def test_slide_loan_hooks_code_state_and_decoder_priorities(self):
        for at in (0x15174c, 0x202cec, 0x202100, 0x202180, 0x203108, 0x1eebcc, 0x1651b8, 0x25db50, 0x25e398,
                   self.symbols['ipod55g_slide_owner'], self.symbols['ipod55g_slide_priority_end']-4,
                   self.symbols['ipod55g_slide_state']-0x10000000, self.symbols['__extension_end']-4):
            with self.subTest(at=hex(at)), self.assertRaisesRegex(AssertionError, 'branch|slide loan|decoder priority'):
                self.audit(self.mutate_osos(at))

    def test_slide_repaint_rejects_corruption_and_misplacement(self):
        import render_patch
        name = 'ipod55g_slide_repaint'
        for at in (0x202f80, self.symbols[name], self.symbols[name+'_end']-4):
            with self.subTest(at=hex(at)), self.assertRaisesRegex(AssertionError, 'branch|ELF bytes|slide repaint'):
                self.audit(self.mutate_osos(at))
        for key in (name, name+'_end'):
            image = bytearray(self.stock.osos)
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'slide repaint placement'):
                render_patch.apply(image, dict(self.symbols, **{key: self.symbols[key]+4}))
            self.assertEqual(image, self.stock.osos)

    def test_song_start_branches_and_code_reject_corruption(self):
        for at in (0xd1dfc, 0x104fcc, 0x14a370, self.symbols['ipod55g_song_slot'],
                   self.symbols['ipod55g_song_tail'], self.symbols['ipod55g_dispatch_cell'],
                   self.symbols['ipod55g_album_miss'], self.symbols['ipod55g_song_open_end']-4,
                   0xff2dc, 0xa8f84, 0x93994, self.symbols['ipod55g_pair_sort'],
                   self.symbols['ipod55g_clear_slot'], self.symbols['ipod55g_cached_match']):
            with self.subTest(at=hex(at)), self.assertRaisesRegex(AssertionError, 'branch|ELF bytes|song start|song opening'):
                self.audit(self.mutate_osos(at))

    def test_list_event_branch_and_code_reject_corruption(self):
        for at in (0x23b704, 0x23b708, self.symbols['ipod55g_list_event'],
                   self.symbols['ipod55g_list_event_end']-4):
            with self.subTest(at=hex(at)), self.assertRaisesRegex(AssertionError, 'disc|ELF bytes|list event'):
                self.audit(self.mutate_osos(at))

    def test_queue_branches_and_code_reject_corruption(self):
        for at in (0x938d8, 0x939d8, 0x105054, self.symbols['ipod55g_queue_entry'],
                   0xa83e0, self.symbols['ipod55g_track_event'], self.symbols['ipod55g_clone_event'],
                   self.symbols['ipod55g_slide_owner']-4,
                   0xddffc, self.symbols['ipod55g_sorted_ids'], self.symbols['ipod55g_sorted_ids_end']-4,
                   0x15174c, 0x1ebe88, 0x1ea760, self.symbols['ipod55g_refresh_dispatch'],
                   self.symbols['ipod55g_refresh_end']-4, self.symbols['ipod55g_refresh_state']-0x10000000,
                   0x196218, self.symbols['ipod55g_songs_append'], self.symbols['ipod55g_song_run'],
                   self.symbols['ipod55g_song_rank'], self.symbols['ipod55g_forward_rank'],
                   self.symbols['ipod55g_queue_append'], self.symbols['ipod55g_queue_notify']):
            with self.subTest(at=hex(at)), self.assertRaisesRegex(AssertionError, 'branch|ELF bytes|queue|Music refresh|BSS'):
                self.audit(self.mutate_osos(at))

    def test_render_branches_and_code_reject_corruption(self):
        for at in (0x14a378, 0x121200, self.symbols['ipod55g_listener_next'], self.symbols['ipod55g_fill'],
                   0x14a2f8, 0x109840, self.symbols['ipod55g_listener_start'],
                   self.symbols['ipod55g_black_text'], self.symbols['ipod55g_text_pairs']+1020,
                   self.symbols['ipod55g_row_blocks'], self.symbols['ipod55g_row_blocks']+156,
                   0x11d990, self.symbols['ipod55g_single_column'],
                   0x11db34, 0x109e2c, 0x11e0cc, 0x11e0d4, 0x21f0d8, 0x21f0dc,
                   0x116768, 0x11db30, 0xc5884, 0xc5abc, self.symbols['ipod55g_glyph_pair'],
                   self.symbols['ipod55g_blend_bitmap'], self.symbols['ipod55g_copy_shifted'],
                   self.symbols['ipod55g_cover_and'], self.symbols['ipod55g_cover_and_shifted']):
            with self.subTest(at=hex(at)), self.assertRaisesRegex(AssertionError, 'branch|ELF bytes|render'):
                self.audit(self.mutate_osos(at))

    def test_render_installer_checks_all_contracts_before_editing(self):
        import render_patch
        for start, _, _ in render_patch.CONTRACTS:
            image = bytearray(self.stock.osos)
            image[start] ^= 1
            before = bytes(image)
            with self.subTest(at=hex(start)), self.assertRaisesRegex(ValueError, 'native render'):
                render_patch.apply(image, self.symbols)
            self.assertEqual(image, before)

    def test_clicker_cycle_output_and_refresh_corruption_is_rejected(self):
        for at in (0x192368, 0x192394, 0x192398, 0x1923a4, 0x1923a8,
                   0x193804, 0x19381c, 0x193e3c, 0x193e4c):
            with self.subTest(address=hex(at)), self.assertRaisesRegex(AssertionError, 'Clicker settings contract'):
                self.audit(self.mutate_osos(at))

    def test_clicker_installer_rejects_changed_input_before_any_edit(self):
        import clicker
        image = bytearray(self.stock.osos)
        image[0x193e4c] ^= 1  # Last contract: earlier sites must stay untouched.
        before = bytes(image)
        with self.assertRaisesRegex(ValueError, 'native Clicker instruction'):
            clicker.apply(image)
        self.assertEqual(bytes(image), before)

    def test_album_disc_hooks_are_in_the_complete_package(self):
        self.assertIn('discs_visible_count', self.symbols)
        self.assertIn('discs_header_draw', self.symbols)
        info = self.audit(self.firmware)['album_disc_headings']
        self.assertEqual(info['index_footer_bytes'], 1032)
        self.assertEqual(info['max_disc_runs'], 256)
        self.assertTrue(info['numeric_disc_quick_scroll'])
        self.assertEqual(info['quick_scroll_entry_steps'], 13)
        self.assertTrue(info['stock_cadence_and_acceleration_preserved'])

    def test_disc_native_branches_vtables_and_helpers_reject_corruption(self):
        for at, reason in ((0xcc810, 'disc branch'), (0xcc960, 'disc branch'),
                           (0xcc894, 'disc branch'), (0x11443c, 'disc native contract'),
                           (0xd0b04, 'disc branch'), (0xd0b94, 'disc branch'),
                           (0xd0b98, 'disc native contract'), (0x9c920, 'disc native contract'),
                           (0x9f904, 'disc native contract'), (0x9c8a0, 'disc native contract'),
                           (self.symbols['album_entry_tail'], 'ELF bytes'),
                           (0x19eccc, 'disc branch'), (0x1e8508, 'disc branch'),
                           (0x23a164, 'disc branch'), (0x23a364, 'disc branch'),
                           (0x23a37c, 'disc branch'), (0x23a660, 'disc branch'),
                           (0x66b684, 'disc pointer'), (0x66fbe0, 'disc pointer'),
                           (0x6773dc, 'disc pointer'), (0x67741c, 'disc pointer'),
                           (0x239db8, 'disc branch'), (0x23a56c, 'disc branch'),
                           (0x23bab4, 'disc branch'), (0x6772c0, 'disc pointer'),
                           (0x677334, 'disc pointer'), (0x677438, 'disc pointer'),
                           (0x67744c, 'disc pointer'),
                           (self.symbols['discs_index_finish'], 'ELF bytes'),
                           (self.symbols['discs_header_draw'], 'ELF bytes'),
                           (self.symbols['discs_fast_publish'], 'ELF bytes')):
            with self.subTest(address=hex(at)), self.assertRaisesRegex(AssertionError, reason):
                self.audit(self.mutate_osos(at))

    def test_disc_entry_and_native_cadence_and_popup_contracts_reject_corruption(self):
        for at, reason in ((0x23a534, 'Quick Scroll entry comparison'),
                           (0x23a548, 'disc native continuation'),
                           (0x1c25d8, 'disc native contract'),
                           (0x239e60, 'disc native contract'),
                           (0x239da4, 'disc native continuation'),
                           (0x17f6a4, 'disc native contract'),
                           (0x23b718, 'disc native contract')):
            with self.subTest(address=hex(at)), self.assertRaisesRegex(AssertionError, reason):
                self.audit(self.mutate_osos(at))

    def test_unsorted_relocated_resource_directories_are_rejected(self):
        # Original ARM lookup 0x17ff94 binary-searches these record IDs. A
        # dictionary preserves every payload while hiding the broken order.
        for tag in (b'Menu', b'Str ', b'View'):
            data = bytearray(self.firmware)
            header = next(ROOT+12+16*i for i in range(8)
                          if data[0x5000+ROOT+12+16*i:0x5000+ROOT+16+16*i] == tag[::-1])
            count = word(data, 0x5000+header+4)
            start = 0x5000+ROOT+word(data, 0x5000+header+12)
            rows = [data[start+12*i:start+12*(i+1)] for i in range(count)]
            data[start:start+12*count] = b''.join(reversed(rows))
            size = word(data, 0x4210)
            struct.pack_into('<I', data, 0x421c, sum(data[0x5000:0x5000+size]) & 0xffffffff)
            with self.subTest(tag=tag), self.assertRaisesRegex(AssertionError, 'resource directory key order'):
                self.audit(data)

    def test_duplicate_relocated_resource_ids_are_rejected(self):
        data = bytearray(self.firmware)
        header = ROOT+12+16*3  # Pinned native Menu header.
        start = 0x5000+ROOT+word(data, 0x5000+header+12)
        data[start+12:start+16] = data[start:start+4]
        size = word(data, 0x4210)
        struct.pack_into('<I', data, 0x421c, sum(data[0x5000:0x5000+size]) & 0xffffffff)
        with self.assertRaises((AssertionError, ValueError)):
            self.audit(data)

    def test_relocated_resource_directory_bounds_are_checked(self):
        header = ROOT+12+16*3
        end = word(self.firmware, 0x5000+0xe8)
        relative = word(self.firmware, 0x5000+header+12)
        for field, value in ((4, 0), (4, 0xffffffff), (12, relative+1),
                             (12, end-4-ROOT), (12, end-8-ROOT)):
            data = bytearray(self.firmware)
            struct.pack_into('<I', data, 0x5000+header+field, value)
            size = word(data, 0x4210)
            struct.pack_into('<I', data, 0x421c, sum(data[0x5000:0x5000+size]) & 0xffffffff)
            with self.subTest(field=field, value=value), self.assertRaises((AssertionError, ValueError)):
                self.audit(data)

    def test_appended_resources_have_no_obsolete_payloads_or_directories(self):
        image = self.firmware[0x5000:0x5000+word(self.firmware, 0x4210)]
        start = self.symbols['__extension_end']
        spans = []
        for rows in resources(image).values():
            spans.extend((at, at+length) for at, length in rows.values() if at >= start)
        for index in range(8):
            header = ROOT+12+16*index
            at = ROOT+word(image, header+12)
            if at >= start: spans.append((at, at+12*word(image, header+4)))
        end = word(image, 0xe8)-4
        cursor = start
        for at, stop in sorted(spans)+[(end, end)]:
            self.assertGreaterEqual(at, cursor, 'overlapping appended resources')
            self.assertLess(at-cursor, 4, 'unreferenced resource output')
            self.assertFalse(any(image[cursor:at]), 'nonzero alignment padding')
            cursor = stop

    def test_unlisted_native_change_is_rejected_even_with_valid_checksum(self):
        with self.assertRaisesRegex(AssertionError, 'unexpected original'):
            self.audit(self.mutate_osos(0x28449c))  # watchdog excluded from alarm scope

    def test_wrong_hook_target_is_rejected(self):
        with self.assertRaisesRegex(AssertionError, 'branch'):
            self.audit(self.mutate_osos(0x238070))

    def test_changed_extension_code_is_rejected(self):
        with self.assertRaisesRegex(AssertionError, 'ELF bytes'):
            self.audit(self.mutate_osos(self.symbols['actions_album']))

    def test_playlist_branch_leaf_and_helper_corruption_are_rejected(self):
        for at, reason in ((0x1137c4, 'branch'), (0x1102f0, 'unexpected original'),
                           (self.symbols['ipod55g_playlist_invalidate'], 'ELF bytes')):
            with self.subTest(address=hex(at)), self.assertRaisesRegex(AssertionError, reason):
                self.audit(self.mutate_osos(at))

    def test_disk_hold_site_code_and_native_contracts_are_pinned(self):
        import verify_package
        start, hook = self.symbols['ipod55g_handover_hold'], self.symbols['ipod55g_handover_hold_hook']
        self.assertNotIn('ipod55g_handover_held', self.symbols)     # r24 and r25 keep no state
        gate, gate_hook = self.symbols['ipod55g_reuse_gate'], self.symbols['ipod55g_reuse_gate_hook']
        for site in (0xd1b40, 0x87bd0):
            with self.assertRaisesRegex(AssertionError, f'branch {site:#x}'):
                self.audit(self.mutate_osos(site))
        with self.assertRaisesRegex(AssertionError, 'ELF bytes'):
            self.audit(self.mutate_osos(start + 4))
        image = bytearray(self.firmware[0x5000:0x5000+word(self.firmware, 0x4210)])
        self.assertEqual(verify_package.audit_handover_hold(image, self.symbols),
                         {'site': '0xd1b40', 'gate_site': '0x87bd0', 'lead_ms': 3000, 'hold_ms': 5000,
                          'vote': 'every check in the lead', 'form_revision': 25,
                          'no_vote_when': 'entry reusable and complete or start cached',
                          'kept_head_reusable_while_start_cached': True, 'native_read_ahead_check_unchanged': True})
        self.assertEqual((start - gate, hook - gate, gate_hook - gate), (168, 1224, 1264))
        for at, reason in ((gate, 'disk hold contract'), (start, 'disk hold contract'), (hook - 1, 'disk hold contract'),
                           (0x99c00, 'native contract 0x99bc4'), (0x99c54, 'native contract 0x99c54'),
                           (0x904a8, 'native contract 0x904a8'), (0x87bc4, 'native contract 0x87b94'),
                           (0x87c24, 'native contract 0x87b94'), (0x92788, 'native contract 0x92750'),
                           (hook, 'disk hold contract'), (hook + 36, 'disk hold contract'),
                           (hook + 28, 'disk hold contract'), (gate_hook, 'disk hold contract'),
                           (0x91054, 'native contract 0x91054'), (0x99ce0, 'native contract 0x99ca4'),
                           (0x90560, 'native contract 0x904d4'), (0x94e04, 'native contract 0x94d80'),
                           (0x94e6c, 'native contract 0x94e6c'), (0xa67ac, 'native contract 0xa6770'),
                           (0x284b0c, 'native contract 0x284b0c'), (0x284c7c, 'native contract 0x284b0c'),
                           (0x284e48, 'native contract 0x284b0c')):
            changed = bytearray(image); changed[at] ^= 1
            with self.subTest(address=hex(at)), self.assertRaisesRegex(AssertionError, reason):
                verify_package.audit_handover_hold(changed, self.symbols)
        for name in ('ipod55g_reuse_gate', 'ipod55g_handover_hold', 'ipod55g_handover_hold_hook', 'ipod55g_reuse_gate_hook'):
            for target in (self.symbols[name] + 2, len(image)):
                with self.assertRaisesRegex(AssertionError, 'disk hold placement'):
                    verify_package.audit_handover_hold(image, {**self.symbols, name: target})
        # An image without the routine must keep the native call.
        without = {k: v for k, v in self.symbols.items() if k != 'ipod55g_handover_hold_hook'}
        with self.assertRaisesRegex(AssertionError, 'disk hold site'):
            verify_package.audit_handover_hold(image, without)

    def test_read_ahead_skip_sites_code_and_native_contracts_are_pinned(self):
        import verify_package
        start = self.symbols['ipod55g_read_ahead_request']
        for site in (0x1154fc, 0xb08fc):
            with self.assertRaisesRegex(AssertionError, f'branch {site:#x}'):
                self.audit(self.mutate_osos(site))
        with self.assertRaisesRegex(AssertionError, 'ELF bytes'):
            self.audit(self.mutate_osos(start + 4))
        image = bytearray(self.firmware[0x5000:0x5000+word(self.firmware, 0x4210)])
        info = verify_package.audit_read_ahead_skip(image, self.symbols)
        self.assertEqual((info['code_bytes'], info['form_revision'], info['pool_checked_before_the_file'], info['id3_tags'],
                          info['mp4_head_kept'], info['track_about_to_play'], info['sites']),
                         (1888, 25, True, True, True, True, ['0x1154fc', '0xb08fc']))
        self.assertEqual((info['slide_r8_preset'], info['pinned_bytes']), (True, 1904))
        for at, reason in ((start, 'read-ahead skip contract'), (start + 1372, 'read-ahead skip contract'),
                           (start + 1868, 'read-ahead skip contract'), (start + 1884, 'read-ahead skip contract'),
                           (start + 1903, 'read-ahead skip contract'),
                           (0x115438, 'read-ahead skip site'), (0x87cec, 'native contract 0x87cec'),
                           (0x112c30, 'native contract 0x112a5c'), (0x9abe4, 'native contract 0x9aae8'),
                           (0x2038b0, 'native contract 0x2038b0'), (0x99c00, 'native contract 0x99bc4'),
                           (0xfd290, 'native contract 0xfd188'), (0x10a4c4, 'native contract 0x10a4c4'),
                           (0x10e904, 'native contract 0x10e904'), (0x203774, 'native contract 0x20371c'),
                           (0xa8cc8, 'native contract 0xa8c9c'), (0x22a054, 'native contract 0x22a054'),
                           (0x277a60, 'native contract 0x2778f0'), (0x127f04, 'native contract 0x1279a4'),
                           (0xd06cc, 'native contract 0xd0664'),
                           (0x1153d4, 'native contract 0x1153d4'), (0xb0bd4, 'native contract 0xb08d4'),
                           (0xfc640, 'native contract 0xfc4fc'), (0x99c54, 'native contract 0x99c54'),
                           (0x95f50, 'native contract 0x95f50'), (0x9c1ec, 'native contract 0x9c1ec'),
                           (0xa29cc, 'native contract 0xa29cc'), (0xa8d38, 'native contract 0xa8d38'),
                           (0x904a8, 'native contract 0x904a8'), (0xa4500, 'native contract 0xa4400')):
            changed = bytearray(image); changed[at] ^= 1
            with self.subTest(address=hex(at)), self.assertRaisesRegex(AssertionError, reason):
                verify_package.audit_read_ahead_skip(changed, self.symbols)
        for name in ('ipod55g_read_ahead_request', 'ipod55g_read_ahead_window', 'ipod55g_read_ahead_window_hook'):
            with self.assertRaisesRegex(AssertionError, 'read-ahead skip placement'):
                verify_package.audit_read_ahead_skip(image, {**self.symbols, name: self.symbols[name] + 4})
        without = {k: v for k, v in self.symbols.items() if k != 'ipod55g_read_ahead_request_hook'}
        with self.assertRaisesRegex(AssertionError, 'read-ahead skip site'):
            verify_package.audit_read_ahead_skip(image, without)

    def test_playlist_scan_bytes_fallback_and_placement_are_pinned(self):
        import struct
        import verify_package
        scan = self.symbols['ipod55g_playlist_scan']
        with self.assertRaisesRegex(AssertionError, 'ELF bytes'):
            self.audit(self.mutate_osos(scan+8))
        image = bytearray(self.firmware[0x5000:0x5000+word(self.firmware, 0x4210)])
        self.assertEqual(verify_package.audit_playlist_cache(image, self.symbols)['empty_scan_words'], 244)
        # A rebuilt scan with matching ELF bytes must still meet the reviewed contract.
        for at, reason in ((scan, 'playlist scan contract'), (scan+4*150, 'playlist scan contract'),
                           (scan+4*(verify_package.SCAN_WORDS-1), 'playlist scan contract'),
                           (scan+4*(verify_package.SCAN_WORDS-3), 'playlist scan fallback')):
            changed = bytearray(image); changed[at] ^= 1
            with self.subTest(address=hex(at)), self.assertRaisesRegex(AssertionError, reason):
                verify_package.audit_playlist_cache(changed, self.symbols)
        moved = dict(self.symbols, ipod55g_playlist_scan=scan+2)
        with self.assertRaisesRegex(AssertionError, 'playlist scan placement'):
            verify_package.audit_playlist_cache(image, moved)

    def test_changed_stock_script_in_relocated_resource_is_rejected(self):
        image = self.firmware[0x5000:0x5000+word(self.firmware, 0x4210)]
        at, length = resources(image)['TCmd'][0x2380]
        # Last global declaration is outside every inserted command.
        with self.assertRaisesRegex(AssertionError, 'VM global footer'):
            self.audit(self.mutate_osos(at+length-1))

    def test_opaque_suffix_corruption_is_rejected(self):
        data = bytearray(self.firmware); data[-1] ^= 1
        with self.assertRaisesRegex(AssertionError, 'suffix preservation'): self.audit(data)


if __name__ == '__main__': unittest.main(verbosity=2)
