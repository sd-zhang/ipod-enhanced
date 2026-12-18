"""4G slide loan on Apple's kernel, message loop and slide controller.

The kernel services, ready list and every extension byte execute. The fixture
supplies task bodies, interrupts, the clock and decoded slot states. It cannot
measure time on a device.
"""
import argparse
import json
import random
import struct
import unittest
from pathlib import Path

from native_fixture import load_image
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn import arm_const as arm

TCB, KERNEL, READY = 0x103b9d58, 0x1039e3b8, 0x1039e3c4
STOP, SP = 0xfffff0, 0x10ff0000
UI, OTHER, MP3, AAC, PCM, DISK = 2, 3, 4, 5, 6, 7
MP3_TASK, AAC_TASK, ENGINE = 0x14529ecc, 0x14529e28, 0x144a91fc
QUEUE, RING, SLOTS = 0x10e00000, 0x10e01000, 0x10e01100
MUSIC, QUERY, PREFS, PLAYER = 0x10e10000, 0x10e11000, 0x10e12000, 0x10e14000
CLOCK, CONTROLLER, TASKS, APP = 0x60005010, 0x10e20000, 0x10e70000, 0x10e50000
MUSIC_UI = 0x1041f138
REGS = [getattr(arm, f'UC_ARM_REG_R{i}') for i in range(13)] + [arm.UC_ARM_REG_LR]
LENT, APPLE = (7, 7, 7, 6), (52, 7, 7, 6)
TIME, REDRAW, KEY = 0x74696d65, 0x77557064, 0x6b557020      # 'time', 'wUpd' and 'kUp '
OWN = CONTROLLER + 0xa4


class Kernel:
    """Tasks are created and started by Apple's own kernel services."""

    def __init__(self, image, symbols=None):
        self.symbols, self.hooks, self.halt = symbols or {}, {}, None
        c = self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        # The 4G executes ARMv4T.
        c.ctl_set_cpu_model(arm.UC_CPU_ARM_TI925T)
        c.mem_map(0, 0x1000000)
        c.mem_write(0, bytes(image))
        c.mem_map(0x10000000, 0x5000000)
        c.mem_map(0x40000000, 0x40000)
        c.mem_map(0x60000000, 0x10000)
        c.mem_write(0x10390004, bytes(image[0x32de04:0x32de04 + 0xd96c]))
        c.hook_add(UC_HOOK_CODE, self.dispatch)
        ring = 0x10413118
        self.write(KERNEL + 0x14, ring, ring)
        self.raw(0x15aa54)
        self.write(KERNEL + 0x14, ring, ring)
        for task, priority in ((UI, 52), (MP3, 7), (AAC, 7), (PCM, 6), (DISK, 8), (OTHER, 52)):
            self.write(self.tcb(task) + 0x1c, 0x100, task)
            self.kernel(0x16, 0, task, priority, 0x10c00000 + 0x1000 * task, 0x1000, 0x1000)
            assert self.priority(task) == priority
        self.kernel(0x15, 0, UI)
        for at, task in ((MP3_TASK, MP3), (AAC_TASK, AAC)):
            self.write(at + 4, task, 7)
            self.write(at + 24, 1)
        self.write(0x1041f138, MUSIC)
        self.write(MUSIC + 0x1c, QUERY)
        self.write(QUERY, PREFS)
        self.write(PREFS + 4, PLAYER)
        self.write(PLAYER + 0x2a4, 0x10e30000)
        self.write(MUSIC + 0xc, TASKS + UI)
        self.hook(0x9f9bc, lambda: TASKS + self.ready()[0])
        self.codec(10)
        self.play(10000, 200000)
        self.write(ENGINE + 0x2e80, QUEUE)
        self.write(QUEUE + 0x60, RING)
        self.write(RING + 0x30, SLOTS)
        self.level(28)
        # Apple's start and stop execute. Drawing, the clock and both views are supplied.
        for at in (0xd1770, 0xd3aa0, 0x7b710, 0xd2bd0, 0x557f8, 0x10e33100):
            self.hook(at, lambda: 0)
        for offset, view in ((0xcc, 0x10e31000), (0xf0, 0x10e32000)):
            self.write(CONTROLLER + offset, view)
            self.write(view, 0x10e33000)
        self.write(0x10e33000 + 0x90, 0x100)   # relative to the table
        self.write(APP + 8, APP + 0x100)

    def read(self, at): return struct.unpack('<I', self.cpu.mem_read(at, 4))[0]
    def write(self, at, *v): self.cpu.mem_write(at, struct.pack(f'<{len(v)}I', *(x & 0xffffffff for x in v)))
    def byte(self, at, v): self.cpu.mem_write(at, bytes([v]))
    def reg(self, n): return self.cpu.reg_read(REGS[n])
    def hook(self, at, f): self.hooks[at] = f

    def dispatch(self, cpu, pc, size, context):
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
        c.emu_start(pc, until, count=200000)
        assert c.reg_read(arm.UC_ARM_REG_PC) == until, hex(c.reg_read(arm.UC_ARM_REG_PC))
        return self.reg(0)

    def kernel(self, *request):
        """Enter 146148 as 298b4 does and stop before it resumes a task."""
        self.write(0x10f00000, *request, *[0] * (14 - len(request)))
        self.write(0x10f10004, 0x10f00000)
        c = self.cpu
        c.reg_write(arm.UC_ARM_REG_CPSR, 0x13)
        c.reg_write(arm.UC_ARM_REG_SP, SP - 0x1000)
        c.reg_write(arm.UC_ARM_REG_LR, 0x298b8)
        c.reg_write(REGS[0], 0x10f10000)
        self.halt = 0x298b8
        c.emu_start(0x146148, 0x298b8, count=200000)
        self.halt = None
        assert c.reg_read(arm.UC_ARM_REG_PC) == 0x298b8

    def call(self, name, *args): return self.raw(self.symbols[name], *args)
    def tcb(self, task): return TCB + 52 * task
    def priority(self, task): return self.read(self.tcb(task) + 0x24)

    def ready(self):
        tasks, at = [], self.read(READY)
        while at and len(tasks) < 10:
            tasks.append((at - TCB) // 52)
            at = self.read(at)
        return tasks

    def play(self, elapsed, length, state=1):
        self.write(PLAYER + 0x2768, state)
        self.write(PLAYER + 0x2778, elapsed)
        self.write(PLAYER + 0x2998, length)

    def level(self, n, waiting=9, slots=28):
        self.write(RING + 0x1c, slots)
        for i in range(slots):
            self.byte(SLOTS + 16 * i + 8, waiting if i < n else 3)

    def codec(self, value): self.byte(ENGINE + 0x2e54, value)
    def active(self): return self.cpu.mem_read(CONTROLLER + 0x98, 1)[0]

    def begin(self, sp=SP):
        """Present a prepared controller to Apple's start routine."""
        self.byte(CONTROLLER + 0x98, 1)
        self.byte(0x1041b5f8, 1)
        self.write(0x1041b5fc, CONTROLLER)
        return self.raw(0xe5258, APP, sp=sp)

    def end(self, sp=SP): return self.raw(0xd3b2c, CONTROLLER, sp=sp)
    def end_elsewhere(self): return self.end(SP - 0x4000)

    def others(self):
        return [(t, self.priority(t)) for t in (MP3, AAC, PCM, OTHER, DISK)]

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
        interrupted."""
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
        other() if other else self.elsewhere(self.end_elsewhere)
        self.cpu.context_restore(context)
        self.cpu.emu_start(saved, STOP, count=200000)
        assert self.cpu.reg_read(arm.UC_ARM_REG_PC) == STOP
        return True

    def interruptible(self):
        return (0x363400, 0x363e00), (0xd3b2c, 0xd3bc8), (0xe5258, 0xe52c8), (0xd2c58, 0xd2c80), (0x963c8, 0x963e8)

    def message(self, tag, timer=0):
        self.write(0x10e60100, tag, 0, 0, timer)
        self.call('slide_idle', 0x10e60100)

    def tick(self, us=30000):
        self.write(CLOCK, self.read(CLOCK) + us)
        self.message(TIME, OWN)

    def loan(self):
        return self.priority(UI), self.priority(MP3), self.priority(AAC), self.priority(PCM)


class SlidePriority(unittest.TestCase):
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
        for level in range(29):
            m = self.machine()
            m.level(level)
            m.begin()
            self.assertEqual(m.loan(), LENT if level >= 12 else APPLE, level)
        for state in range(16):
            m = self.machine()
            m.level(28, waiting=state)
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
            m.level(28 - fall)
            m.tick()
            self.assertEqual(m.loan(), LENT if fall < 3 else APPLE, fall)
            m.level(28)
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
            for start in range(29):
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
            m.level(28)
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
            for late in (False,):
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
            for turn in range(40):
                m.write(CLOCK, m.read(CLOCK) + pick.randrange(60000))
                op = pick.choice(('start', 'tick', 'tick', 'redraw', 'key', 'stop', 'cancel', 'level'))
                action = {'start': m.begin, 'tick': lambda: m.message(TIME, OWN), 'redraw': lambda: m.message(REDRAW),
                          'key': lambda: m.message(KEY), 'stop': m.end}.get(op)
                if op == 'cancel':
                    m.elsewhere(m.end_elsewhere)
                elif op == 'level':
                    m.level(pick.choice((0, 11, 12, 16)))
                cancelled = False
                if action and pick.random() < .4:
                    cancelled = m.interrupt(pick.randrange(120), action, late=pick.random() < .5)
                elif action:
                    action()
                with self.subTest(seed=seed, turn=turn, op=op):
                    level = m.priority(UI)
                    self.assertIn(level, (7, 52))
                    if not cancelled and op in ('key', 'stop') and action:
                        self.assertEqual(level, 52)
                    if not cancelled and op in ('tick', 'redraw') and not m.active():
                        self.assertEqual(level, 52)
                    self.assertEqual(m.loan()[1:], (7, 7, 6))
            m.end()
            m.message(REDRAW)
            self.assertEqual(m.loan(), APPLE)

    def test_unknown_or_stopped_playback_keeps_apples_priorities(self):
        cases = {
            'stopped': lambda m: m.play(0, 0, state=0),
            'no length': lambda m: m.play(0, 0),
            'no song': lambda m: m.write(PLAYER + 0x2a4, 0),
            'no player': lambda m: m.write(PREFS + 4, 0),
            'no settings': lambda m: m.write(QUERY, 0),
            'no query': lambda m: m.write(MUSIC + 0x1c, 0),
            'no interface': lambda m: m.write(0x1041f138, 0),
            'no queue': lambda m: m.write(ENGINE + 0x2e80, 0),
            'no ring': lambda m: m.write(QUEUE + 0x60, 0),
            'no slots': lambda m: m.write(RING + 0x30, 0),
            'empty geometry': lambda m: m.write(RING + 0x1c, 0),
            'other geometry': lambda m: m.write(RING + 0x1c, 33),
        }
        for name, change in cases.items():
            with self.subTest(name):
                m = self.machine()
                change(m)
                m.begin()
                self.assertEqual(m.loan(), APPLE)

    def test_message_loop_hook_preserves_registers_and_stack(self):
        def run(image):
            m = Kernel(image, self.symbols)
            m.write(SP, *range(0x100, 0x110))
            for i, register in enumerate(REGS):
                m.cpu.reg_write(register, 0x51000000 + i)
            m.cpu.reg_write(REGS[5], 0x10e50000)
            m.write(0x10e50020, 0x77778888)
            m.cpu.reg_write(arm.UC_ARM_REG_SP, SP)
            m.cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x13)
            m.cpu.emu_start(0x7cdec, 0x7cdf4, count=3000)
            self.assertEqual(m.cpu.reg_read(arm.UC_ARM_REG_PC), 0x7cdf4)
            return ([m.cpu.reg_read(r) for r in REGS], m.cpu.reg_read(arm.UC_ARM_REG_SP),
                    m.cpu.reg_read(arm.UC_ARM_REG_CPSR), bytes(m.cpu.mem_read(SP, 64)))
        self.assertEqual(run(self.stock), run(self.image))

    def test_native_slide_start_and_stop_reach_the_loan(self):
        m = self.machine()
        for at in (0xd1770, 0xd3aa0):
            m.hook(at, lambda: None)
        seen = []
        m.hook(0x7b710, lambda: seen.append((m.loan(), m.reg(0))))
        m.hook(0xd2bd0, lambda: 0)
        m.hook(0x557f8, lambda: 0)
        app = 0x10e50000
        m.write(app + 8, app + 0x100)
        m.byte(0x1041b5f8, 1)
        m.write(0x1041b5fc, CONTROLLER)
        m.byte(CONTROLLER + 0x98, 1)
        self.assertEqual(m.raw(0xe5258, app), 1)
        self.assertEqual(seen, [(LENT, CONTROLLER + 0x9c)])
        # Stop at its native entry, with the controller already inactive.
        m.byte(CONTROLLER + 0x98, 0)
        for i, register in enumerate(REGS[4:12], 4):
            m.cpu.reg_write(register, 0x44000000 + i)
        m.raw(0xd3b2c, CONTROLLER)
        self.assertEqual([m.reg(i) for i in range(4, 12)], [0x44000000 + i for i in range(4, 12)])
        self.assertEqual(m.loan(), APPLE)

    def test_no_controller_leaves_the_conditional_call_untaken(self):
        m = self.machine()
        for at in (0xd1770, 0xd3aa0):
            m.hook(at, lambda: None)
        app = 0x10e50000
        m.write(app + 8, app + 0x100)
        m.byte(0x1041b5f8, 1)
        m.write(0x1041b5fc, 0)
        m.raw(0xe5258, app)
        self.assertEqual(m.loan(), APPLE)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('candidate', type=Path)
    candidate = parser.parse_args().candidate
    SlidePriority.stock = load_image(Path('iPod_4.3.1.1.ipsw'))
    SlidePriority.image = load_image(candidate)
    SlidePriority.symbols = json.loads(
        (candidate.with_suffix('.artifacts') / 'slide-priority-symbols.json').read_text())
    unittest.main(argv=['verify_slide_priority'], verbosity=2)
