/* 25.1.3 only. Let a slide run level with decoding, never at audio's cost.
 *
 * The kernel keeps its ready list in ascending priority order and puts an
 * equal task behind the others. Apple runs the interface at 52, the main
 * CPU's half of MP3 and AAC decoding at 7 and the PCM queue at 6. While a
 * slide is moving the interface borrows 7. It then takes turns with the
 * decoder and goes ahead of file, disk and artwork work. No other task's
 * priority is ever written.
 *
 * Gapless playback comes first. The interface borrows only while safe()
 * holds and goes back to 52 at the first message where it does not:
 *  - MP3 or AAC is playing with at least LEAD ms of the song left;
 *  - NEED decoded slots are waiting, 0.25 s or more at any sample rate;
 *  - the level has not fallen by FALL slots, which is how a decoder that is
 *    short of input or opening the next file looks.
 * A slide that loses the loan does not ask again.
 *
 * Apple's own active byte says whether a slide is running, so a stop from any
 * task always wins. Only the interface task changes its priority, between its
 * own messages or inside its own stop. The loan covers the slide's timer and
 * redraws. Every other message runs at 52, since some native code polls a flag
 * that a lower task clears. While the interface waits for a message the loan
 * costs the other tasks nothing.
 *
 * Two Music events rebuild Now Playing on the interface task itself, where
 * priority cannot help. The moving frames are snapshots. Keep both events
 * back until the slide ends or WAIT has passed.
 */
typedef unsigned int u32;
typedef unsigned char u8;
#define W(p, o) (*(volatile u32 *)((u32)(p) + (o)))
#define B(p, o) (*(volatile u8 *)((u32)(p) + (o)))
#define CODE __attribute__((section(".slide_code"), noinline))
#define STATE __attribute__((section(".slide_state")))
#define CLOCK W(0x60005010, 0)
#define CURRENT ((u32 (*)(void))0xd6aac)
#define PRIORITY ((u32 (*)(u32))0xa63b8)
#define SET_PRIORITY ((u32 (*)(u32, u32))0xa6198)
#define MUTEX_MODE ((u32 (*)(u32, u32))0xa61f8)
#define CREATE_MUTEX ((void (*)(u32 **))0xbfdcc)
#define MUSIC ((u32 (*)(u32, const u32 *))0x1eccdc)
#define POST ((u32 (*)(u32, u32, u32, u32, u32))0x13d6d4)
#define MUSIC_UI W(0x1081da18, 0)
#define ACTIVE(transition) B(transition, 0xb0)   /* set at 2028d0 */
#define CODEC B(0x14939f60, 0x2e34)   /* 0 MP3, 10 AAC */
#define RING W(0x149388b0, 0x5c)      /* TPCMQUEUE, 16 slots of 28 bytes */
enum { INTERFACE = 52, SLIDE = 7, LEAD = 4000, NEED = 12, FALL = 3,
       LIMIT = 600000, WAIT = 600000, REFRESH = 0x63800026, LIMITS = 0x63800027,
       TIMER = 0x74696d65, REDRAW = 0x77557064 };   /* 'time', 'wUpd' */

/* Another task may clear `slide` and ring the bell. The rest is the
 * interface task's alone. The bell is an object for Apple's MsgS handler at
 * 13d368, which finds the method at +30 of its first word and the receiving
 * task at +c. */
struct slide { u32 slide, lent, spent, peak, since, held, rung, first; struct { u32 methods, unused[2], task; } bell; };
STATE volatile struct slide ipod55g_slide_state;
#define S ipod55g_slide_state
extern const u32 ipod55g_slide_bell[1];   /* the address of wake, in the .S file */

/* The test Apple's Music bridge makes at 1e9470 before a direct call. */
CODE u32 ipod55g_slide_owner(void) {
    u32 ui = MUSIC_UI, task = ui ? W(ui, 0xc) : 0;
    return task && CURRENT() == task;
}

CODE u32 ipod55g_slide_running(void) {
    u32 slide = S.slide;
    return slide && ACTIVE(slide);
}

/* Slots published by the decoder (8) or queued to the output (9). Slots in
 * transit count as empty. The elapsed time can be a 500 ms tick old. */
CODE u32 ipod55g_slide_safe(void) {
    u32 ui = MUSIC_UI, query = ui ? W(ui, 0x1c) : 0, prefs = query ? W(query, 0xca0) : 0;
    u32 player = prefs ? W(prefs, 4) : 0, level = 0;
    if (!player || !W(player, 0x2a4)) return 0;
    u32 state = W(player, 0x2768), elapsed = W(player, 0x2778), length = W(player, 0x2998);
    if (state == 2) return !S.spent;   /* paused, so nothing is draining */
    if (state != 1 || length <= elapsed || length - elapsed < LEAD) return 0;
    /* Their blocks last 21 ms or more. Other formats keep Apple's order. */
    if (CODEC != 0 && CODEC != 10) return 0;
    u32 ring = RING, slot = ring && W(ring, 0x1c) == 16 ? W(ring, 0x30) : 0;
    if (!slot) return 0;
    for (u32 i = 0; i < 16; ++i, slot += 28)
        level += (u8)(B(slot, 16) - 8) < 2;
    if (level > S.peak) S.peak = level;
    if (level + FALL <= S.peak) S.spent = 1;
    return level >= NEED && !S.spent;
}

/* Interface task only, like update, begin and idle. */
CODE void ipod55g_slide_lower(void) {
    if (S.lent) {
        S.lent = 0;
        SET_PRIORITY(0, INTERFACE);
    }
}

CODE void ipod55g_slide_update(void) {
    if (!ipod55g_slide_running() || !ipod55g_slide_safe()) {
        if (S.lent) S.spent = 1;
        ipod55g_slide_lower();
    } else if (!S.lent && PRIORITY(0) == INTERFACE) {   /* never on an inherited level */
        S.lent = 1;
        SET_PRIORITY(0, SLIDE);
        if (!ipod55g_slide_running()) ipod55g_slide_lower();
    }
}

/* Any task. Wake the interface for whatever is held. Apple's handler calls the
 * object in a message and takes a null event, so nothing is allocated here or
 * freed there. Only the fixed message pool or the queue can refuse. */
CODE void ipod55g_slide_ring(void) {
    u32 ui = MUSIC_UI;
    if (S.rung || !ui) return;
    S.bell.methods = (u32)ipod55g_slide_bell - 0x30;
    S.bell.task = W(ui, 0xc);
    S.rung = 1;
    if (!POST(0, (u32)&S.bell, 1, 0, 0)) S.rung = 0;   /* idle tries again */
}

/* Interface task only. Run what is held at Apple's priority, unless a slide
 * still has time. Apple posts the time limits before the refresh. Neither
 * handler reads the event beyond its code. */
CODE void ipod55g_slide_flush(void) {
    u32 held = S.held, ui = MUSIC_UI, event[2] = {0, LIMITS};
    if (!held || !ui || (ipod55g_slide_running() && CLOCK - S.first < WAIT)) return;
    S.held = 0;
    ipod55g_slide_lower();
    if (held & 2) MUSIC(ui, event);
    event[1] = REFRESH;
    if (held & 1) MUSIC(ui, event);
}

/* The bell's message has arrived. */
CODE void ipod55g_slide_wake(void) {
    S.rung = 0;
    ipod55g_slide_flush();
}

/* The clock at 202ea8 starts after both snapshots are complete. */
CODE void ipod55g_slide_begin(u32 transition) {
    if (!ipod55g_slide_owner()) return;
    ipod55g_slide_lower();
    S.slide = transition;
    S.spent = S.peak = 0;
    S.since = CLOCK;
    ipod55g_slide_update();
}

/* 202100, before any teardown. */
CODE void ipod55g_slide_end(void) {
    if (S.lent && ipod55g_slide_owner()) ipod55g_slide_lower();
}

/* 202180 and 203108, the only places that clear an active byte, just after
 * the store. Any task. Music stores `held` before it reads the byte and this
 * reads `held` after the byte is clear, so one of them always sees the other. */
CODE void ipod55g_slide_stopped(u32 transition) {
    if (S.slide == transition) S.slide = 0;
    if (S.held) ipod55g_slide_ring();
}

/* 1eebcc. REFRESH repaints the song, LIMITS its time limits. All other events
 * keep their place. The wait counts from the first one kept back, across any
 * number of slides. */
CODE u32 ipod55g_slide_music(u32 music, const u32 *event) {
    u32 kind = event[1] - REFRESH;
    if (kind > 1 || !ipod55g_slide_owner() || !(S.held || ipod55g_slide_running()))
        return MUSIC(music, event);
    S.rung = 0;   /* a lost bell cannot stay pending, and a second one is harmless */
    if (!S.held) S.first = CLOCK;
    S.held |= 1u << kind;
    ipod55g_slide_flush();
    return 1;
}

/* Every message loop calls this before a message. A timer message names its
 * timer at +12. The limit ends a slide whose timer never arrives. */
CODE void ipod55g_slide_idle(const u32 *message) {
    if (!(S.slide | S.lent | S.held) || !ipod55g_slide_owner()) return;
    if (!ipod55g_slide_running() || CLOCK - S.since >= LIMIT) S.slide = 0;
    u32 slide = S.slide, due = S.held && (!slide || CLOCK - S.first >= WAIT);
    if (slide && !due && (message[0] == REDRAW || (message[0] == TIMER && message[3] == slide + 0xbc))) {
        ipod55g_slide_update();
        return;
    }
    ipod55g_slide_lower();
    if (due) ipod55g_slide_ring();
}

/* 1651b8. The display worker (49) and the slide share this lock on every
 * frame. Without inheritance file and disk tasks would keep the worker, and
 * so the slide, waiting. Apple sets the same mode on its own locks at a2174. */
CODE void ipod55g_display_mutex(u32 **lock) {
    CREATE_MUTEX(lock);
    if (*lock && **lock) MUTEX_MODE(**lock, 1);
}
