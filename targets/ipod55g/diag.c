/* 5.5G 1.3 track-handover diagnostics. Built only by build.py --diag.
 *
 * Records when the audio engine reports a state change, when the Music UI
 * receives that report, when its periodic check runs and what it sees, when
 * Next Track is requested and which native routine it hands the next song to.
 * Events go to a ring in the extension's BSS and, three seconds after the
 * engine reports paused or stopped, to iPod_Control\handover.log through the
 * native file calls the Preferences writer uses. Nothing is written while the
 * engine reports playback.
 *
 * Hooks run in native task context with every register and flag restored by
 * diag_hooks.S. Updates are not atomic; a lost update only miscounts.
 */
typedef unsigned int u32;
typedef unsigned char u8;

#define NOW       ((u32 (*)(void))0xa0b10)                          /* native microsecond clock */
#define FILE_OPEN ((int (*)(void *, u32, u32, u32 *))0xa449c)       /* path spec, type, mode, handle */
#define FILE_WRITE ((int (*)(u32, const void *, u32, u32, u32 *))0xa4d84)
#define FILE_CLOSE ((int (*)(u32))0xa4400)

enum {
    EV_ENGINE = 1,      /* a: message type, b: first payload word (engine state for type 0) */
    EV_UI_STATE = 2,    /* a: gate flags, ui+0x6dc | player+0x233 << 8 | player+0x234 << 16 */
    EV_UI_TICK = 3,     /* 500 ms Music UI timer */
    EV_CHECK_ENTER = 4, /* periodic check 0xa13e8 entered */
    EV_CHECK_PLAYERS = 5, /* its next-track pre-cache block finished */
    EV_CHECK_STATE = 6, /* a: mapped engine state from 0x113e10 */
    EV_POSITION = 7,    /* a: threshold ms, b: position ms */
    EV_NEXT_TRACK = 8,  /* a: last mapped state, b: last position ms */
    EV_LOG_WRITE = 9,   /* a: open result, b: write result */
    EV_NEXT_CORE = 10,  /* 0xac4c4, automatic or manual. a: flags, b: player+0x2768 */
    EV_START = 11,      /* 0xac6f4. a: track, b: flags */
    EV_SELECT = 12,     /* 0xeb610. a: track, b: third argument */
    EV_EARLY = 13,      /* early-handover gates at 0xd1b58. a: stream+0x2b8 | +0x2b9 << 8 |
                           +0x2b6 << 16 | settings+0x7e0 << 24 | settings+0x7e1 << 28,
                           b: stream+0x2a4 */
    EV_EARLY_SPAN = 14, /* a: stream+0x2a8, b: stream+0x2ac */
    EV_READ_AHEAD = 15, /* outcome of one pass of the next-track read-ahead block in 0xa13e8,
                           kept when it differs from the previous pass. a: last stage reached |
                           tracks found already cached << 8 | low 16 bits of that stage's value << 16,
                           b: first next track examined */
    EV_SLOW_PASS = 16,  /* a pass of that block took over 20 ms. a: microseconds, b: last stage */
    SLOW_PASS_US = 20000,
    EV_OPEN = 17,       /* file opened through 0x120ee0. a: path length << 24 | descriptor (24 bits),
                           b: the four characters before the last dot */
    EV_READ = 18,       /* a read through 0x225594 took 15 ms or more, or 2 ms or more around a track
                           change. a: offset of the last seek on this descriptor, b: descriptor slot
                           << 25 | seek mode << 23 (3 absolute, 0 from the current position, 1 from the
                           end, 2 none since the open; versions before 4 wrote 3 for none
                           as well) | duration in 1.024 ms units (cap 1023) << 13 |
                           bytes >> 7 (cap 8191). Descriptors are multiples of four; slot is
                           (descriptor >> 2) & 127 */
    EV_READ_POS = 19,   /* follows EV_READ. a: bytes read on this descriptor since that seek,
                           b: caller's return address */
    EV_DISK = 20,       /* settings+0xb80 changed, sampled on the Music UI tick. a: new value */
    EV_POWER = 21,      /* power-client message. a: 1 << 31 for the timed form 0x94d80, else 0x94e6c |
                           client << 24 | caller's return address >> 2 (24 bits, so that
                           extension addresses fit; log version 2 had client << 20 and
                           20 bits), b: its second argument.
                           Kept for clients 5 and 6 always, others around a track change */
    EV_RANGE = 22,      /* a type-0 cache range requested through 0xfc4fc. a: file offset, b: length */
    EV_RANGE_DROP = 23, /* a type-0 cache range removed through 0x95f50. a: file offset, b: length */
    SLOW_READ_US = 15000, NOTABLE_READ_US = 2000, DESCRIPTORS = 128,
    RING = 2048, WINDOW_US = 3000000, QUIET_US = 3000000,
    NEAR_END_MS = 3000, NEAR_START_MS = 1500,
};

struct event { u32 time, code, a, b; };
struct log {
    u32 magic, version, head, total;       /* head: next slot; total: events ever recorded */
    struct event ring[RING];
};

static struct log diag_log;
static u32 window_start, window_open, written_total, last_engine, last_state, last_position;
static u32 near_boundary, engine_raw;   /* engine_raw: 0 playing, 1 paused, 2 stopped */
static u32 pass_start, pass_stage, pass_value, pass_cached, pass_first, kept_a, kept_b;
static u32 seek_at[DESCRIPTORS], seek_mode[DESCRIPTORS], since_seek[DESCRIPTORS];
static u32 disk_seen = 0xffffffff;

static void record(u32 code, u32 a, u32 b)
{
    struct event *e = &diag_log.ring[diag_log.head];
    e->time = NOW(); e->code = code; e->a = a; e->b = b;
    diag_log.head = (diag_log.head + 1) % RING;
    diag_log.total++;
}

/* Frequent events are kept only for three seconds after an engine state
 * report and, during playback, while the last compared position was within
 * three seconds of the track's end or 1.5 seconds of its start, so the ring
 * holds track changes rather than half-second ticks. */
static int in_window(void)
{
    if (window_open && NOW() - window_start >= WINDOW_US)
        window_open = 0;
    return window_open;
}

static int around_change(void)
{
    return (near_boundary && !engine_raw) || in_window();
}

/* Read-ahead stages, in native order. Each is the value the native code tests:
 *  1 settings+0x99          2 settings+0xb80 | (0xbbb84 result != 0) << 8
 *  3 0xa393c result         4 next track from 0x1968c0 (0: none)
 *  5 0x99ca4 result (nonzero: already cached, try the track after)
 *  6 0x235b68 result        7 track kind, compared with 'FILE'
 *  8 0xfb894 result         9 0xe17a0 result
 * 10 flags, bit 4 required 11 0xd9af4 result
 * 12 0x87cec result, the read-ahead request itself */
void diag_stage(u32 stage, u32 value)
{
    if (stage == 4 && !pass_first)
        pass_first = value;
    if (stage == 5 && value)
        pass_cached++;
    pass_stage = stage;
    pass_value = value;
}

static void end_pass(void)
{
    u32 a = pass_stage | (pass_cached & 0xff) << 8 | (pass_value & 0xffff) << 16;
    u32 took = NOW() - pass_start;
    if (a != kept_a || pass_first != kept_b) {
        kept_a = a; kept_b = pass_first;
        record(EV_READ_AHEAD, a, pass_first);
    }
    if (took > SLOW_PASS_US)
        record(EV_SLOW_PASS, took, pass_stage);
}

void diag_event(u32 code, u32 a, u32 b)
{
    switch (code) {
    case EV_CHECK_ENTER:
        pass_start = NOW();
        pass_stage = pass_value = pass_cached = pass_first = 0;
        break;
    case EV_CHECK_PLAYERS:
        end_pass();
        break;
    case EV_ENGINE:
        if (a == 2)                 /* position report, about once a second */
            break;
        if (a == 0) {               /* state report */
            last_engine = window_start = NOW();
            window_open = 1;
            engine_raw = b & 0xff;
        }
        record(code, a, b);
        return;
    case EV_CHECK_STATE:
        last_state = a;
        break;
    case EV_POSITION:               /* a: threshold, b: position */
        last_position = b;
        near_boundary = (a >= b && a - b < NEAR_END_MS) || b < NEAR_START_MS;
        break;
    case EV_NEXT_TRACK:
        record(code, last_state, last_position);
        return;
    case EV_UI_STATE:
    case EV_NEXT_CORE:
    case EV_START:
    case EV_SELECT:
        record(code, a, b);
        return;
    }
    if (around_change())
        record(code, a, b);
}

/* File activity. diag_hooks.S wraps the native open and read and notes each
 * seek, in whichever native task makes the call. */
static u32 slot_of(u32 descriptor)
{
    return (descriptor >> 2) & (DESCRIPTORS - 1);
}

void diag_open(u32 descriptor, const char *path)
{
    u32 length = 0, dot = 0, b = 0, slot = slot_of(descriptor);
    if ((int)descriptor >= 0) {             /* a failed open returns a negative code, not a descriptor */
        seek_at[slot] = since_seek[slot] = 0;
        seek_mode[slot] = 2;                /* no seek yet: native modes are -1, 0 and 1, kept as 3, 0 and 1 */
    }
    while (length < 255 && path[length]) {
        if (path[length] == '.')
            dot = length;
        length++;
    }
    if (!dot)
        dot = length;
    for (u32 i = 0; i < 4; i++)
        b |= (dot >= 4 - i ? (u8)path[dot - (4 - i)] : 0) << (24 - 8 * i);
    record(EV_OPEN, length << 24 | (descriptor & 0xffffff), b);
}

void diag_seek(u32 descriptor, u32 offset, u32 mode)
{
    u32 slot = slot_of(descriptor);
    seek_at[slot] = offset;
    seek_mode[slot] = mode & 3;
    since_seek[slot] = 0;
}

/* `bytes` is the count the native read stored for its caller, whatever status it returned. */
void diag_read(u32 descriptor, u32 requested, u32 started, u32 caller, u32 bytes)
{
    (void)requested;
    u32 took = NOW() - started, slot = slot_of(descriptor);
    if (took >= SLOW_READ_US || (took >= NOTABLE_READ_US && around_change())) {
        u32 units = took >> 10, blocks = bytes >> 7;
        if (units > 1023) units = 1023;
        if (blocks > 8191) blocks = 8191;
        record(EV_READ, seek_at[slot], slot << 25 | seek_mode[slot] << 23 | units << 13 | blocks);
        record(EV_READ_POS, since_seek[slot], caller);
    }
    since_seek[slot] += bytes;
}

void diag_range(u32 entry, u32 offset, u32 length, u32 type)
{
    (void)entry;
    if (type == 0)
        record(EV_RANGE, offset, length);
}

void diag_range_drop(u32 entry, const u32 *range)
{
    if (entry && range && range[5] == 0)        /* +0x14: type */
        record(EV_RANGE_DROP, range[3], range[2]);
}

void diag_power(u32 form_client, u32 value, u32 caller)
{
    u32 client = form_client & 0x7ff;
    if (client == 5 || client == 6 || around_change())
        record(EV_POWER, (form_client & 0x80000000) | (client & 0x7f) << 24 | ((caller >> 2) & 0xffffff), value);
}

void diag_disk(u32 value)
{
    if (value != disk_seen) {
        disk_seen = value;
        record(EV_DISK, value, 0);
    }
}

/* Called from the Music UI timer tick. Writes the log once the engine has
 * been paused or stopped for QUIET_US, and again on a later tick that finds
 * events recorded since, by any task, including during the write itself. */
void diag_flush(void)
{
    if (diag_log.total == written_total || !engine_raw || NOW() - last_engine < QUIET_US)
        return;
    struct { u32 volume; char path[28]; } spec = { 0, "iPod_Control\\handover.log" };
    u32 handle = 0, written = 0;
    diag_log.magic = 0x31564f48;    /* "HOV1" */
    diag_log.version = 4;
    int opened = FILE_OPEN(&spec, 0x64617461 /* 'data' */, 2, &handle);
    u32 holds = diag_log.total;     /* this open goes through the hooked native open and is itself recorded */
    int wrote = -1;
    if (!opened) {
        wrote = FILE_WRITE(handle, &diag_log, sizeof diag_log, 1, &written);
        FILE_CLOSE(handle);
    }
    record(EV_LOG_WRITE, (u32)opened, (u32)wrote);
    written_total = holds + 1;      /* what the file holds, and the receipt, which does not force another write */
}
