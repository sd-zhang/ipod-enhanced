/* 4.3.1.1 only. Let a slide run level with decoding, never at audio's cost.
 *
 * The kernel keeps its ready list in ascending priority order and puts an
 * equal task behind the others. Apple runs the interface at 52, the main
 * CPU's half of MP3 and AAC decoding at 7 and the PCM queue at 6. While a
 * slide is moving the interface borrows 7. It then takes turns with the
 * decoder and goes ahead of file and disk work. No other task's priority is
 * ever written.
 *
 * Gapless playback comes first. safe() must hold when the loan starts and at
 * every later message, or the interface goes back to 52 for that slide:
 *  - MP3 or AAC is playing with at least LEAD ms of the song left;
 *  - NEED decoded slots are waiting, 0.25 s or more at any sample rate;
 *  - the level has not fallen by FALL slots, which is how a decoder that is
 *    short of input or opening the next file looks.
 *
 * Apple's own active byte says whether a slide is running, so a stop from any
 * task always wins. Only the interface task changes its priority, between its
 * own messages or inside its own stop. The loan covers the slide's timer and
 * redraws. Every other message runs at 52, since native code may poll a flag
 * that a lower task clears. While the interface waits for a message the loan
 * costs the other tasks nothing.
 */
typedef unsigned int u32;
typedef unsigned char u8;
#define W(p, o) (*(volatile u32 *)((u32)(p) + (o)))
#define B(p, o) (*(volatile u8 *)((u32)(p) + (o)))
#define CLOCK W(0x60005010, 0)
#define CURRENT ((u32 (*)(void))0x9f9bc)
#define PRIORITY ((u32 (*)(u32))0x965e0)
#define SET_PRIORITY ((u32 (*)(u32, u32))0x963c8)
#define MUSIC_UI W(0x1041f138, 0)
#define ACTIVE(controller) B(controller, 0x98)   /* set at d30a8, cleared at d3ba4 */
#define ENGINE 0x144a91fcu
enum { INTERFACE = 52, SLIDE = 7, LEAD = 4000, NEED = 12, FALL = 3, LIMIT = 600000,
       TIMER = 0x74696d65, REDRAW = 0x77557064 };   /* 'time', 'wUpd' */

/* Another task may clear `slide`. The rest is the interface task's alone. */
static volatile struct { u32 slide, lent, spent, peak, since; } S;

/* The test Apple's Music bridge makes at 892dc before a direct call. */
static u32 owner(void) {
    u32 ui = MUSIC_UI, task = ui ? W(ui, 0xc) : 0;
    return task && CURRENT() == task;
}

static u32 running(void) {
    u32 slide = S.slide;
    return slide && ACTIVE(slide);
}

/* Slots published by the decoder (8) or queued to the output (9). Slots in
 * transit count as empty. The elapsed time can be a 500 ms tick old. */
static u32 safe(void) {
    u32 ui = MUSIC_UI, query = ui ? W(ui, 0x1c) : 0, prefs = query ? W(query, 0) : 0;
    u32 player = prefs ? W(prefs, 4) : 0;
    if (!player || !W(player, 0x2a4)) return 0;
    u32 state = W(player, 0x2768), elapsed = W(player, 0x2778), length = W(player, 0x2998);
    if (state == 2) return !S.spent;   /* paused, so nothing is draining */
    if (state != 1 || length <= elapsed || length - elapsed < LEAD) return 0;
    /* gapless_trim_slot_count gives MP3 (0) and AAC (10) up to 28 slots of
     * 21 ms or more. Apple Lossless and anything else keep Apple's order. */
    u32 codec = B(ENGINE, 0x2e54), queue = W(ENGINE, 0x2e80);
    if ((codec != 0 && codec != 10) || !queue) return 0;
    u32 ring = W(queue, 0x60), slots = ring ? W(ring, 0x1c) : 0;
    u32 slot = slots >= 16 && slots <= 32 ? W(ring, 0x30) : 0, level = 0;
    if (!slot) return 0;
    for (u32 i = 0; i < slots; ++i, slot += 16)
        level += (u8)(B(slot, 8) - 8) < 2;
    if (level > S.peak) S.peak = level;
    if (level + FALL <= S.peak) S.spent = 1;
    return level >= NEED && !S.spent;
}

/* Interface task only, like every routine below except the first line of end. */
static void lower(void) {
    if (S.lent) {
        S.lent = 0;
        SET_PRIORITY(0, INTERFACE);
    }
}

static void update(void) {
    if (!running() || !safe()) {
        if (S.lent) S.spent = 1;
        lower();
    } else if (!S.lent && PRIORITY(0) == INTERFACE) {   /* never on an inherited level */
        S.lent = 1;
        SET_PRIORITY(0, SLIDE);
        if (!running()) lower();
    }
}

/* Before d2c58 starts the clock, with both views prepared. Apple takes no
 * lock here, so another task may already have stopped the controller. */
void slide_begin(u32 controller) {
    if (!owner()) return;
    lower();
    S.slide = controller;
    S.spent = S.peak = 0;
    S.since = CLOCK;
    update();
}

/* d3b2c ends, cancels and replaces every slide, from any task. */
void slide_end(u32 controller) {
    if (S.slide == controller) S.slide = 0;
    if (S.lent && owner()) lower();
}

/* Every message loop calls this before a message. A timer message names its
 * timer at +12. The limit ends a slide whose timer never arrives. */
void slide_idle(const u32 *message) {
    if (!(S.slide | S.lent) || !owner()) return;
    if (!running() || CLOCK - S.since >= LIMIT) S.slide = 0;
    u32 slide = S.slide;
    if (slide && (message[0] == REDRAW || (message[0] == TIMER && message[3] == slide + 0xa4))) update();
    else lower();
}
