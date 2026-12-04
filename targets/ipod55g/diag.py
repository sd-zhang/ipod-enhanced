"""Track-handover diagnostics for 5.5G 1.3: hook installer and log reader.

Only build.py --diag installs these hooks. A diagnostic image is not a
release candidate and verify_package.py rejects it.
"""
import struct
import sys
from pathlib import Path

from pomodoro_patch import branch

# site: (original word, trampoline symbol)
SITES = {
    0xa05c8: (0xe1a00007, 'diag_engine_hook'),         # mov r0, r7
    0x1eeb80: (0xe1a00004, 'diag_ui_state_hook'),      # mov r0, r4
    0x1eebfc: (0xe2840e49, 'diag_ui_tick_hook'),       # add r0, r4, #0x490
    0xa13e8: (0xe92d43f0, 'diag_check_enter_hook'),    # push {r4-r9, lr}
    0xa15e0: (0xe596100c, 'diag_check_players_hook'),  # ldr r1, [r6, #0xc]
    0xd1a14: (0xe1b07000, 'diag_check_state_hook'),    # movs r7, r0
    0xd1ac4: (0xe1500001, 'diag_position_hook'),       # cmp r0, r1
    0xd1b58: (0xe5d402b8, 'diag_early_hook'),          # ldrb r0, [r4, #0x2b8]
    0xac148: (0xe92d4070, 'diag_next_track_hook'),     # push {r4, r5, r6, lr}
    0xac4c4: (0xe92d4ff8, 'diag_next_core_hook'),      # push {r3-r11, lr}
    0xac6f4: (0xe92d4ff0, 'diag_start_hook'),          # push {r4-r11, lr}
    0xeb610: (0xe92d4ff0, 'diag_select_hook'),         # push {r4-r11, lr}
    0x225594: (0xe1a0c003, 'diag_read_hook'),           # mov ip, r3
    0x120ee0: (0xe92d43fe, 'diag_open_hook'),           # push {r1-r9, lr}
    0x121004: (0xe280c027, 'diag_seek_hook'),           # add ip, r0, #0x27
    0x94e6c: (0xe92d4030, 'diag_power_state_hook'),     # push {r4, r5, lr}
    0x94d80: (0xe92d4030, 'diag_power_timer_hook'),     # push {r4, r5, lr}
    0xfc4fc: (0xe92d4ff8, 'diag_range_hook'),           # push {r3-r11, lr}
    0x95f50: (0xe92d4010, 'diag_range_drop_hook'),      # push {r4, lr}
    # Next-track read-ahead block of 0xa13e8, one site per native test.
    0xa1494: (0xe3500000, 'diag_stage1_hook'),          # cmp r0, #0
    0xa14b8: (0xe3510000, 'diag_stage2_hook'),          # cmp r1, #0
    0xa14c8: (0xe3500000, 'diag_stage3_hook'),          # cmp r0, #0
    0xa14f0: (0xe1b05000, 'diag_stage4_hook'),          # movs r5, r0
    0xa1520: (0xe3500000, 'diag_stage5_hook'),          # cmp r0, #0
    0xa1534: (0xe3500000, 'diag_stage6_hook'),          # cmp r0, #0
    0xa1548: (0xe1500001, 'diag_stage7_hook'),          # cmp r0, r1
    0xa155c: (0xe3500000, 'diag_stage8_hook'),          # cmp r0, #0
    0xa1580: (0xe3500000, 'diag_stage9_hook'),          # cmp r0, #0
    0xa1594: (0xe3100010, 'diag_stage10_hook'),         # tst r0, #0x10
    0xa15a4: (0xe3500000, 'diag_stage11_hook'),         # cmp r0, #0
    0xa15c8: (0xe3500000, 'diag_stage12_hook'),         # cmp r0, #0
}
EVENTS = {1: 'engine message', 2: 'UI got engine-state event', 3: 'UI 500 ms tick',
          4: 'check entered', 5: 'check reached players', 6: 'mapped engine state',
          7: 'position check', 8: 'NEXT TRACK at end of song', 9: 'log written',
          10: 'next-track core', 11: 'start track', 12: 'select track',
          13: 'early-handover gates', 14: 'early-handover span',
          15: 'read-ahead outcome changed', 16: 'slow read-ahead pass',
          17: 'file opened', 18: 'slow file read', 19: 'slow file read position', 20: 'disk flag changed',
          21: 'power-client message', 22: 'cache range requested', 23: 'cache range removed'}
STAGES = {0: 'block not entered', 1: 'setting +0x99', 2: 'setting +0xb80 / 0xbbb84', 3: '0xa393c',
          4: 'next track lookup', 5: 'already-cached check', 6: '0x235b68', 7: 'track kind',
          8: '0xfb894', 9: '0xe17a0', 10: 'flags bit 4', 11: '0xd9af4', 12: 'read-ahead request 0x87cec'}
RINGS, RECORD = {1: 512, 2: 2048, 3: 2048, 4: 2048}, struct.Struct('<4I')   # log version: ring entries
VERSION = 4     # 3 widens the caller field of power events; 4 tells an absolute seek from none
RING = RINGS[VERSION]


def apply(image, symbols):
    for site, (original, name) in SITES.items():
        if struct.unpack_from('<I', image, site)[0] != original:
            raise ValueError(f'unexpected native instruction at diagnostic site {site:#x}')
        target = symbols[name]
        if target < 0x7358c0 or target & 3 or target+4 > len(image):
            raise ValueError('invalid diagnostic trampoline placement')
    for site, (_, name) in SITES.items():
        struct.pack_into('<I', image, site, branch(site, symbols[name]))
    return sorted(SITES)


def parse(data):
    """Return events oldest first as (microseconds, code, a, b)."""
    if len(data) < 16: raise ValueError('not a handover log')
    magic, version, head, total = struct.unpack_from('<4I', data)
    size = RINGS.get(version)
    if magic != 0x31564f48 or size is None or head >= size or len(data) < 16+size*RECORD.size:
        raise ValueError('not a handover log')
    ring = [RECORD.unpack_from(data, 16+i*RECORD.size) for i in range(size)]
    ordered = ring[head:]+ring[:head] if total >= size else ring[:head]
    return [event for event in ordered if event[1]]


def version(data):
    return struct.unpack_from('<I', data, 4)[0]


def power(a, log_version=VERSION):
    """(timed form, client, caller) of a power event."""
    if log_version < 3: return a >> 31, a >> 20 & 0x7ff, (a & 0xfffff) << 2
    return a >> 31, a >> 24 & 0x7f, (a & 0xffffff) << 2


def seek_mode(b, log_version=VERSION):
    """How the last seek before a read event was made."""
    mode = b >> 23 & 3
    if mode == 3 and log_version < 4: return 'absolute, or none since the open'
    return ('from the current position', 'from the end', 'none since the open', 'absolute')[mode]


def open_name(b):
    return b.to_bytes(4, 'big').replace(b'\0', b'').decode('latin1')


def render(events, log_version=VERSION):
    lines, previous, engine = [], None, None
    for time, code, a, b in events:
        step = '' if previous is None else f'+{((time-previous) & 0xffffffff)/1000:9.1f} ms'
        since = ''
        if code == 1: engine = time
        elif engine is not None: since = f'  ({((time-engine) & 0xffffffff)/1000:.1f} ms after engine message)'
        detail = {1: f'type {a} payload {b:#x}', 2: f'gates {a:#x}', 6: f'state {a}',
                  7: f'threshold {a} ms, position {b} ms', 8: f'last state {a}, last position {b} ms',
                  9: f'open {a:#x} write {b:#x}', 10: f'flags {a:#x}, play state {b}',
                  11: f'track {a:#x}, flags {b:#x}', 12: f'track {a:#x}, argument {b:#x}',
                  13: (f'stream 2b8={a & 255} 2b9={a >> 8 & 255} 2b6={a >> 16 & 255} '
                       f'setting 7e0={a >> 24 & 15} 7e1={a >> 28}, end {b} ms'),
                  14: f'{a} to {b}',
                  15: (f'stopped at {STAGES.get(a & 255, a & 255)} with value {a >> 16:#x}, '
                       f'{a >> 8 & 255} already cached, first next track {b:#x}'),
                  16: f'{a / 1000:.1f} ms, last stage {STAGES.get(b, b)}',
                  17: f'descriptor {a & 0xffffff}, path of {a >> 24} characters ending {open_name(b)!r}',
                  18: (f'descriptor slot {b >> 25}, {(b >> 13 & 1023) * 1.024:.0f} ms for {(b & 8191) << 7} bytes, '
                       f'last seek to {a} ({seek_mode(b, log_version)})'),
                  19: f'{a} bytes after that seek, caller {b:#x}', 20: f'settings+0xb80 = {a}',
                  21: (f"{'timer' if power(a, log_version)[0] else 'state'} client {power(a, log_version)[1]} value {b}, "
                       f'caller {power(a, log_version)[2]:#x}'),
                  22: f'offset {a}, length {b} ({b / 524160:.2f} blocks)', 23: f'offset {a}, length {b}'}.get(code, '')
        lines.append(f'{time/1e6:12.3f} s {step:>14s}  {str(EVENTS.get(code, code)):28s} {detail}{since}')
        previous = time
    return '\n'.join(lines)


if __name__ == '__main__':
    data = Path(sys.argv[1]).read_bytes()
    print(render(parse(data), version(data)))
