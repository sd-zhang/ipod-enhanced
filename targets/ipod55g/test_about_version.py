"""Native About Version text and independent packaged-resource corruption checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
import struct
import unittest
import hashlib
import json
from io import BytesIO
from PIL import ImageFont

from actions import records
from build import build, compose
from image import load_stock, resources, word
import verify_package
from research_actions import Machine, Widgets, UI, OUT


def about_font():
    # Exact stock RSRC font, including its embedded 18px bitmap strike.
    font = load_stock(Path('iPod_25.1.3.ipsw')).firmware[0xace800:0xaed63c]
    assert hashlib.sha256(font).hexdigest() == 'e4759a70e7b07cac1840b6908de575e14fd23021d84881844b44458de01ccd18'
    return ImageFont.truetype(BytesIO(font), 18)


class AboutWidgets(Widgets):
    """Native factory/layout; disk fonts and glyph measurement are supplied.

    FreeType measures the exact stock 18px font. This is a text-fit check, not
    execution of Apple's glyph rasterizer or a physical display observation.
    """
    def __init__(self, image):
        super().__init__(image)
        self.font = about_font()
        for address in (0xa09b0, 0xa0bcc, 0xa0c00, 0x25aa40, 0x226000):
            self.hook(address, lambda: 0)
        self.call(0x25e844)
        self.hook(0x21f418, lambda: self.addresses.get(
            (0x53747220, self.reg(1)), self.addresses.get((0x53747220, self.reg(1)|0xffff0000), 0)))
        self.hook(0x21aad0, lambda: 0)  # No raster surface is used by this layout fixture.
        self.hook(0x2108d0, lambda: round(self.font.getlength(self.string(self.reg(1)))))

    def string(self, address):
        return bytes(self.cpu.mem_read(address, 256)).split(b'\0', 1)[0].decode('utf-8')

    def tree(self):
        groups = resources(self.image)
        at, size = groups['View'][0x5e15]
        # Construct the text content in the native container template, with its
        # About scroll viewport supplied by the enclosing screen boundary.
        root = bytearray(next(row for row in records(self.image[at:at+size]) if word(row, 12) == 0x5fd9))
        struct.pack_into('<I', root, 12, 0x5fdc)
        root = self.construct(bytes(root))
        self.write(root+0x58, 0, 0, 216, 320)
        children = [self.read(self.read(root+0x80)+4*i) for i in range(self.read(root+0x7c))]
        for child in children:
            self.call(0x24402c, child)  # Stock intrinsic text-size update.
            self.call(0x21a5e4, child, OUT)
            self.cpu.mem_write(child+0x58, bytes(self.cpu.mem_read(OUT, 16)))
        return root, children

EVIDENCE = Path('build/ipod55g-about-tests')


class AboutVersion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock = load_stock(Path('iPod_25.1.3.ipsw')).osos
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            cls.image, cls.symbols, _ = compose(load_stock(Path('iPod_25.1.3.ipsw')), Path(directory))

    def shown(self):
        # verify_release.py sets `revision` from the audited package; a build
        # made here always carries this tree's own revision.
        from about_version import REVISION
        return getattr(self, 'revision', REVISION)

    def text(self): return f'1.3 / r{self.shown()}'

    def test_build_contains_revision_in_the_native_version_value(self):
        at, size = resources(self.image)['View'][0x5fdc]
        rows = records(self.image[at:at+size])
        value = rows[11]
        self.assertEqual((word(value, 12), word(value, 16), struct.unpack_from('<H', value, 84)[0]),
                         (0, 0xffffffff, 0x7141))
        at, size = resources(self.image)['Str '][0x7141]
        self.assertEqual(self.image[at:at+size], self.text().encode('ascii')+b'\0')

    def test_independent_package_audit_accepts_exact_display_contract(self):
        self.assertTrue(hasattr(verify_package, 'audit_about_version'), 'missing independent About audit')
        result = verify_package.audit_about_version(self.stock, self.image, required=True)
        self.assertEqual(result, {'revision': self.shown(), 'text': self.text(), 'native_view': '0x5fdc',
                                  'stock_version_getter_preserved': True})

    def test_native_factory_resolves_revision_with_stock_layout_and_font(self):
        machine = AboutWidgets(self.image)
        for _ in range(2):
            _, children = machine.tree()
            self.assertEqual(len(children), 21)
            value, label = children[11:13]
            self.assertEqual(machine.string(machine.read(value+0xc4)), self.text())
            self.assertEqual(machine.string(machine.read(label+0xc4)), 'Version')
            self.assertEqual(struct.unpack('<4i', machine.cpu.mem_read(value+0x58, 16)), (144, 249, 168, 313))
            self.assertEqual(struct.unpack('<4i', machine.cpu.mem_read(label+0x58, 16)), (144, 6, 168, 248))
            self.assertEqual(machine.font.getlength(self.text()), 64)
            self.assertLess(6+machine.font.getlength('Version'), 249)
        self.assertEqual(machine.debug, [])

    def test_native_apple_version_getter_remains_unchanged(self):
        for image in (self.stock, self.image):
            machine = Machine(image)
            machine.write(0x1081da28, 1)  # Native string-lock initialization completed at boot.
            machine.hook(0x193090, lambda: 0)  # Settings service is unrelated to this property.
            self.assertEqual(machine.call(0x1e804c, UI, 0x53747220, 0x63f8, OUT), 1)
            self.assertEqual(bytes(machine.cpu.mem_read(machine.read(OUT), 4)), b'1.3\0')

    def test_installer_rejects_modified_view_getter_or_collision_without_mutation(self):
        from about_version import resource_updates
        from layout import extend_resources
        at, _ = resources(self.stock)['View'][0x5fdc]
        for offset in (at+4+11*96+12, at+4+12*96+84, 0x9ee94):
            image = bytearray(self.stock); image[offset] ^= 1
            before = bytes(image)
            with self.subTest(offset=hex(offset)), self.assertRaises(ValueError): resource_updates(image)
            self.assertEqual(image, before)
        image = bytearray(self.stock)
        extend_resources(image, {'Str ': {0x7141: b'occupied\0'}})
        before = bytes(image)
        with self.assertRaisesRegex(ValueError, 'collision'): resource_updates(image)
        self.assertEqual(image, before)

    def test_audit_rejects_changed_revision_binding_layout_and_native_getter(self):
        groups = resources(self.image)
        at, _ = groups['View'][0x5fdc]
        text, _ = groups['Str '][0x7141]
        for offset in (at+1072, at+1076, at+1144, at+1060+44, at+4+12*96+84, text+8, 0x9ee94):
            image = bytearray(self.image); image[offset] ^= 1
            with self.subTest(offset=hex(offset)), self.assertRaisesRegex(AssertionError, 'About'):
                verify_package.audit_about_version(self.stock, image, required=True, revision=self.shown())

    def test_legacy_images_are_optional_and_required_revision_rejects_missing_patch(self):
        self.assertIsNone(verify_package.audit_about_version(self.stock, self.stock))
        with self.assertRaisesRegex(AssertionError, 'missing About revision'):
            verify_package.audit_about_version(self.stock, self.stock, required=True)


class AboutManifest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        cls.directory = TemporaryDirectory(dir=EVIDENCE)
        cls.candidate = Path(cls.directory.name)/'candidate.ipsw'
        cls.manifest = build(Path('iPod_25.1.3.ipsw'), cls.candidate)

    @classmethod
    def tearDownClass(cls): cls.directory.cleanup()

    def test_manifest_revision_matches_the_exact_packaged_display(self):
        result = verify_package.verify(self.candidate, Path('iPod_25.1.3.ipsw'))
        self.assertEqual(self.manifest['enhanced_revision'], result['about_version']['revision'])
        self.assertEqual(self.manifest['about_version'], result['about_version']['text'])

    def test_release_suite_selects_about_tests_only_for_patched_packages(self):
        from verify_release import about_test_cases
        legacy = verify_package.verify(
            Path('build/ipod55g-oemplus-r18-attempt-01/iPod_25.1.3-oemplus-r18.ipsw'),
            Path('iPod_25.1.3.ipsw'))
        current = verify_package.verify(self.candidate, Path('iPod_25.1.3.ipsw'))
        self.assertEqual(about_test_cases(legacy), ())
        self.assertEqual([case.__name__ for case in about_test_cases(current)], ['AboutVersion'])

    def test_scan_shipped_under_an_older_revision_label_is_rejected(self):
        # A complete, self-consistent package that carries the r20 queue scan
        # but displays and declares r19 must fail the scan/revision binding.
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=19, VERSION_TEXT='1.3 / r19'):
                manifest = build(Path('iPod_25.1.3.ipsw'), candidate)
            self.assertEqual((manifest['enhanced_revision'], manifest['about_version']), (19, '1.3 / r19'))
            with self.assertRaisesRegex(AssertionError, 'playlist scan revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_disk_hold_shipped_under_the_r20_label_is_rejected(self):
        # r20 is a valid label and carries the queue scan, but not the r22 disk hold.
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=20, VERSION_TEXT='1.3 / r20'):
                manifest = build(Path('iPod_25.1.3.ipsw'), candidate)
            self.assertEqual((manifest['enhanced_revision'], manifest['about_version']), (20, '1.3 / r20'))
            with self.assertRaisesRegex(AssertionError, 'disk hold revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_read_ahead_skip_shipped_under_the_r22_label_is_rejected(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=22, VERSION_TEXT='1.3 / r22'):
                manifest = build(Path('iPod_25.1.3.ipsw'), candidate)
            self.assertEqual((manifest['enhanced_revision'], manifest['about_version']), (22, '1.3 / r22'))
            with self.assertRaisesRegex(AssertionError, 'read-ahead skip revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_every_check_disk_hold_shipped_under_the_r23_label_is_rejected(self):
        # r23 is a valid label, but its hold votes once per track and keeps a state word.
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=23, VERSION_TEXT='1.3 / r23'):
                manifest = build(Path('iPod_25.1.3.ipsw'), candidate)
            self.assertEqual((manifest['enhanced_revision'], manifest['about_version']), (23, '1.3 / r23'))
            with self.assertRaisesRegex(AssertionError, 'disk hold vote revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_r25_hold_and_read_ahead_shipped_under_the_r24_label_are_rejected(self):
        # r24 is a valid label for a stateless hold, but not for the reuse gate, the cached-start test or the ID3 read-ahead.
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=24, VERSION_TEXT='1.3 / r24'):
                manifest = build(Path('iPod_25.1.3.ipsw'), candidate)
            self.assertEqual((manifest['enhanced_revision'], manifest['about_version']), (24, '1.3 / r24'))
            with self.assertRaisesRegex(AssertionError, 'start gate revision|(disk hold|read-ahead skip) form revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_r26_actions_guard_cannot_ship_under_the_r25_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=25, VERSION_TEXT='1.3 / r25'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'Actions target revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_r27_queue_cannot_ship_under_the_r26_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=26, VERSION_TEXT='1.3 / r26'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'Playing Next revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_r28_timer_cannot_ship_under_the_r27_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=27, VERSION_TEXT='1.3 / r27'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'Sleep Timer revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_r29_indicator_cannot_ship_under_the_r28_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=28, VERSION_TEXT='1.3 / r28'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'Sleep indicator revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_recent_albums_cannot_ship_under_the_r30_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=30, VERSION_TEXT='1.3 / r30'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'Recently Added revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_queue_listeners_cannot_ship_under_the_r49_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=49, VERSION_TEXT='1.3 / r49'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'queue listener revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_usb_artwork_cannot_ship_under_the_r48_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=48, VERSION_TEXT='1.3 / r48'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'USB artwork revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_usb_resume_cannot_ship_under_the_r47_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=47, VERSION_TEXT='1.3 / r47'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'USB resume revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_music_refresh_cannot_ship_under_the_r46_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=46, VERSION_TEXT='1.3 / r46'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'Music refresh revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_sorted_id_changes_cannot_ship_under_the_r45_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=45, VERSION_TEXT='1.3 / r45'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'sorted ID revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_songs_changes_cannot_ship_under_the_r44_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=44, VERSION_TEXT='1.3 / r44'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'Songs revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_song_opening_changes_cannot_ship_under_the_r43_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=43, VERSION_TEXT='1.3 / r43'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'song opening revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_text_and_listener_changes_cannot_ship_under_the_r42_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=42, VERSION_TEXT='1.3 / r42'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'text and listener revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_render_and_list_changes_cannot_ship_under_the_r41_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=41, VERSION_TEXT='1.3 / r41'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'render and list revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_repaint_cannot_ship_under_the_r40_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=40, VERSION_TEXT='1.3 / r40'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'slide repaint revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_song_start_changes_cannot_ship_under_the_r39_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=39, VERSION_TEXT='1.3 / r39'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'song start revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_list_handler_changes_cannot_ship_under_the_r38_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=38, VERSION_TEXT='1.3 / r38'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'list handler revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_queue_changes_cannot_ship_under_the_r37_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=37, VERSION_TEXT='1.3 / r37'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'queue revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_ui_changes_cannot_ship_under_the_r36_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=36, VERSION_TEXT='1.3 / r36'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'UI revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_artwork_changes_cannot_ship_under_the_r35_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=35, VERSION_TEXT='1.3 / r35'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'artwork revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_bitmap_changes_cannot_ship_under_the_r34_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=34, VERSION_TEXT='1.3 / r34'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'bitmap revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_render_changes_cannot_ship_under_the_r33_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=33, VERSION_TEXT='1.3 / r33'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'render revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_disc_ending_cannot_ship_under_the_r32_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=32, VERSION_TEXT='1.3 / r32'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'End of Disc revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_full_sleep_labels_cannot_ship_under_the_r31_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=31, VERSION_TEXT='1.3 / r31'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'Sleep label revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_r30_album_scan_cannot_ship_under_the_r29_label(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'mislabelled.ipsw'
            with patch.multiple(about_version, REVISION=29, VERSION_TEXT='1.3 / r29'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'Album scan revision'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_withdrawn_r21_label_is_not_accepted(self):
        from unittest.mock import patch
        import about_version
        with TemporaryDirectory(dir=EVIDENCE) as directory:
            candidate = Path(directory)/'r21-label.ipsw'
            with patch.multiple(about_version, REVISION=21, VERSION_TEXT='1.3 / r21'):
                build(Path('iPod_25.1.3.ipsw'), candidate)
            with self.assertRaisesRegex(AssertionError, 'About revision string contract'):
                verify_package.verify(candidate, Path('iPod_25.1.3.ipsw'))

    def test_wrong_or_missing_manifest_revision_is_rejected(self):
        path = self.candidate.with_suffix('.artifacts')/'build.json'
        original = path.read_bytes()
        for key, value in (('enhanced_revision', 18), ('enhanced_revision', '19'),
                           ('enhanced_revision', None), ('about_version', '1.3 / r18'),
                           ('about_version', None)):
            try:
                manifest = dict(self.manifest)
                if value is None: del manifest[key]
                else: manifest[key] = value
                path.write_text(json.dumps(manifest))
                with self.subTest(key=key, value=value), self.assertRaisesRegex(AssertionError, 'About'):
                    verify_package.verify(self.candidate, Path('iPod_25.1.3.ipsw'))
            finally:
                path.write_bytes(original)


if __name__ == '__main__': unittest.main(verbosity=2)
