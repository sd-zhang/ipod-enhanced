"""Playlist cache invalidation equivalence and cost, executing native ARM.

Destructors are supplied ownership boundaries; index traversal and field clearing
execute actual native code. Exact-package release tests replace the build setup.
"""
import struct
import tempfile
import unittest
from pathlib import Path

from unicorn import UC_HOOK_CODE
from unicorn import arm_const as arm
from build import compose
from image import load_stock
from research_actions import Machine

QUEUE = 0x10040000
BASES = (0x174, 0x238, 0x2fc, 0x3c0, 0x494)
SPECIAL = {6: 0x488, 7: 0x484, 9: 0x48c, 24: 0x490}


class PlaylistCache(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(prefix='ipod55g-playlist-cache-')
        stock = load_stock(Path('iPod_25.1.3.ipsw'))
        cls.stock = stock.osos
        cls.image, cls.symbols, _ = compose(stock, Path(cls.directory.name))

    @classmethod
    def tearDownClass(cls): cls.directory.cleanup()

    def original(self):
        data = bytearray(self.image)
        struct.pack_into('<I', data, 0x1137c4, 0xe92d4070)
        for at in (0x938d8, 0x939d8, 0x105054, 0xa83e0, 0xff2dc, 0xa8f84, 0x93994,
                   0xd1dfc, 0x104fcc, 0x196218, 0xddffc, 0x15174c, 0x1ebe88, 0x1ea760):
            data[at:at+4] = self.stock[at:at+4]
        return bytes(data)

    def machine(self, image, values=None, callback=None):
        m = Machine(image)
        for offset, value in (values or {}).items(): m.write(QUEUE+offset, value)
        m.destroyed = []
        def destroy():
            m.destroyed.append((m.reg(0), m.reg(1)))
            if callback: callback(m, m.reg(0))
            return 0xface0123
        # Native 964ec/11460c/a7f9c wrappers execute; supply only heap release.
        m.hook(0x11ab70, destroy)
        return m

    def execute(self, m):
        count = [0]
        hook = m.cpu.hook_add(UC_HOOK_CODE,
                             lambda *args: count.__setitem__(0, count[0]+1))
        value = m.call(0x1137c4, QUEUE)
        m.cpu.hook_del(hook)
        return value, count[0]

    def helper_only(self):
        """r9-r19 behavior: the native entry reaches the helper directly."""
        from pomodoro_patch import branch
        data = bytearray(self.image)
        struct.pack_into('<I', data, 0x1137c4,
                         branch(0x1137c4, self.symbols['ipod55g_playlist_invalidate']))
        return bytes(data)

    def require_scan(self):
        if 'ipod55g_playlist_scan' not in self.symbols:
            self.skipTest('package predates the r20 empty-cache scan')

    def test_empty_scan_returns_zero_without_native_calls_or_writes(self):
        self.require_scan()
        # Index zero of each array and neighbouring fields are not owned.
        guards = {offset: 0xabad0000+offset for offset in (0, 8, 0x170, *BASES, 0x558, 0x5fc)}
        for values in ({}, guards):
            with self.subTest(guards=bool(values)):
                m = self.machine(self.image, values)
                before = bytes(m.cpu.mem_read(QUEUE, 0x600))
                leaf = []
                handle = m.cpu.hook_add(UC_HOOK_CODE, lambda *args: leaf.append(args[1]),
                                        begin=0x110208, end=0x110208)
                registers = [getattr(arm, f'UC_ARM_REG_R{i}') for i in range(4, 12)]
                seeds = [0xabba0000+i for i in range(8)]
                def seed(cpu, pc, size, context):
                    for register, value in zip(registers, seeds): cpu.reg_write(register, value)
                entry = m.cpu.hook_add(UC_HOOK_CODE, seed, begin=0x1137c4, end=0x1137c4)
                value, count = self.execute(m)
                m.cpu.hook_del(handle); m.cpu.hook_del(entry)
                self.assertEqual((value, m.destroyed, leaf), (0, [], []))
                self.assertEqual(bytes(m.cpu.mem_read(QUEUE, 0x600)), before)
                self.assertEqual([m.cpu.reg_read(r) for r in registers], seeds)
                self.assertLessEqual(count, 280 if 'ipod55g_wide_scan' in self.symbols else 305)
                reference = self.machine(self.helper_only(), values)
                old_value, old_count = self.execute(reference)
                self.assertEqual((old_value, reference.destroyed), (value, m.destroyed))
                self.assertEqual(bytes(reference.cpu.mem_read(QUEUE, 0x600)), before)
                self.assertLess(count, old_count*0.45, (old_count, count))

    def test_every_owned_word_reaches_the_helper_with_identical_effects(self):
        self.require_scan()
        guards = {offset: 0xabad0000+offset for offset in (0, 8, 0x170, *BASES, 0x558, 0x5fc)}
        slots = [base+4*index for index in range(1, 49) for base in BASES]+list(SPECIAL.values())
        self.assertEqual(len(slots), 244)
        helper = self.helper_only()
        for offset in slots:
            for value in (0x13000000+offset, 1, 0x80000000):
                with self.subTest(offset=hex(offset), value=hex(value)):
                    old = self.machine(helper, {**guards, offset: value})
                    new = self.machine(self.image, {**guards, offset: value})
                    (a, old_count), (b, new_count) = self.execute(old), self.execute(new)
                    self.assertEqual((a, old.destroyed), (b, new.destroyed))
                    self.assertEqual(new.destroyed, [(value, 4)])
                    self.assertEqual(bytes(old.cpu.mem_read(QUEUE, 0x600)),
                                     bytes(new.cpu.mem_read(QUEUE, 0x600)))
                    self.assertLessEqual(new_count-old_count, 300)

    def test_full_and_mutating_cleanup_match_the_helper_within_the_scan_cost(self):
        self.require_scan()
        slots = [base+4*index for index in range(1, 49) for base in BASES]+list(SPECIAL.values())
        helper = self.helper_only()
        full = {at: 0x13000000+at for at in slots}
        old, new = self.machine(helper, full), self.machine(self.image, full)
        (a, old_count), (b, new_count) = self.execute(old), self.execute(new)
        self.assertEqual((a, old.destroyed), (b, new.destroyed))
        self.assertEqual(len(new.destroyed), 244)
        self.assertLessEqual(new_count, old_count*1.10)
        first, second, later, special, earlier = range(0x13000000, 0x13000014, 4)
        def mutate(m, value):
            if value == first:
                m.write(QUEUE+0x238+3*4, second)
                m.write(QUEUE+0x174+5*4, later)
                m.write(QUEUE+0x490, special)
                m.write(QUEUE+0x174+1*4, earlier)
        old = self.machine(helper, {0x174+3*4: first}, mutate)
        new = self.machine(self.image, {0x174+3*4: first}, mutate)
        self.assertEqual(self.execute(old)[0], self.execute(new)[0])
        self.assertEqual(new.destroyed, old.destroyed)
        self.assertEqual(new.destroyed, [(first, 4), (second, 4), (later, 4), (special, 4)])
        self.assertEqual(new.read(QUEUE+0x174+1*4), earlier)

    def test_empty_playlist_skips_redundant_native_cleanup_work(self):
        counts = []
        for image in (self.original(), self.image):
            m = self.machine(image)
            value, count = self.execute(m)
            self.assertEqual(value, 0)
            self.assertEqual(m.destroyed, [])
            self.assertEqual(bytes(m.cpu.mem_read(QUEUE, 0x600)), bytes(0x600))
            counts.append(count)
        self.assertLess(counts[1], counts[0]*0.60, counts)

    def compare(self, values, callback=None):
        before = self.machine(self.original(), values, callback)
        after = self.machine(self.image, values, callback)
        a, _ = self.execute(before)
        b, _ = self.execute(after)
        self.assertEqual(a, b)
        self.assertEqual(before.destroyed, after.destroyed)
        self.assertEqual(bytes(before.cpu.mem_read(QUEUE, 0x600)),
                         bytes(after.cpu.mem_read(QUEUE, 0x600)))
        return after

    def test_every_cache_slot_releases_ownership_and_preserves_other_fields(self):
        guards = {offset: 0xabad0000+offset for offset in
                  (0, 8, 0x174, 0x238, 0x2fc, 0x3c0, 0x494, 0x558, 0x5fc)}
        slots = [base+4*index for index in range(1, 49) for base in BASES]
        slots += list(SPECIAL.values())
        for offset in slots:
            with self.subTest(offset=hex(offset)):
                value = 0x13000000+offset
                m = self.compare({**guards, offset: value})
                self.assertEqual(m.read(QUEUE+offset), 0)
                self.assertEqual(m.destroyed, [(value, 4)])
                for at, expected in guards.items():
                    self.assertEqual(m.read(QUEUE+at), expected)

    def test_populated_and_sparse_indexes_preserve_destructor_order(self):
        import random
        rng = random.Random(5508)
        slots = [base+4*index for index in range(1, 49) for base in BASES]
        slots += list(SPECIAL.values())
        for mask in ([True]*len(slots), *[[rng.randrange(4)==0 for _ in slots]
                                        for _ in range(32)]):
            values = {at: 0x13000000+at for at, present in zip(slots, mask) if present}
            m = self.compare(values)
            self.assertEqual(len(m.destroyed), len(values))
            self.assertTrue(all(m.read(QUEUE+at)==0 for at in values))

    def test_cleanup_mutation_is_seen_in_native_order(self):
        # Cleanup may change later fields. A whole-object snapshot or batching
        # would skip newly populated caches or clear an already-passed index.
        first, second, later, special, earlier = range(0x13000000, 0x13000014, 4)
        def mutate(m, value):
            if value == first:
                m.write(QUEUE+0x238+3*4, second)
                m.write(QUEUE+0x174+5*4, later)
                m.write(QUEUE+0x490, special)
                m.write(QUEUE+0x174+1*4, earlier)
        m = self.compare({0x174+3*4: first}, mutate)
        self.assertEqual(m.destroyed, [(first, 4), (second, 4), (later, 4), (special, 4)])
        self.assertEqual(m.read(QUEUE+0x174+1*4), earlier)

    def test_nonzero_callee_saved_registers_survive(self):
        m = self.machine(self.image, {0x494+48*4: 0x13000000})
        registers = [getattr(arm, f'UC_ARM_REG_R{i}') for i in range(4, 12)]
        values = [0xabba0000+i for i in range(8)]
        def seed(cpu, pc, size, context):
            for register, value in zip(registers, values): cpu.reg_write(register, value)
        handle = m.cpu.hook_add(UC_HOOK_CODE, seed, begin=0x1137c4, end=0x1137c4)
        value, _ = self.execute(m)
        m.cpu.hook_del(handle)
        self.assertEqual(value, 0xface0123)
        self.assertEqual([m.cpu.reg_read(r) for r in registers], values)

    def test_queue_clone_preserves_filters_order_selection_and_native_notifications(self):
        from test_actions_query_native import ActionsQueryNative
        from test_actions_native import QUEUE as SOURCE
        from research_actions import QUERY
        rows = [('Artist', 'Alpha'), ('Artist', 'Beta'), ('Other', 'Alpha'),
                ('Other', 'Gamma'), ('Artist', 'Alpha'), ('Other', 'Beta')]
        header, storage, selected, clones = 0x10041000, 0x10042000, 0x10043000, 0x10044000
        cases = [
            ('', 0, 0, 0, None), ('', 0, 0, 5, None), ('', 1, 0, 2, None),
            ('Alpha', 0, 0, 1, None), ('Alpha', 1, 0, 0, None),
            ('Missing', 0, 0, 0, None), ('', 0, 1, 2, None),
            ('', 0, 0, 2, 2),
        ]
        scenarios = [(*case, 1) for case in cases]
        scenarios.extend((album, reverse, 0, 1, None, 6)
                         for album in ('Alpha', 'Beta', 'Missing') for reverse in (0, 1))
        for album, reverse, shuffle, selected_row, fail_at, sort in scenarios:
            with self.subTest(album=album, reverse=reverse, shuffle=shuffle,
                              selected=selected_row, allocation_failure=fail_at, sort=sort):
                outcomes = []
                for image in (self.original(), self.image):
                    fixture = ActionsQueryNative()
                    fixture.image = image
                    m = fixture.vm()
                    entries = fixture.library(m, rows)
                    for i, entry in enumerate(entries):
                        m.write(entry+0x10, i+1)
                        # Skip-when-shuffling; selected row must still survive.
                        if i in (1, 2):
                            m.cpu.mem_write(m.read(entry+0x20)+0x8b, b'\x02')
                    m.call(0xb29b0, QUERY, 0)
                    if album:
                        m.cpu.mem_write(QUERY+0x628, struct.pack('<H', len(album))+album.encode('utf-16le'))
                    m.call(0xcc7a8, QUERY)
                    if sort == 6:
                        for entry in entries:
                            m.call(0x1142a8, QUERY, entry, SOURCE)
                        # The fast scan must stop before an uncached entry.
                        m.cpu.mem_write(entries[1]+0x1c, b'\0')
                    m.write(QUEUE+0xc, m.read(SOURCE+0xc))
                    m.write(QUEUE+8, storage)
                    m.write(QUEUE+0x28, header)
                    m.write(header, QUEUE)
                    # Same native notifier and query listener as construction.
                    self.assertEqual(m.call(0x941d8, QUEUE+0x30), 0)
                    self.assertEqual(m.call(0x94184, QUERY+0xca4, 0x110110, QUERY), 0)
                    self.assertEqual(m.call(0xa6b0c, QUEUE+0x30, QUERY+0xca4), 0)
                    allocations, notifications = [], []
                    def allocate():
                        self.assertEqual(m.reg(0), QUEUE)
                        index = len(allocations)
                        allocations.append(index)
                        if index == fail_at: return 0
                        at = clones+index*0x40
                        m.write(at, QUEUE)
                        m.write(at+0x10, 10000+index)
                        return at
                    m.hook(0xd1df0, allocate)
                    m.hook(0xb3ee0, lambda: 0)
                    def notify(cpu, pc, size, context):
                        notifications.append((m.reg(0), m.reg(1)))
                    handle = m.cpu.hook_add(UC_HOOK_CODE, notify, begin=0x110110, end=0x110110)
                    m.call(0x9388c, QUERY, SOURCE, sort, reverse, QUEUE, shuffle, selected_row, selected)
                    m.cpu.hook_del(handle)
                    order, node = [], m.read(header+0x20)
                    while node:
                        self.assertLess(len(order), len(rows))
                        order.append(m.read(node+0x18))
                        node = m.read(node+8)
                    count = struct.unpack('<H', m.cpu.mem_read(header+0x32, 2))[0]
                    self.assertEqual(count, len(order))
                    self.assertEqual(len(notifications), count)
                    self.assertTrue(all(event == 0x61706c69 for event, _ in notifications))
                    chosen = m.read(selected)
                    outcomes.append((order, m.read(chosen+0x18) if chosen else 0,
                                     notifications, bytes(m.cpu.mem_read(QUEUE, 0x600)),
                                     bytes(m.cpu.mem_read(header, 0x100)),
                                     bytes(m.cpu.mem_read(QUERY, 0xd30))))
                self.assertEqual(outcomes[0], outcomes[1])
                matching = [i+1 for i, row in enumerate(rows) if not album or row[1] == album]
                if reverse: matching.reverse()
                chosen_id = matching[selected_row] if selected_row < len(matching) else 0
                attempted = [ident for i, ident in enumerate(matching)
                             if not shuffle or i == selected_row or ident not in (2, 3)]
                expected = [ident for i, ident in enumerate(attempted) if i != fail_at]
                self.assertEqual(outcomes[1][0], expected)
                self.assertEqual(outcomes[1][1], chosen_id if chosen_id in expected else 0)

    def test_queue_lookup_uses_live_order_bounds_and_native_aliases(self):
        if 'ipod55g_queue_entry' not in self.symbols:
            self.skipTest('package predates r38')
        from research_actions import STACK
        header, order = QUEUE+0x1000, QUEUE+0x2000
        def run(image):
            m = Machine(image)
            m.write(QUEUE+4, 0x706c7374)
            m.write(QUEUE+0x28, header)
            m.write(header+0x30, 3 << 16)
            m.write(order+16, 10, 20, 30)
            m.write(QUEUE+0x2fc+4*4, order)
            values = []
            for sort in (1, 6, 9, 24, 48, 0x34):
                if sort <= 48:
                    m.write(QUEUE+0x2fc+4*sort, order)
                for reverse in (0, 1, 0x100):
                    for row in (0, 1, 2, 3, 0xffffffff):
                        for reg, val in zip((0, 1, 2, 3, 9), (QUEUE, sort, reverse, row, QUEUE)):
                            m.cpu.reg_write(getattr(arm, f'UC_ARM_REG_R{reg}'), val)
                        m.cpu.reg_write(arm.UC_ARM_REG_SP, STACK)
                        m.cpu.emu_start(0x938d8, 0x938dc, count=300)
                        self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_PC), 0x938dc)
                        self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_SP), STACK)
                        values.append(m.reg(0))
            return values
        expected = ([10, 20, 30, 0, 0] + [30, 20, 10, 0, 0] + [10, 20, 30, 0, 0])*6
        self.assertEqual(run(self.original()), expected)
        self.assertEqual(run(self.image), expected)

    def test_queue_delivery_rechecks_live_receivers_after_each_callback(self):
        if 'ipod55g_queue_notify' not in self.symbols:
            self.skipTest('package predates r38')
        sender, handle, array, callback = QUEUE+0x30, QUEUE+0x1000, QUEUE+0x1100, 0x10062000
        def send(target, count, change=None):
            m = Machine(self.image)
            m.write(sender, 0x4d536e64, 0, 0, 2, 0x61726179, 8, count)
            m.write(sender+0x28, handle)
            m.write(handle, array)
            for i in range(3):
                receiver = QUEUE+0x2000+0x100*i
                m.write(array+8*i, receiver, 0)
                m.write(receiver, 0x4d526376, 0)
                m.write(receiver+0x30, callback, 10+i)
            events = []
            def receive():
                sp = m.cpu.reg_read(arm.UC_ARM_REG_SP)
                events.append((tuple(m.reg(i) for i in range(4)), m.read(sp), m.read(sender+8)))
                if len(events) == 1:
                    if change == 'move': m.write(handle, array+16)
                    if change == 'disable': m.write(array+4, 1)
                    if change == 'remove': m.write(array, 0)
                    if change == 'shrink': m.write(sender+0x18, 0)
                    if change == 'generation': m.write(sender+12, 3)
                return 123
            m.hook(callback, receive)
            instructions = []
            m.cpu.hook_add(UC_HOOK_CODE, lambda *args: instructions.append(args[1]))
            result = m.call(target, sender, 0x61706c69, QUEUE, 0, 0)
            self.assertEqual(m.read(sender+8), 0)
            return (events, result, bytes(m.cpu.mem_read(QUEUE, 0x2400))), len(instructions)
        for count, change in ((0, None), (1, None), (2, None), (3, None), (2, 'move'),
                              (2, 'disable'), (2, 'remove'), (2, 'shrink'), (2, 'generation')):
            with self.subTest(count=count, change=change):
                stock, before = send(0xb2bc4, count, change)
                actual, after = send(self.symbols['ipod55g_queue_notify'], count, change)
                self.assertEqual(actual, stock)
                if count == 2 and not change:
                    self.assertEqual([event[1] for event in actual[0]], [11, 10])
                    self.assertLess(after, before)

    def test_song_start_fallbacks_and_cached_predicate(self):
        if 'ipod55g_pair_sort' not in self.symbols: self.skipTest('package predates r40')
        m = self.machine(self.image)
        calls = []
        def record():
            calls.append(tuple(m.reg(i) for i in range(4)))
            return 0x1234
        for at in (0xaddd8, 0xa7ed0): m.hook(at, record)
        for n, cmp, ctx in ((65536, 0xb65b0, 0), (24, 0xb65b4, 0), (24, 0xb65b0, 1)):
            args = QUEUE, n, cmp, ctx
            m.call(self.symbols['ipod55g_pair_sort'], *args)
            self.assertEqual(calls.pop(), args)
        m.call(self.symbols['ipod55g_clear_slot'], QUEUE+1, 64)
        self.assertEqual(calls.pop()[:2], (QUEUE+1, 64))
        for status in range(1, 256):
            m.write(QUEUE+0x1c, 0xabcd0000 | status)
            args = QUEUE+0x1000, QUEUE, QUEUE+0x2000
            result = m.call(self.symbols['ipod55g_cached_match'], *args)
            self.assertEqual(result, int(status == 1))
        self.assertFalse(calls)

    def test_predicate_cold_entry_preserves_native_writes_and_cost(self):
        if 'ipod55g_cached_match' not in self.symbols: self.skipTest('package predates r40')
        query, entry, owner, record = QUEUE+0x1000, QUEUE+0x2000, QUEUE, QUEUE+0x3000
        def run(target):
            m = self.machine(self.image)
            m.write(entry, owner)
            m.write(entry+0x20, record)
            count = [0]
            m.cpu.hook_add(UC_HOOK_CODE, lambda *_: count.__setitem__(0, count[0]+1))
            result = m.call(target, query, entry, owner)
            return (result, bytes(m.cpu.mem_read(owner, 0x4000))), count[0]
        old, new = run(0x1142a8), run(self.symbols['ipod55g_cached_match'])
        self.assertEqual(old[0], new[0])
        self.assertLessEqual(new[1], old[1])

    def test_reverse_index_exact_native_pairs_and_cost(self):
        if 'ipod55g_pair_sort' not in self.symbols: self.skipTest('package predates r40')
        import random
        rng = random.Random(55)
        source, result = QUEUE, QUEUE+0x10000
        vm = [self.machine(data) for data in (self.original(), self.image)]
        def run(m, keys, fail):
            n = len(keys)
            size = 16+8*n
            m.write(source+12, n, *keys)
            m.cpu.mem_write(result-8, b'\xa5'*(size+16))
            def allocate():
                self.assertEqual(m.reg(0), size)
                return 0 if fail else result
            m.hook(0xa8178, allocate)
            m.instruction_limit = 1000000
            count = [0]
            handle = m.cpu.hook_add(UC_HOOK_CODE, lambda *_: count.__setitem__(0, count[0]+1))
            address = m.call(0xff280, source)
            m.cpu.hook_del(handle)
            self.assertEqual(address, 0 if fail else result)
            return bytes(m.cpu.mem_read(result-8, size+16)), count[0]

        for n in (0, 1, 2, 15, 16, 17, 18, 31, 32, 129, 512):
            ordered = [0x11000000+i*64 for i in range(n)]
            shuffled = ordered.copy()
            rng.shuffle(shuffled)
            for keys in (ordered, ordered[::-1], shuffled, [1]*n,
                         [rng.randrange(7) for _ in ordered],
                         [rng.getrandbits(32) for _ in ordered]):
                with self.subTest(n=n, sample=keys[:3]):
                    old, new = [run(m, keys, False) for m in vm]
                    self.assertEqual(old[0], new[0])
                    if n == 512 and keys is ordered:
                        self.assertLess(new[1]*2, old[1])
        self.assertEqual(run(vm[0], ordered, True), run(vm[1], ordered, True))

    def test_fixed_pool_native_refills_clear_only_one_slot(self):
        if 'ipod55g_clear_slot' not in self.symbols: self.skipTest('package predates r40')
        # Run the actual fixed allocator including its free list and null return.
        pool, base = QUEUE, QUEUE+0x1000
        def run(image, stride):
            m = self.machine(image)
            m.write(pool, 0x46697841, stride, 25, 0)
            blocks, slots = [], []
            def allocate():
                self.assertEqual(m.reg(0), stride*25+36)
                if len(blocks) == 2: return 0
                address = base+len(blocks)*0x1000
                blocks.append(address)
                m.cpu.mem_write(address, b'\xa5'*0x1000)
                return address
            m.hook(0xa8178, allocate)
            count = [0]
            m.cpu.hook_add(UC_HOOK_CODE, lambda *_: count.__setitem__(0, count[0]+1))
            for _ in range(50):
                ptr = m.call(0xa8e8c, pool)
                self.assertEqual(bytes(m.cpu.mem_read(ptr, stride)), bytes(stride))
                slots.append(ptr)
                m.cpu.mem_write(ptr, b'\xcc'*stride)
            self.assertEqual(m.call(0xa8e8c, pool), 0)
            return (slots, bytes(m.cpu.mem_read(pool, 0x3000))), count[0]
        for stride in (32, 48, 64, 80):
            old, new = [run(im, stride) for im in (self.original(), self.image)]
            self.assertEqual(old[0], new[0])
            if stride == 64:
                self.assertLess(new[1]*3, old[1]*2)

    def test_track_listener_flags_and_live_changes(self):
        if 'ipod55g_track_event' not in self.symbols:
            self.skipTest('package predates r50')
        db, track = QUEUE, QUEUE+0x600
        s, handle, array = db+0x48, db+0x900, db+0xa00
        callback = 0x10062000

        def send(image, case):
            m = Machine(image)
            m.write(db+4, 0x74646174)
            m.write(db+0x18, 4)
            m.write(track, db)
            m.write(track+36, track+0x200)
            m.write(s, 0x4d536e64, 0, int(case == 'nested'), 19, 0x61726179, 8, 4)
            m.write(s+40, handle)
            m.write(handle, array)
            for i in range(4):
                q = QUEUE+0x1000+0x600*i
                m.write(array+8*i, q+0x64, 0)
                m.write(q+0x64, 0x4d526376, 0)
                m.write(q+0x94, 0xfc790, q)
                m.write(q+0x12c, 0x1000 if i%2 else 0)
                m.write(q+0x10c, 0x80 if case == 'pending' else 0x82)
            calls = []
            def receive():
                state = m.read(m.cpu.reg_read(arm.UC_ARM_REG_SP))
                calls.append((m.reg(0), m.reg(1), m.read(m.reg(2)+4), m.read(s+8), state))
                m.write(array+4, 1)
                m.write(QUEUE+0x1600+0x10c, 0x80)
                return 123
            m.hook(callback, receive)
            if case == 'custom':
                for i in (0, 2):
                    m.write(QUEUE+0x1094+0x600*i, callback)
            if case == 'disabled': m.write(QUEUE+0x1068, 1)
            if case == 'removed': m.write(array+4, 1)
            if case == 'unlinked': m.write(track+36, 0)
            if case == 'other context': m.write(QUEUE+0x1098, QUEUE+0x1600)
            visited = []
            m.cpu.hook_add(UC_HOOK_CODE, lambda *args: visited.append(1), begin=0xfc790, end=0xfc790)
            result = m.call(0xa838c, track, 0, 0, 0x2000 if case == 'other mask' else 0x1000)
            return (result, calls, bytes(m.cpu.mem_read(db, 0x3000))), len(visited)

        stock = self.original()
        for case in ('quiet', 'pending', 'other mask', 'custom', 'nested', 'disabled',
                     'removed', 'unlinked', 'other context'):
            with self.subTest(case=case):
                before, total = send(stock, case)
                after, visited = send(self.image, case)
                self.assertEqual(before[:2], after[:2])
                self.assertTrue(before[2] == after[2])
                self.assertEqual(visited, 0 if case == 'quiet' else total)
                if case == 'pending':
                    self.assertEqual(after[2][0x170c], 0x82)
                if case == 'custom':
                    self.assertEqual(len(after[1]), 1)
                    self.assertEqual(after[2][0x170c], 0x82)

    def test_songs_manager_creates_full_queue_before_playback(self):
        if 'ipod55g_songs_append' not in self.symbols: self.skipTest('package predates r45')
        from test_actions_query_native import ActionsQueryNative, DB
        from test_actions_native import QUEUE as source
        from research_actions import QUERY
        manager, service, vt, store = QUEUE, QUEUE+0x1000, QUEUE+0x2000, QUEUE+0x3000
        n = 40

        def run(image, row, custom, listeners=0, media=None):
            fixture = ActionsQueryNative()
            fixture.image = image
            m = fixture.vm()
            entries = fixture.library(m, [('Artist', 'Album')]*n)
            for index, entry in enumerate(entries):
                m.write(entry+16, index+1)
            # Two source entries refer to one record. Rank by clone identity.
            m.write(entries[22]+32, m.read(entries[21]+32))
            m.write(manager, vt, 0, QUERY)
            m.write(vt+8, vt+0x100)
            m.hook(vt+0x100, lambda: int(bool(m.read(manager+4))))
            m.write(QUERY+0xca0, service)
            m.write(source+12, DB)
            m.write(DB+4, 0x74646174, store)
            if listeners:
                # b4f8c marks the library ready. The queue shares that store
                # through 949b0 and a9388. Each clone now posts mtri.
                m.cpu.mem_write(store+3, b'\x01')
                m.instruction_limit = 2000000
            m.cpu.mem_write(DB+0x18, b'\x04')
            m.write(0x10821478, 20000)
            # Supply locks, old queue teardown, names, settings, history and heap.
            for addr in (0x19630c, 0xc9a84, 0xc9b58, 0xa3a44, 0x16799c, 0x1669f8, 0x1679b0,
                         0x17ca6c, 0x17ca8c, 0x17ca44, 0xb35cc, 0xb3658, 0x947f8, 0xb3e5c, 0xa4fc0):
                m.hook(addr, lambda: 0)
            m.hooks.pop(0xb79e0, None)
            m.hook(0xa00d0, lambda: 5)
            cursor = QUEUE+0x4000
            def alloc():
                nonlocal cursor
                slot = cursor
                cursor += (m.reg(0)+15) & ~15
                self.assertLess(cursor, QUEUE+0x10000)
                return slot
            def handle():
                nonlocal cursor
                slot = cursor
                cursor += 0x420
                self.assertLess(m.reg(0), 1024)
                m.write(slot, slot+32)
                return slot
            for addr in (0xa8180, 0xa8178): m.hook(addr, alloc)
            m.hook(0xa8114, handle)
            m.hook(0xa8264, lambda: 0)
            m.call(0xb29b0, QUERY, 0)
            m.call(0xcc7a8, QUERY)
            m.write(source+0x310, m.read(source+0x300))
            events = []
            def receive():
                self.assertEqual(m.reg(0), 0x61706c69)
                events.append(m.read(m.reg(1)+24))
                if len(events) == 1:
                    m.write(m.read(source+0x310)+20, *entries[:0:-1])
                return 0
            m.hook(vt+0x200, receive)
            self.assertEqual(m.call(0x941d8, DB+0x48), 0)
            self.assertEqual(m.call(0x94184, DB+0x7c, 0x102290, DB), 0)
            self.assertEqual(m.call(0x94184, QUERY+0xca4, vt+0x200 if custom else 0x110110, QUERY), 0)
            for i in range(listeners-1):
                p = 0x10060000 + i*0x600
                m.write(p+0x12c, 0x1000 if i % 2 else 0)
                self.assertEqual(m.call(0x94184, p+0x64, 0xfc790, p), 0)
                self.assertEqual(m.call(0xa6b0c, DB+0x48, p+0x64), 0)
            if media:
                # b2894(query, 1, 3) sets these masks for Music and clears the
                # cached results. Type 2 is a movie and 40 a TV show.
                only, never, types = media
                m.write(QUERY+0xc28, 0xffffffff, only, never)
                for index, entry in enumerate(entries):
                    m.cpu.mem_write(entry+0x1c, b'\0')
                    m.cpu.mem_write(m.read(entry+32)+0xb6, struct.pack('<H', types[index % len(types)]))
            # Native playlist creation, pool refill, filtered copy and selection.
            trace = []
            hook = m.cpu.hook_add(UC_HOOK_CODE, lambda cpu, pc, *_: trace.append(pc))
            self.assertEqual(m.call(0x1960b0, manager, QUERY, source, row, 0, 0, 0, 0), 1)
            m.cpu.hook_del(hook)
            dst = m.read(manager+4)
            if media:
                # Build the reverse table r45 leaves for its first consumer.
                m.call(0x9e57c, m.call(0x235a54, manager, 0), 1, 1)
                order = m.read(dst+0x300)
                return ([m.read(m.read(order+16+4*i)+24) for i in range(m.read(order+12))],
                        [m.cpu.mem_read(entry+0x1c, 1)[0] for entry in entries],
                        bytes(m.cpu.mem_read(QUEUE, cursor-QUEUE)), bytes(m.cpu.mem_read(DB, 0xb000)))
            self.assertEqual(m.read(manager+20), row)
            self.assertEqual(m.read(m.read(dst+0x300)+12), n)
            self.assertEqual(bool(m.read(dst+0x3c4)), image is not self.image)
            chosen = m.call(0x235a54, manager, row)
            self.assertEqual(m.read(chosen+24), n-row+1 if custom and row else row+1)
            if custom: self.assertEqual(events, [1]+list(range(n, 1, -1)))
            # The ordinary reverse lookup must still work on demand.
            self.assertEqual(m.call(0x9e57c, chosen, 1, 1), n-row-1)
            self.assertTrue(m.read(dst+0x3c4))
            if listeners:
                self.assertEqual(m.read(dst+8), store)
                self.assertEqual(trace.count(0xa83e0), trace.count(0x104edc))
                for i in range(listeners-1):
                    self.assertEqual(m.read(0x1006010c + i*0x600), 2 if i % 2 else 0)
            return (chosen, bytes(m.cpu.mem_read(QUEUE, cursor-QUEUE)),
                    bytes(m.cpu.mem_read(DB, 0xb000)),
                    bytes(m.cpu.mem_read(0x10060000, 0xc000))), trace.count(0x104edc)

        original = self.original()
        for row, custom in ((0, False), (22, False), (23, False), (24, False), (39, False), (4, True)):
            with self.subTest(row=row, custom=custom):
                before, old = run(original, row, custom)
                after, new = run(self.image, row, custom)
                self.assertEqual(before, after)
                self.assertEqual(old, n)
                self.assertEqual(new, n if custom else 2)
        if getattr(self, 'revision', 51) >= 51:
            # Before r51 a cold fast path ignored the media masks.
            for types in ((1,), (1, 1, 1, 2), (1, 1, 1, 0x40), (0, 2, 1), (2, 1, 1), (4, 8, 0x20, 1, 0x100), (2,)):
                for only, never in ((0x12d, 2), (0, 2), (0x12d, 0), (1, 0), (0, 0)):
                    # Entries 21 and 22 share one track, which keeps the later type.
                    kinds = [types[(22 if i == 21 else i) % len(types)] for i in range(n)]
                    allowed = [not t or not ((only and not t & only) or t & never) for t in kinds]
                    first = next((i for i in range(n) if allowed[i]), None)
                    if first is None: continue
                    with self.subTest(types=types, only=only, never=never):
                        before = run(original, first, False, media=(only, never, types))
                        after = run(self.image, first, False, media=(only, never, types))
                        self.assertEqual(before[0], [i+1 for i in range(n) if allowed[i]])
                        self.assertEqual(before, after)
        if getattr(self, 'revision', 50) >= 50:
            for listeners, custom in ((1, False), (3, False), (32, False), (3, True)):
                with self.subTest(listeners=listeners, custom=custom):
                    before, old = run(original, 22, custom, listeners)
                    after, new = run(self.image, 22, custom, listeners)
                    self.assertEqual(before, after)
                    self.assertEqual(old, n)
                    self.assertEqual(new, n if custom else 2)

    def test_song_slot_matches_native_refill_reuse_and_failure(self):
        if 'ipod55g_song_slot' not in self.symbols: self.skipTest('package predates r44')
        pool = QUEUE+0x600
        def run(image, stride):
            m = self.machine(image)
            m.write(QUEUE+0x24, pool)
            m.write(pool, 0x46697841, stride, 4, 0)
            blocks = iter((QUEUE+0x1000, QUEUE+0x2000, 0))
            ids = iter(range(1, 9))
            m.hook(0xa8178, lambda: next(blocks))
            m.hook(0xa01e8, lambda: next(ids))
            m.cpu.mem_write(QUEUE+0x1000, b'\xa5'*0x2000)
            slots = [m.call(0xd1df0, QUEUE) for _ in range(9)]
            self.assertEqual(slots[-1], 0)
            for ident, ptr in enumerate(slots[:-1], 1):
                self.assertEqual((m.read(ptr), m.read(ptr+16)), (QUEUE, ident))
            return slots, bytes(m.cpu.mem_read(QUEUE, 0x3000))
        for stride in (48, 64, 80):
            self.assertEqual(run(self.original(), stride), run(self.image, stride))

    def test_sorted_ids_preserve_order_guards_and_lock_calls(self):
        order = QUEUE + 0x1000
        def run(image, ids):
            m = self.machine(image)
            locks, sorts = [], []
            for pc in (0xa7200, 0xb9f20):
                m.hook(pc, lambda pc=pc: locks.append((pc, m.reg(0))) or 0)
            m.cpu.hook_add(UC_HOOK_CODE, lambda *args: sorts.append(args[1]),
                           begin=0xadc20, end=0xadc20)
            n = len(ids)
            entries = [QUEUE + 0x2000 + i*64 for i in range(n)]
            for ptr, key in zip(entries, ids):
                m.write(ptr+16, key)
            m.write(order, 0, n, n*4+20, n, *entries, 0xfeedabcd)
            m.call(0xddf94, QUEUE, order, 4)
            return bytes(m.cpu.mem_read(order-4, 4*n+24)), locks, bool(sorts)

        original = self.original()
        for ids in ([1, 2], [0, 0x7fffffff, 0x80000000, 0xffffffff],
                    [2, 1], [0xffffffff, 0], [1, 2, 2], list(range(40))[::-1],
                    [*range(40), 0], [*range(40), 39], list(range(40))):
            with self.subTest(ids=ids):
                expected = run(original, ids)
                actual = run(self.image, ids)
                self.assertTrue(expected[2])
                self.assertEqual(actual[:2], expected[:2])
                self.assertEqual(actual[2], any(a >= b for a, b in zip(ids, ids[1:])))

    def test_patch_rejects_changed_native_profile_or_bad_target(self):
        import playlist_cache
        for at in (0x1137c4, 0x1137ec, 0x110208, 0x110274, 0x1102f0, 0x110304,
                   0x938d8, 0x939d8, 0x105054, 0xeae38, 0x10f49c, 0xb2c78, 0xfc388, 0xe4984,
                   0xddffc, 0x115aac, 0x10fff0, 0x2aa3e8, 0x10d40c, 0x10ff8c,
                   0x15174c, 0x16b0a0, 0x1ebe88, 0x1ecfcc, 0x1ea760, 0x28286c,
                   0x196218, 0x1961b0, 0x102290, 0x110124, 0x112148, 0x116690, 0xb3f14,
                   0x1059dc, 0xd1dfc, 0xd6704, 0x9e418,
                   0xff2dc, 0xb65b8, 0xadf20, 0xa8f84, 0xa7ee4, 0x93994, 0x1145cc):
            image = bytearray(self.original())
            image[at] ^= 1
            before = bytes(image)
            with self.subTest(address=hex(at)), self.assertRaises(ValueError):
                playlist_cache.apply(image, self.symbols)
            self.assertEqual(image, before)
        for at, name, _ in playlist_cache.QUEUE_CALLS + playlist_cache.START_CALLS:
            if name not in self.symbols: continue
            with self.subTest(symbol=name), self.assertRaises(ValueError):
                playlist_cache.apply(bytearray(self.original()), {**self.symbols, name: at})
        for name, size in (('ipod55g_playlist_invalidate', 644), ('ipod55g_playlist_scan', 1112)):
            if name not in self.symbols: continue
            # Below the extension, misaligned, past the image, and one word short.
            for target in (0, 0x7358c1, len(self.image), len(self.image)-size+4):
                symbols = {**self.symbols, name: target}
                with self.subTest(symbol=name, target=hex(target)), self.assertRaises(ValueError):
                    playlist_cache.apply(bytearray(self.original()), symbols)


if __name__ == '__main__': unittest.main(verbosity=2)
