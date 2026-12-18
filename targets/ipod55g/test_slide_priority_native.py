"""5.5G slide loan on Apple's kernel, message loop and slide routines.

The kernel services, ready list, mutex inheritance and every extension byte
execute. The fixture supplies task bodies, interrupts, the clock, decoded
slot states and Music handlers. It cannot measure time on a device.
"""
import random
import struct
import tempfile
import unittest
from pathlib import Path

from build import compose
from image import load_stock
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_MODE_ARM, Uc
from unicorn import arm_const as arm

TCB, MUTEX = 0x1087198c, 0x108ad83c
STOP, SP = 0xfffff0, 0x10ff0000
UI, OTHER, MP3, AAC, PCM, WORKER = 2, 3, 4, 5, 6, 7
MP3_TASK, AAC_TASK = 0x149ee078, 0x149edfd4
OUTPUT, RING, SLOTS = 0x149388b0, 0x10e00000, 0x10e00100
MUSIC, QUERY, PREFS, PLAYER = 0x10e10000, 0x10e11000, 0x10e12000, 0x10e14000
CLOCK, TRANSITION, TASKS, APP = 0x60005010, 0x10e20000, 0x10e70000, 0x10e50000
MUSIC_UI = 0x1081da18
REFRESH, LIMITS = 0x63800026, 0x63800027
CONTEXTS, POOL, NODES = 0x10e71000, 0x1081e0fc, 0x10e72000
REGS = [getattr(arm, f'UC_ARM_REG_R{i}') for i in range(13)] + [arm.UC_ARM_REG_LR]


class Kernel:
    """Tasks are created and started by Apple's own kernel services."""

    def __init__(self, image, symbols):
        self.symbols = symbols
        self.hooks, self.halt = {}, None
        c = self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        c.mem_map(0, 0x1000000)
        c.mem_write(0, image)
        c.mem_map(0x10000000, 0x5000000)
        c.mem_map(0x40000000, 0x40000)
        c.mem_map(0x60000000, 0x10000)
        c.mem_write(0x10700000, image[0x700000:])
        c.hook_add(UC_HOOK_CODE, self.dispatch)
        # The OS runs from address 0, so a write through a null pointer lands there.
        self.low = []
        c.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, access, at, size, value, context: self.low.append(hex(at)),
                   begin=0, end=0xffffff)
        self.raw(0x2857f0)
        self.write(0x1081db08, 0x108ad450, 0x108ad450)  # empty signal ring
        for task, priority in ((UI, 52), (MP3, 7), (AAC, 7), (PCM, 6), (WORKER, 49), (OTHER, 52)):
            at = self.tcb(task)
            self.write(at + 0x1c, 0x100, task)
            self.kernel(0x16, 0, task, priority, 0x10c00000 + 0x1000 * task, 0x1000, 0x1000)
        self.kernel(0x15, 0, UI)
        for at, task in ((MP3_TASK, MP3), (AAC_TASK, AAC)):
            self.write(at + 4, task, 7)
            self.byte(at + 21, 1)
        self.write(0x1081da18, MUSIC)
        self.write(MUSIC + 0x1c, QUERY)
        self.write(QUERY + 0xca0, PREFS)
        self.write(PREFS + 4, PLAYER)
        self.write(PLAYER + 0x2a4, 0x10e30000)
        self.write(MUSIC + 0xc, TASKS + 16 * UI)
        self.hook(0xd6aac, lambda: TASKS + 16 * self.ready()[0])
        self.codec(10)
        self.play(10000, 200000)
        self.write(OUTPUT + 0x5c, RING)
        self.write(RING + 0x1c, 16)
        self.write(RING + 0x30, SLOTS)
        self.level(16)
        # Apple's start and stop execute. Drawing, the clock and both views are
        # supplied, and the drawing lock records its holder.
        self.lock = None
        self.hook(0xd6a64, lambda: setattr(self, 'lock', self.ready()[0]))
        self.hook(0xd6afc, lambda: setattr(self, 'lock', None))
        for at in (0x151c98, 0x2021d4, 0xccebc, 0x151694, 0x2028fc, 0x10e33100):
            self.hook(at, lambda: 0)
        for offset, view in ((0xe4, 0x10e31000), (0x108, 0x10e32000)):
            self.write(TRANSITION + offset, view)
            self.write(view, 0x10e33000)
        self.write(0x10e33000 + 0x9c, 0x10e33100)
        self.write(APP + 8, APP + 0x100)

    def read(self, at): return struct.unpack('<I', self.cpu.mem_read(at, 4))[0]
    def write(self, at, *v): self.cpu.mem_write(at, struct.pack(f'<{len(v)}I', *(x & 0xffffffff for x in v)))
    def byte(self, at, v): self.cpu.mem_write(at, bytes([v]))
    def reg(self, n): return self.cpu.reg_read(REGS[n])
    def hook(self, at, f): self.hooks[at] = f

    def dispatch(self, cpu, pc, size, context):
        # A cached translation can run past emu_start's own end address.
        if pc == self.halt:
            cpu.emu_stop()
        elif pc in self.hooks:
            value = self.hooks[pc]()
            if value is not None:
                cpu.reg_write(REGS[0], value & 0xffffffff)
            cpu.reg_write(arm.UC_ARM_REG_PC, cpu.reg_read(arm.UC_ARM_REG_LR))

    def raw(self, pc, *args, until=STOP, sp=SP):
        c = self.cpu
        c.reg_write(arm.UC_ARM_REG_CPSR, 0x13)
        c.reg_write(arm.UC_ARM_REG_SP, sp)
        c.reg_write(arm.UC_ARM_REG_LR, STOP)
        for register, value in zip(REGS, args):
            c.reg_write(register, value & 0xffffffff)
        self.run(pc, until)
        return self.reg(0)

    def run(self, pc, until):
        self.halt = until
        self.cpu.emu_start(pc, until, count=200000)
        self.halt = None
        assert self.cpu.reg_read(arm.UC_ARM_REG_PC) == until, hex(self.cpu.reg_read(arm.UC_ARM_REG_PC))
        assert not self.low, f'writes into the OS image at {self.low}'

    def kernel(self, *request):
        """Enter 27f5f0 as 84678 does and stop before it resumes a task."""
        self.write(0x10f00000, *request, *[0] * (14 - len(request)))
        self.write(0x10f10004, 0x10f00000)
        c = self.cpu
        c.reg_write(arm.UC_ARM_REG_CPSR, 0x13)
        c.reg_write(arm.UC_ARM_REG_SP, SP - 0x1000)
        c.reg_write(arm.UC_ARM_REG_LR, 0x8467c)
        c.reg_write(REGS[0], 0x10f10000)
        self.halt = 0x8467c
        c.emu_start(0x27f5f0, 0x8467c, count=200000)
        self.halt = None
        assert c.reg_read(arm.UC_ARM_REG_PC) == 0x8467c
        return self.read(0x10f00004)

    def call(self, name, *args):
        return self.raw(self.symbols['ipod55g_' + name], *args)

    def tcb(self, task): return TCB + 60 * task
    def priority(self, task): return self.read(self.tcb(task) + 0x24)

    def ready(self):
        tasks, at = [], self.read(0x1081db00)
        while at and len(tasks) < 10:
            tasks.append((at - TCB) // 60)
            at = self.read(at)
        return tasks

    def play(self, elapsed, length, state=1):
        self.write(PLAYER + 0x2768, state)
        self.write(PLAYER + 0x2778, elapsed)
        self.write(PLAYER + 0x2998, length)

    def level(self, n, waiting=8, rest=3):
        for i in range(16):
            self.byte(SLOTS + 28 * i + 16, waiting if i < n else rest)

    def codec(self, value): self.byte(0x14939f60 + 0x2e34, value)
    def active(self): return self.cpu.mem_read(TRANSITION + 0xb0, 1)[0]

    def begin(self, sp=SP):
        """Present a prepared transition to Apple's start routine."""
        self.byte(TRANSITION + 0xb0, 1)
        self.byte(0x1082320d, 1)
        self.write(0x10823210, TRANSITION)
        return self.raw(0x202c88, APP, sp=sp)

    def end(self, sp=SP): return self.raw(0x202100, TRANSITION, sp=sp)
    def end_elsewhere(self): return self.end(SP - 0x4000)

    def others(self):
        return [(t, self.priority(t)) for t in (MP3, AAC, PCM, OTHER, WORKER)]

    def elsewhere(self, action):
        """Run an action in a task that preempts whatever is running."""
        self.kernel(0x1b, 0, OTHER, 1)
        self.kernel(0x15, 0, OTHER)
        assert self.ready()[0] == OTHER
        action()
        self.kernel(0x1b, 0, OTHER, 60)
        assert self.ready()[0] == UI

    def interrupt(self, step, action, other=None, late=False):
        """Pause action before its step-th instruction and cancel the slide.

        Apple's start and stop, the extension and the priority call can all be
        interrupted. A canceller that meets the interface's drawing lock waits
        for it. It then finishes at the unlock, or late, once action is done."""
        count, saved = 0, None

        def watch(cpu, pc, size, context):
            nonlocal count, saved
            if not any(low <= pc < high for low, high in self.interruptible()):
                return
            if count == step and saved is None:
                saved = pc
                cpu.emu_stop()
            count += 1

        hook = self.cpu.hook_add(UC_HOOK_CODE, watch)
        try:
            action()
        except AssertionError:
            if saved is None:
                raise
        finally:
            self.cpu.hook_del(hook)
        if saved is None:
            return False
        self.cpu.reg_write(arm.UC_ARM_REG_PC, saved)
        context = self.cpu.context_save()
        waiting = other is None and self.lock == UI and self.active()
        if waiting:
            parked = None

            def park():
                nonlocal parked
                self.raw(0x202100, TRANSITION, sp=SP - 0x4000, until=0x202124)
                parked = self.cpu.context_save()
            self.elsewhere(park)
            if not late:
                unlocked = 0x20214c if 0x202100 <= saved < 0x2021cc else 0x202cfc
                self.resume(context, saved, unlocked)
                context, saved = self.cpu.context_save(), unlocked
                self.elsewhere(lambda: self.resume(parked, 0x202124, STOP))
        else:
            other() if other else self.elsewhere(self.end_elsewhere)
        self.resume(context, saved, STOP)
        if waiting and late:
            self.elsewhere(lambda: self.resume(parked, 0x202124, STOP))
        return True

    def resume(self, context, pc, until):
        self.cpu.context_restore(context)
        self.run(pc, until)

    def interruptible(self):
        yield self.symbols['ipod55g_slide_owner'], self.symbols['ipod55g_slide_priority_end']
        yield from ((0x202100, 0x2021cc), (0x202c88, 0x202d04), (0x202ea8, 0x202ed0), (0xa6198, 0xa61b4))

    def message(self, tag, timer=0):
        self.write(0x10e60100, tag, 0, 0, timer)
        self.call('slide_idle', 0x10e60100)

    def tick(self, us=30000):
        self.write(CLOCK, self.read(CLOCK) + us)
        self.message(TIME, OWN)

    def loan(self):
        return self.priority(UI), self.priority(MP3), self.priority(AAC), self.priority(PCM)


LENT, APPLE = (7, 7, 7, 6), (52, 7, 7, 6)
TIME, REDRAW, KEY = 0x74696d65, 0x77557064, 0x6b557020      # 'time', 'wUpd' and 'kUp '
OWN = TRANSITION + 0xbc


class SlidePriority(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            stock = load_stock(Path('iPod_25.1.3.ipsw'))
            cls.stock = stock.osos
            cls.image, cls.symbols, _ = compose(stock, Path(tmp))

    def setUp(self):
        if 'ipod55g_slide_begin' not in self.symbols:
            self.skipTest('package predates r51')

    def machine(self): return Kernel(self.image, self.symbols)

    def test_native_order_puts_the_slide_level_with_decoding_and_behind_pcm(self):
        m = self.machine()
        m.kernel(0x15, 0, AAC)
        self.assertEqual(m.ready()[:2], [AAC, UI])  # Apple: the decoder interrupts
        m = self.machine()
        m.begin()
        self.assertEqual(m.loan(), LENT)
        m.kernel(0x15, 0, AAC)
        self.assertEqual(m.ready()[:2], [UI, AAC])  # it takes its turn behind a running slide
        m.kernel(0x15, 0, PCM)
        self.assertEqual(m.ready()[:3], [PCM, UI, AAC])
        # A task that becomes ready at 7 also waits behind a running decoder.
        m = self.machine()
        m.kernel(0x1b, 0, OTHER, 7)
        m.kernel(0x15, 0, AAC)
        m.kernel(0x15, 0, OTHER)
        self.assertEqual(m.ready()[:3], [AAC, OTHER, UI])

    def test_no_other_task_is_ever_written(self):
        for start in (7, 8, 30):
            m = self.machine()
            m.kernel(0x1b, 0, MP3, start)
            m.kernel(0x1b, 0, OTHER, 8)
            before = m.others()
            for finish in (m.end, lambda: m.message(KEY), lambda: m.tick(700000)):
                m.begin()
                self.assertEqual(m.priority(UI), 7)
                self.assertEqual(m.others(), before)
                finish()
                m.message(KEY)
                self.assertEqual(m.priority(UI), 52)
                self.assertEqual(m.others(), before)
                m.end()

    def test_no_loan_without_enough_decoded_audio(self):
        for level in range(17):
            m = self.machine()
            m.level(level)
            m.begin()
            self.assertEqual(m.loan(), LENT if level >= 12 else APPLE, level)
        for state in range(16):
            m = self.machine()
            m.level(16, waiting=state)
            m.begin()
            self.assertEqual(m.loan(), LENT if state in (8, 9) else APPLE, state)

    def test_only_formats_with_a_known_block_length_borrow(self):
        for codec in range(16):
            m = self.machine()
            m.codec(codec)
            m.begin()
            self.assertEqual(m.loan(), LENT if codec in (0, 10) else APPLE, codec)

    def test_no_loan_near_a_track_change(self):
        for left, expected in ((4000, LENT), (3999, APPLE), (3000, APPLE), (500, APPLE), (0, APPLE), (-20, APPLE)):
            m = self.machine()
            m.play(200000 - left, 200000)
            m.begin()
            self.assertEqual(m.loan(), expected, left)
        m = self.machine()
        m.play(195900, 200000)
        m.begin()
        self.assertEqual(m.loan(), LENT)
        m.play(196100, 200000)
        m.tick()
        self.assertEqual(m.loan(), APPLE)

    def test_falling_level_returns_the_loan_for_the_rest_of_the_slide(self):
        for fall in range(1, 5):
            m = self.machine()
            m.begin()
            m.level(16 - fall)
            m.tick()
            self.assertEqual(m.loan(), LENT if fall < 3 else APPLE, fall)
            m.level(16)
            m.tick()
            self.assertEqual(m.loan(), LENT if fall < 3 else APPLE, fall)
            m.end()
            m.begin()
            self.assertEqual(m.loan(), LENT)

    def test_song_start_lends_once_the_buffer_has_filled(self):
        m = self.machine()
        m.level(2)
        m.begin()
        for level in (4, 7, 11):
            m.level(level)
            m.tick()
            self.assertEqual(m.loan(), APPLE, level)
        m.level(12)
        m.tick()
        self.assertEqual(m.loan(), LENT)

    def test_starved_decoder_never_runs_the_ring_dry(self):
        # Worst case: no decoding at all during the loan, and a single message
        # that keeps the processor far longer than the 85 ms seen in d21 to
        # d24. The shortest block is 1,024 frames at 48 kHz.
        for message in (5, 11, 30, 63, 85, 130, 200):
            for start in range(17):
                m = self.machine()
                m.level(start)
                m.begin()
                waiting = start * 21.3
                while m.priority(UI) == 7:
                    waiting -= message
                    self.assertGreater(waiting, 2 * 21.3, (message, start))
                    m.level(int(waiting / 21.3))
                    m.tick(message * 1000)
                self.assertEqual(m.loan(), APPLE)

    def test_only_the_ordinary_interface_level_borrows(self):
        for level in (7, 49, 51, 53):
            m = self.machine()
            m.write(m.tcb(UI) + 0x24, level)
            m.begin()
            m.end()
            m.message(KEY)
            self.assertEqual(m.priority(UI), level)

    def test_only_the_slides_timer_and_redraws_run_on_the_loan(self):
        # Keys, the wheel, posted calls and other timers may poll a flag that
        # a task between 8 and 51 clears. They must never run at 7.
        foreign = [(int.from_bytes(tag, 'big'), 0) for tag in
                   (b'kDwn', b'kUp ', b'Weel', b'MsgS', b'mMov', b'quit')] + [(TIME, OWN + 4), (TIME, 0), (0, OWN)]
        for tag, timer in foreign:
            m = self.machine()
            m.begin()
            m.message(tag, timer)
            self.assertEqual(m.loan(), APPLE, hex(tag))
            m.message(REDRAW)
            self.assertEqual(m.loan(), LENT)
            m.message(tag, timer)
            self.assertEqual(m.loan(), APPLE)
            m.message(TIME, OWN)
            self.assertEqual(m.loan(), LENT)
            m.level(11)
            m.message(REDRAW)
            m.level(16)
            m.message(TIME, OWN)
            self.assertEqual(m.loan(), APPLE)

    def test_only_the_interface_task_can_own_a_slide(self):
        m = self.machine()
        m.elsewhere(lambda: m.begin(SP - 0x4000))
        self.assertEqual((m.loan(), m.priority(OTHER)), (APPLE, 60))
        for change in (lambda m: m.write(MUSIC + 0xc, 0), lambda m: m.write(MUSIC_UI, 0)):
            m = self.machine()
            change(m)
            m.begin()
            self.assertEqual(m.loan(), APPLE)

    def test_abandoned_slide_times_out_at_the_next_message(self):
        m = self.machine()
        m.write(CLOCK, 0xfffffff0)  # the microsecond counter wraps
        m.begin()
        m.tick(599999)
        self.assertEqual(m.loan(), LENT)
        m.tick(1)
        self.assertEqual(m.loan(), APPLE)
        # Until a message arrives the interface is blocked, so nothing else
        # can be held up and no other priority has moved.
        m = self.machine()
        before = m.others()
        m.begin()
        m.write(CLOCK, 5000000)
        self.assertEqual(m.others(), before)

    def test_cancel_from_another_task_at_every_instruction(self):
        # Stop the interface before each instruction of Apple's start and stop,
        # the extension and the priority call. A more urgent task cancels the
        # slide through Apple's routine, then the interface resumes. No message
        # may raise it again. A redraw comes first because it can ask to.
        def prepared(m): m.begin()
        def lent_away(m): m.begin(); m.message(KEY)
        cases = {
            'start': (lambda m: None, lambda m: m.begin()),
            'timer takes the loan': (lent_away, lambda m: m.tick()),
            'redraw keeps the loan': (prepared, lambda m: m.message(REDRAW)),
            'key returns the loan': (prepared, lambda m: m.message(KEY)),
            'time limit': (prepared, lambda m: m.tick(700000)),
            'own stop': (prepared, lambda m: m.end()),
            'next slide': (prepared, lambda m: m.begin()),
        }
        total = 0
        for name, (setup, action) in cases.items():
            for late in (False, True):
                for step in range(10000):
                    m = self.machine()
                    setup(m)
                    before = [row for row in m.others() if row[0] != OTHER]  # the fixture moves that one
                    if not m.interrupt(step, lambda: action(m), late=late):
                        break
                    total += 1
                    with self.subTest(name, step=step, late=late):
                        self.assertEqual(m.active(), 0)
                        for tag, timer in ((REDRAW, 0), (TIME, OWN), (KEY, 0), (REDRAW, 0), (TIME, OWN)):
                            m.message(tag, timer)
                            self.assertEqual(m.loan(), APPLE)
                        self.assertEqual([row for row in m.others() if row[0] != OTHER], before)
                        m.begin()  # a later slide still works
                        self.assertEqual(m.loan(), LENT)
                else:
                    self.fail('routine did not finish')
                self.assertGreater(step, 20, name)
        print('cancelled at', total, 'instruction boundaries')

    def test_interface_runs_at_every_instruction_of_a_foreign_stop(self):
        # The other way round: a lower task is cancelling when the interface
        # preempts it and handles messages.
        for step in range(10000):
            m = self.machine()
            m.begin()

            def interface():
                m.kernel(0x1b, 0, OTHER, 60)
                for tag, timer in ((REDRAW, 0), (KEY, 0), (TIME, OWN)):
                    m.message(tag, timer)
                    self.assertIn(m.loan(), (LENT, APPLE) if m.active() and tag != KEY else (APPLE,))
                m.kernel(0x1b, 0, OTHER, 1)
            m.kernel(0x1b, 0, OTHER, 1)
            m.kernel(0x15, 0, OTHER)
            if not m.interrupt(step, m.end_elsewhere, interface):
                break
            with self.subTest(step=step):
                m.kernel(0x1b, 0, OTHER, 60)
                for tag in (REDRAW, KEY, REDRAW):
                    m.message(tag)
                    self.assertEqual(m.loan(), APPLE)
        self.assertGreater(step, 20)

    def test_paused_song_borrows_until_the_slide_has_lost_the_loan(self):
        # Nothing drains while paused, so format, level and time left do not matter.
        for codec in (0, 10, 11):
            m = self.machine()
            m.codec(codec)
            m.level(0)
            m.play(199999, 200000, state=2)
            m.begin()
            self.assertEqual(m.loan(), LENT)
            m.play(199999, 200000)  # playing again
            m.message(REDRAW)
            self.assertEqual(m.loan(), APPLE)
            m.play(199999, 200000, state=2)
            m.message(REDRAW)
            self.assertEqual(m.loan(), APPLE)

    def test_random_schedules_keep_every_rule(self):
        for seed in range(400):
            pick = random.Random(seed)
            m = self.machine()
            self.music(m)
            owed, failed = set(), False

            def handler():
                self.assertEqual(m.priority(UI), 52)
                kind = m.read(m.reg(1) + 4)
                owed.discard(kind)
                m.ran.append(kind)
                return 1
            m.hook(0x1eccdc, handler)
            for turn in range(40):
                m.write(CLOCK, m.read(CLOCK) + pick.randrange(60000))
                op = pick.choice(('start', 'tick', 'tick', 'redraw', 'key', 'stop', 'cancel', 'level',
                                  'event', 'event', 'deliver', 'deliver', 'post'))
                action = {'start': m.begin, 'tick': lambda: m.message(TIME, OWN), 'redraw': lambda: m.message(REDRAW),
                          'key': lambda: m.message(KEY), 'stop': m.end}.get(op)
                if op == 'cancel':
                    m.elsewhere(m.end_elsewhere)
                elif op == 'level':
                    m.level(pick.choice((0, 11, 12, 16)))
                elif op == 'event':     # Apple's bridge posts to the same queue
                    m.posted.append(pick.choice((LIMITS, REFRESH)))
                    owed.add(m.posted[-1])
                elif op == 'deliver' and m.posted:
                    event = m.posted.pop(0)
                    m.message(0x4d736753)
                    if event in (LIMITS, REFRESH):
                        action = lambda: self.arrive(m, event)
                    else:
                        m.raw(0x151904, event)
                        action = lambda: m.call('slide_wake')
                elif op == 'post':
                    m.deliverable = not m.deliverable
                    failed = True
                cancelled = False
                if action and pick.random() < .4:
                    cancelled = m.interrupt(pick.randrange(120), action, late=pick.random() < .5)
                elif action:
                    action()
                with self.subTest(seed=seed, turn=turn, op=op):
                    level = m.priority(UI)
                    self.assertIn(level, (7, 52))
                    if not cancelled and op in ('key', 'stop', 'deliver') and action:
                        self.assertEqual(level, 52)
                    if not cancelled and op in ('tick', 'redraw') and not m.active():
                        self.assertEqual(level, 52)
                    self.assertEqual(m.loan()[1:], (7, 7, 6))
            m.end()
            if failed:              # a failed post is tried again at the next message
                m.deliverable = True
                m.message(KEY)
            self.deliver(m)         # nothing but the queue itself
            with self.subTest(seed=seed):
                self.assertEqual((owed, self.held(m)), (set(), 0))
            m.message(REDRAW)
            self.assertEqual(m.loan(), APPLE)

    def test_unknown_or_stopped_playback_keeps_apples_priorities(self):
        cases = {
            'stopped': lambda m: m.play(0, 0, state=0),
            'no length': lambda m: m.play(0, 0),
            'no song': lambda m: m.write(PLAYER + 0x2a4, 0),
            'no player': lambda m: m.write(PREFS + 4, 0),
            'no settings': lambda m: m.write(QUERY + 0xca0, 0),
            'no query': lambda m: m.write(MUSIC + 0x1c, 0),
            'no interface': lambda m: m.write(0x1081da18, 0),
            'no ring': lambda m: m.write(OUTPUT + 0x5c, 0),
            'no slots': lambda m: m.write(RING + 0x30, 0),
            'other geometry': lambda m: m.write(RING + 0x1c, 28),
        }
        for name, change in cases.items():
            with self.subTest(name):
                m = self.machine()
                change(m)
                m.begin()
                self.assertEqual(m.loan(), APPLE)

    def test_message_loop_hook_preserves_registers_flags_and_stack(self):
        def run(image, flags):
            m = Kernel(image, self.symbols)
            # The loop's own frame: message tag at sp+20, return at sp+60.
            m.write(SP, *range(0x100, 0x110))
            m.write(SP + 20, 0x74696d65)
            for i, register in enumerate(REGS):
                m.cpu.reg_write(register, 0x51000000 + i)
            m.cpu.reg_write(arm.UC_ARM_REG_SP, SP)
            m.cpu.reg_write(arm.UC_ARM_REG_CPSR, flags | 0x13)
            m.cpu.emu_start(0x15174c, 0x151750, count=3000)
            self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_PC), 0x151750)
            return ([m.cpu.reg_read(r) for r in REGS], m.cpu.reg_read(arm.UC_ARM_REG_SP),
                    m.cpu.reg_read(arm.UC_ARM_REG_CPSR), bytes(m.cpu.mem_read(SP, 64)))
        for flags in (0, 0x60000000, 0x90000000, 0xf0000000):
            self.assertEqual(run(self.stock, flags), run(self.image, flags))

    def test_native_slide_start_and_stop_reach_the_loan(self):
        m = self.machine()
        for at in (0xd6a64, 0xd6afc, 0x2021d4):  # drawing lock and snapshot
            m.hook(at, lambda: None)
        seen = []
        def clock():
            seen.append((m.loan(), m.reg(0)))
        m.hook(0xccebc, clock)     # first call in the native start routine
        m.hook(0x151694, lambda: 0)
        m.hook(0x2028fc, lambda: 0)
        app = 0x10e50000
        m.write(app + 8, app + 0x100)
        m.write(app + 0x11c, 0)
        m.byte(0x1082320d, 1)
        m.write(0x10823210, TRANSITION)
        m.byte(TRANSITION + 0xb0, 1)
        self.assertEqual(m.raw(0x202c88, app), 1)
        self.assertEqual(seen, [(LENT, TRANSITION + 0xb4)])
        # Stop at its native entry, with the slide already inactive.
        m.byte(TRANSITION + 0xb0, 0)
        for i, register in enumerate(REGS[4:12], 4):
            m.cpu.reg_write(register, 0x44000000 + i)
        m.raw(0x202100, TRANSITION)
        self.assertEqual([m.reg(i) for i in range(4, 12)], [0x44000000 + i for i in range(4, 12)])
        self.assertEqual(m.loan(), APPLE)

    def test_no_slide_start_leaves_the_conditional_call_untaken(self):
        m = self.machine()
        for at in (0xd6a64, 0xd6afc, 0x2021d4):
            m.hook(at, lambda: None)
        app = 0x10e50000
        m.write(app + 8, app + 0x100)
        m.write(0x10823210, 0)
        m.byte(0x1082320d, 1)
        m.raw(0x202c88, app)
        self.assertEqual(m.loan(), APPLE)

    def test_display_lock_passes_the_slides_priority_to_its_worker(self):
        for inherit in (False, True):
            m = self.machine()
            lock, ident = 0x10e60000, 200
            m.hook(0xbfdcc, lambda: m.write(m.reg(0), lock + 16, 0) or m.write(lock + 16, ident))
            if inherit:
                m.call('display_mutex', lock)
                self.assertEqual(m.read(MUTEX + 32 * ident + 0x14), 1)
            m.write(MUTEX + 32 * ident, m.tcb(WORKER), 1)
            m.begin()
            self.assertEqual(m.loan(), LENT)
            m.kernel(0x15, 0, WORKER)
            m.kernel(0x15, 0, AAC)
            self.assertEqual(m.ready()[0], UI)
            m.kernel(0xe, 0, ident, 1, 0)   # the slide waits for the worker
            # The worker takes the slide's place, next after the running decoder.
            self.assertEqual(m.ready()[:2], [AAC, WORKER])
            self.assertEqual(m.priority(WORKER), 7 if inherit else 49)

    def test_patch_rejects_changed_native_profile_without_writing(self):
        import slide_priority
        # Present the image as it stands before this installer runs.
        before = bytearray(self.image)
        for site, original, opcode, _ in slide_priority.CALLS:
            struct.pack_into('<I', before, site, opcode << 24 | ((original - site - 8) // 4 & 0xffffff))
        struct.pack_into('<I', before, 0x202100, 0xe92d407c)
        for site, original in slide_priority.CLEARS:
            struct.pack_into('<I', before, site, original)
        refresh = self.symbols['ipod55g_refresh_dispatch']
        struct.pack_into('<I', before, 0x15174c, 0xea000000 | ((refresh - 0x151754) // 4 & 0xffffff))
        good = bytearray(before)
        slide_priority.apply(good, self.symbols)
        self.assertEqual(good, self.image)
        sites = [start for start, _, _ in slide_priority.CONTRACTS]
        for at in sites + [0x202cec, 0x1eebcc, 0x1651b8, 0x202100, 0x202180, 0x203108, 0x15174c]:
            broken = bytearray(before)
            broken[at] ^= 1
            copy = bytes(broken)
            with self.subTest(hex(at)), self.assertRaises(ValueError):
                slide_priority.apply(broken, self.symbols)
            self.assertEqual(broken, copy)

    def music(self, m):
        """Connect Apple's posting, message pool and dispatch to a queue.

        The fixture supplies the pool's lock, the kernel queue, Music's two
        handlers and the events Apple posts. Heap allocation is an error."""
        def allocated():
            raise AssertionError('heap allocation')
        m.ran, m.posted, m.deleted, m.deliverable = [], [], [], True
        m.hook(0x1eccdc, lambda: m.ran.append(m.read(m.reg(1) + 4)) or 1)
        m.hook(0x130140, lambda: m.deleted.append(m.reg(0)) or 0)
        for at in (0x1301a0, 0x25a974):
            m.hook(at, allocated)
        for at in (0xc9a84, 0xc9b58):
            m.hook(at, lambda: 0)
        for task in (UI, OTHER):
            m.write(TASKS + 16 * task + 0xc, CONTEXTS + 64 * task)
            m.write(CONTEXTS + 64 * task + 0x1c, 0x700 + task)
        m.write(MUSIC, 0x670f54)            # Music's own method table
        m.write(POOL, NODES, NODES + 64)
        m.write(NODES, NODES + 64)
        m.write(NODES + 64, 0)

        def enqueue():
            self.assertEqual(m.reg(1), 0x700 + UI)
            if m.deliverable:
                m.posted.append(m.reg(2))
            return int(not m.deliverable)   # zero is success
        m.hook(0x120e7c, enqueue)

    def handle(self, m, message):
        """Run Apple's handler for a posted call, after the message check."""
        m.message(0x4d736753)               # 'MsgS'
        m.write(0x10e41000, *message)
        self.assertEqual(m.raw(0x13d368, 0x10e41000), 1)

    def event(self, m, code):
        """A Music event as Apple's constructor leaves it."""
        m.write(0x10e40000, 0x666728, 0x10, 0x10e40100)
        m.write(0x10e40100, 0x66eb94, code, 0, 0)
        return 0x10e40000

    def send(self, m, code):
        self.handle(m, (0x4d736753, 0, 0, MUSIC, self.event(m, code)))
        self.assertEqual(m.deleted.pop(), 0x10e40000)   # Apple frees its own event

    def arrive(self, m, code):
        """The same event at 1eebcc, as one interruptible call."""
        self.event(m, code)
        return m.call('slide_music', MUSIC, 0x10e40100)

    def deliver(self, m):
        while m.posted:
            item = m.posted.pop(0)
            if item in (LIMITS, REFRESH):
                self.send(m, item)
                continue
            message = [m.read(item + 4 + 4 * i) for i in range(5)]
            self.assertEqual((message[0], message[3:]), (0x4d736753, [m.symbols['ipod55g_slide_state'] + 32, 0]))
            m.raw(0x151904, item)           # back to Apple's pool
            self.handle(m, message)
            self.assertEqual(m.deleted, [])

    def held(self, m): return m.read(m.symbols['ipod55g_slide_state'] + 20)

    def test_both_music_events_wait_for_the_slide_and_run_once_in_order(self):
        for level in (16, 0):
            m = self.machine()
            self.music(m)
            m.level(level)
            m.begin()
            for event in (REFRESH, LIMITS, REFRESH, LIMITS):
                self.send(m, event)
            m.tick()
            self.assertEqual((m.ran, m.posted), ([], []))
            for event in (0x63800025, 0x63800028, 0x63800001):
                self.send(m, event)
            self.assertEqual(m.ran, [0x63800025, 0x63800028, 0x63800001])
            m.ran.clear()
            m.end()
            self.assertEqual(m.loan(), APPLE)
            # One message wakes the interface. Nothing runs inside the teardown.
            self.assertEqual((m.ran, len(m.posted)), ([], 1))
            m.message(KEY)  # a message already in the queue rings no second time
            self.assertEqual(len(m.posted), 1)
            self.deliver(m)
            m.tick()
            self.assertEqual((m.ran, m.posted), ([LIMITS, REFRESH], []))

    def test_music_events_pass_straight_through_without_a_slide(self):
        m = self.machine()
        self.music(m)
        for event in (LIMITS, REFRESH, REFRESH, 0x63800028):
            self.send(m, event)
        self.assertEqual((m.ran, m.posted), ([LIMITS, REFRESH, REFRESH, 0x63800028], []))

    def test_first_message_after_the_deadline_wakes_held_events(self):
        # Slides replaced at any point, 30 ms timers and prompt delivery.
        for every in range(1, 21):
            m = self.machine()
            self.music(m)
            m.hook(0x1eccdc, lambda: self.assertEqual(m.priority(UI), 52) or m.ran.append(m.read(CLOCK)) or 1)
            m.begin()
            self.send(m, LIMITS)
            self.send(m, REFRESH)
            for n in range(1, 40):
                m.tick(30000)
                if n % every == 0:
                    m.end()
                    m.begin()
                self.deliver(m)
            self.assertEqual(m.ran, [600000, 600000], every)

    def test_empty_pool_or_full_queue_keeps_the_events_and_tries_again(self):
        for refuse in ('pool', 'queue'):
            for failures in range(1, 4):
                with self.subTest(refuse, failures=failures):
                    m = self.machine()
                    self.music(m)
                    m.begin()
                    self.send(m, LIMITS)
                    self.send(m, REFRESH)
                    pool = m.read(POOL), m.read(POOL + 4)
                    if refuse == 'pool':
                        m.write(POOL, 0, 0)
                    m.deliverable = refuse != 'queue'
                    m.end()
                    for _ in range(failures - 1):
                        m.message(KEY)
                    self.assertEqual((m.ran, m.posted, self.held(m)), ([], [], 3))
                    if refuse == 'pool':
                        m.write(POOL, *pool)
                    m.deliverable = True
                    m.message(KEY)
                    self.deliver(m)
                    m.message(KEY)
                    self.assertEqual((m.ran, m.posted, self.held(m)), ([LIMITS, REFRESH], [], 0))
        m = self.machine()      # no stop at all
        self.music(m)
        m.begin()
        self.send(m, REFRESH)
        m.tick(700000)
        self.deliver(m)
        self.assertEqual(m.ran, [REFRESH])

    def test_lost_or_surplus_wakeups_do_no_harm(self):
        m = self.machine()
        self.music(m)
        m.begin()
        self.send(m, REFRESH)
        m.end()
        m.posted.clear()        # the message never arrives
        self.send(m, LIMITS)    # the next event carries what was held
        self.assertEqual((m.ran, self.held(m)), ([LIMITS, REFRESH], 0))
        m.begin()
        self.send(m, REFRESH)
        m.end()
        self.deliver(m)
        m.call('slide_wake')    # a second one finds nothing to do
        self.assertEqual(m.ran, [LIMITS, REFRESH, REFRESH])
        m.write(MUSIC_UI, 0)    # Music has gone
        m.write(m.symbols['ipod55g_slide_state'] + 20, 3)
        m.call('slide_wake')
        m.call('slide_ring')
        self.assertEqual((m.ran, m.posted), ([LIMITS, REFRESH, REFRESH], []))

    def test_cancel_at_every_instruction_never_strands_a_music_event(self):
        # From an empty list as well as with either event already held. After
        # the cancel only the queue itself may deliver them, each exactly once.
        actions = {'limits': lambda m: self.arrive(m, LIMITS), 'refresh': lambda m: self.arrive(m, REFRESH),
                   'message': lambda m: m.message(0x4d736753), 'own stop': lambda m: m.end(),
                   'next slide': lambda m: m.begin(), 'timer': lambda m: m.tick(),
                   'deadline': lambda m: m.tick(650000), 'wake': lambda m: m.call('slide_wake')}
        total = 0
        for held in ((), (LIMITS,), (REFRESH,), (LIMITS, REFRESH)):
            for name, action in actions.items():
                for late in (False, True):
                    for step in range(10000):
                        m = self.machine()
                        self.music(m)
                        m.begin()
                        for event in held:
                            self.send(m, event)
                        if not m.interrupt(step, lambda: action(m), late=late):
                            break
                        total += 1
                        with self.subTest(held=held, name=name, step=step, late=late):
                            self.deliver(m)
                            wanted = {*held, *{'limits': (LIMITS,), 'refresh': (REFRESH,)}.get(name, ())}
                            self.assertEqual(m.ran, sorted(wanted, reverse=True))  # LIMITS first
                            self.assertEqual(self.held(m), 0)
                    self.assertGreater(step, 10, name)
        print('cancelled with Music events at', total, 'instruction boundaries')

    def test_interface_preempting_a_foreign_stop_never_strands_an_event(self):
        for events in ((LIMITS,), (REFRESH,), (LIMITS, REFRESH)):
            for first in (False, True):
                for step in range(10000):
                    m = self.machine()
                    self.music(m)
                    m.begin()
                    if first:
                        self.send(m, LIMITS)

                    def interface():
                        m.kernel(0x1b, 0, OTHER, 60)
                        for event in events:
                            self.send(m, event)
                        m.tick()
                        self.deliver(m)
                        m.kernel(0x1b, 0, OTHER, 1)
                    m.kernel(0x1b, 0, OTHER, 1)
                    m.kernel(0x15, 0, OTHER)
                    if not m.interrupt(step, m.end_elsewhere, interface):
                        break
                    m.kernel(0x1b, 0, OTHER, 60)
                    with self.subTest(events=events, first=first, step=step):
                        self.deliver(m)
                        self.assertLessEqual(set(events) | ({LIMITS} if first else set()), set(m.ran))
                        self.assertEqual(self.held(m), 0)
                self.assertGreater(step, 20)

    def test_destroying_an_active_slide_releases_its_events(self):
        m = self.machine()
        self.music(m)
        m.hook(0x1516cc, lambda: 0)
        m.begin()
        self.send(m, REFRESH)
        m.raw(0x2030e4, TRANSITION, until=0x20310c)
        self.assertEqual((m.active(), m.read(m.symbols['ipod55g_slide_state'])), (0, 0))
        self.assertEqual(len(m.posted), 1)
        self.deliver(m)
        self.assertEqual((m.ran, m.loan()), ([REFRESH], APPLE))


if __name__ == '__main__':
    unittest.main(verbosity=2)
