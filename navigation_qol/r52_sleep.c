/* 4G 4.3.1.1. Only the UI task follows live queue, request and timer
 * pointers. The decoder publishes one scalar after the original EOF drain. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define WORD(p, o) (*(volatile u32 *)((u8 *)(p) + (o)))
#define PTR(p, o) ((u8 *)WORD(p, o))
#define HALF(p, o) (*(volatile u16 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))
#define ACTIVE CALL(0x6446c, u8 *(*)(u8 *))
#define ITEM CALL(0x6e400, u8 *(*)(u8 *, u32, u32, u32))
#define HANDOFF ((u8 *)0x1452f030)
#define SELECTED WORD(0x1452f080, 0x20)
#define MANUAL 0x80000000u

enum { OFF, TRACK, ALBUM, DISC };
#ifdef R64
#define LAST_MODE DISC
#define GROUPED(m) ((m) >= ALBUM)
#else
#define LAST_MODE ALBUM
#define GROUPED(m) ((m) == ALBUM)
#endif
struct sleep_timer {
    u32 mode, finished; /* ABI with r52_sleep.S and the Sleep Timer menu */
    u32 cookie, entry, next, pending, neighbor, count;
#ifdef R61
    u32 order, revision;
#endif
};
_Static_assert(__builtin_offsetof(struct sleep_timer, finished) == 4, "decoder marker");
_Static_assert(__builtin_offsetof(struct sleep_timer, pending) == 20, "native stop");
volatile struct sleep_timer sleep_state;
#define S sleep_state

static u8 *transport(u8 *ui) {
    u8 *query = ui ? PTR(ui, 0x1c) : 0;
    u8 *prefs = query ? PTR(query, 0) : 0;
    u8 *audio = prefs ? PTR(prefs, 4) : 0;
    return audio && PTR(query, 0x44) == PTR(audio, 0x2a4) ? audio : 0;
}

static u32 generation(u8 *request) {
    /* Only the extended request identified by gapless_stage_successor
     * contains a cookie. A retired request may still be on the list. */
    if (!request || request != PTR(HANDOFF, 40) || request[0x2b6] != 1 ||
        WORD(request, 0x14) != 0x74706c79 ||
        (WORD(request, 0x24) != 0x46494c45 && WORD(request, 0x24) != 0x4d46494c))
        return 0;
    u32 cookie = WORD(request, 0x2cc);
    return (cookie & ~MANUAL) == WORD(HANDOFF, 0) ? cookie : 0;
}

static u8 *track(u8 *queue, u8 *item) {
    return item && PTR(item, 0) == queue && WORD(item, 0x10) &&
           !(item[0x1d] & 1) ? PTR(item, 0x20) : 0;
}

/* 4e028 uses 78604 for artist (query+270) and 785b8 for album (+670).
 * The index can deduplicate strings with different database IDs. Keep
 * only one borrowed pointer alive at a time, just as in the album sorter. */
static int same_text(u8 *a, u8 *b, u32 offset) {
    if (WORD(a, offset) == WORD(b, offset))
        return 1;
    if (!WORD(a, offset) || !WORD(b, offset))
        return 0;
    u16 name[256], *other = 0;
    u32 size = 0;
    u8 *db = PTR(a, 0);
    u8 *table = db + (offset == 0x30 ? 0x134 : 0xdc);
    if (CALL(0x76c90, int (*)(u8 *, u32, u16 *))(table, WORD(a, offset), name) ||
        !name[0] || name[0] > 255 ||
        CALL(0x76af8, int (*)(u8 *, u32, u16 **, u32 *))
            (table, WORD(b, offset), &other, &size) || !other || !size)
        return -1;
    return size == 2u * name[0] &&
        !CALL(0x413d0, int (*)(u8 *, u16 *, u32, u16 *, u32))
            (db, name + 1, name[0], other, size / 2);
}

/* Forward, contiguous playback only. Compilations may have multiple
 * artists. Only End of Disc stops at a disc change inside the album. */
static int forward(u8 *audio, u8 *queue) {
#ifdef R61
    /* Selector 39 resolves the active sort. Only edits require order 0/1. */
    const u32 last_order = 38;
#else
    const u32 last_order = 1;
#endif
    return queue && !audio[0x233] && !(queue[0xe4] & 1) &&
           !(queue[0xe5] & 2) && WORD(queue, 0xa8) <= last_order;
}

static u32 neighbor_id(u8 *item) {
    u8 *next = PTR(item, 8);
    return next ? WORD(next, 0x10) : 0;
}

static int boundary(u8 *audio, u8 *queue, u8 *current, u8 *a, u32 *following, u32 mode) {
    u8 *root = PTR(queue, 0x24);
    if (!root || !WORD(a, 0x30) || !PTR(a, 0) || !forward(audio, queue))
        return 0;
    u32 count = HALF(root, 0x2e);
    u32 rank = CALL(0x7205c, u32 (*)(u8 *, u32, u32))(current, 39, 0);
    if (rank >= count || ITEM(queue, 39, 0, rank) != current)
        return 0;
    if (rank + 1 == count)
        return 1;
    u8 *next = ITEM(queue, 39, 0, rank + 1);
    u8 *b = track(queue, next);
    if (!b || PTR(b, 0) != PTR(a, 0) || next == current)
        return 0;
#ifdef R64
    /* Monochrome disc number, independent of total. Untagged means disc 1. */
    if (mode == DISC) {
        u32 first = HALF(a, 0x88), second = HALF(b, 0x88);
        if ((first ? first : 1) != (second ? second : 1))
            return 1;
    }
#else
    (void)mode;
#endif
    int same = same_text(a, b, 0x30);
    if (same == 1 && !(a[0x11] & b[0x11] & 2))
        same = same_text(a, b, 0x28);
    if (same < 0 || (same && HALF(queue, 0xdc) == 2))
        return 0;
    if (same)
        *following = WORD(next, 0x10);
    return 1;
}

static int bind(u8 *audio, u32 mode, u32 cookie, int commit) {
    u8 *queue = PTR(audio, 0x2a4);
    u8 *item = PTR(audio, 0x2a8);
    u8 *a = track(queue, item);
    u32 next = 0;
    if (!queue || WORD(queue, 4) != 0x706c7374 || !a ||
        (GROUPED(mode) && !boundary(audio, queue, item, a, &next, mode)))
        return 0;
    if (!commit)
        return 1;
    S.next = next;
    S.cookie = cookie;
    S.entry = WORD(item, 0x10);
    if (GROUPED(mode)) {
        S.neighbor = neighbor_id(item);
        S.count = HALF(PTR(queue, 0x24), 0x2e);
#ifdef R61
        S.order = WORD(queue, 0xa8);
        S.revision = WORD(queue, 0xe0);
#endif
    }
    if (!S.next) {
        /* Withdraw only the UI-owned prospective successor. Never change
         * decoder PHASE, the file list or already published generations. */
        WORD(HANDOFF, 44) = 0;
    }
    return 1;
}

static int inspect(u8 *ui, u32 mode, int commit) {
    if (!mode)
        return 1;
    u8 *audio = transport(ui);
    if (!audio || mode > LAST_MODE || (commit && WORD(ui, 0x1868) != 65535) ||
        (WORD(audio, 0x2768) != 1 && WORD(audio, 0x2768) != 2) ||
        audio[0x29b0] || audio[0x29d5] || WORD(HANDOFF, 32) || WORD(HANDOFF, 56))
        return 0;
    u8 *request = ACTIVE(audio);
    u32 cookie = generation(request);
    /* Between the engine's end notification and the UI poll an active
     * request can already be over. Its drain cannot be claimed retroactively. */
    return cookie && cookie == SELECTED &&
        CALL(0xdc6b8, int (*)(u8 *))(request + 0x14) > 0 &&
        bind(audio, mode, cookie, commit) &&
        !WORD(HANDOFF, 32) && !WORD(HANDOFF, 56) && cookie == SELECTED &&
        cookie == generation(ACTIVE(audio));
}

int sleep_available(u8 *ui, u32 mode) {
    return inspect(ui, mode, 0);
}

#ifdef R61
/* Same visibility events as c81ec. No minute alarm or persisted setting. */
void sleep_cancel(void) {
    if (S.mode) {
        S.mode = OFF;
        CALL(0xc7f20, void (*)(u32))(0x27800008);
    }
}
#else
#define sleep_cancel() (S.mode = OFF)
#endif

__attribute__((section(".text.arm_timer")))
int sleep_arm(u8 *ui, u32 mode) {
    sleep_cancel();
    S.pending = S.finished = 0;
    if (!inspect(ui, mode, 1))
        return 0;
    S.mode = mode;
#ifdef R61
    if (mode) {
        CALL(0xc7f20, void (*)(u32))(0x27800007);
        CALL(0x39b2c, void (*)(u8 *, u32, u32))(ui, 0x53747220, 0x3366);
    }
#endif
    return 1;
}

/* Called from 89d80 before the normal gapless prospect is published.
 * Only a live automatic successor can continue a multi-song timer. */
int sleep_monitor(u8 *audio, u8 *request) {
    if (request != ACTIVE(audio))
        return 0;
    u32 cookie = generation(request);
    u8 *item = PTR(audio, 0x2a8);
    if (!cookie || !item || !WORD(audio, 0x2768) || audio[0x29b0])
        goto cancel;
    if (cookie != S.cookie) {
        u32 next = (S.cookie + 1) & ~MANUAL;
        if (!S.next || S.next != WORD(item, 0x10) || cookie != (next ? next : 1) ||
            !bind(audio, S.mode, cookie, 1))
            goto cancel;
    } else if (S.entry != WORD(item, 0x10)) {
        goto cancel;
    }
    if (GROUPED(S.mode)) {
        u8 *queue = PTR(audio, 0x2a4);
        if (!forward(audio, queue) || !PTR(queue, 0x24))
            goto cancel;
        /* Move Next can leave both the count and playlist revision intact.
         * Check the live forward link's entry ID before publishing. */
        if ((S.neighbor != neighbor_id(item) ||
#ifdef R61
             S.order != WORD(queue, 0xa8) || S.revision != WORD(queue, 0xe0) ||
#endif
             S.count != HALF(PTR(queue, 0x24), 0x2e)) &&
#ifdef R64
            !bind(audio, S.mode, cookie, 1))
#else
            !bind(audio, ALBUM, cookie, 1))
#endif
            goto cancel;
        if (S.next && HALF(queue, 0xdc) == 2)
            goto cancel;
    }
    if (S.next)
        return 0;
    WORD(HANDOFF, 44) = 0;
    return 1;
cancel:
    sleep_cancel();
    return 0;
}

/* 89eec is only an estimate. 89f2c sees the engine ended. Even there a
 * forced completion or failed decoder has no clean, drained generation. */
int sleep_advance(u8 *audio, u8 *request, int terminal) {
    /* The native elapsed threshold also runs on a deferred old request.
     * Never let its estimate advance a different, protected track. */
    if (request != ACTIVE(audio))
        return 1;
    if (S.next || generation(request) != S.cookie)
        return 0;
    if (!terminal)
        return 1;
    if (S.finished != S.cookie || SELECTED != S.cookie) {
        sleep_cancel();
        return 0;
    }
    S.pending = 1;
    return 1;
}

/* 89c60 has released the list iterator. The original expiry at 7c85c
 * performs the app and output veto checks and, if permitted, all of
 * d1594 including the native transport stop and sleep notification. */
void sleep_finish(u8 *audio) {
    if (!S.pending || !S.mode)
        return;
    sleep_cancel();
#ifdef R61
    S.pending = 0;
#endif
    u8 *item = PTR(audio, 0x2a8);
    u8 *a = track(PTR(audio, 0x2a4), item);
    if (!a || WORD(item, 0x10) != S.entry || generation(ACTIVE(audio)) != S.cookie ||
        WORD(audio, 0x2768) != 1 || audio[0x29b0] || audio[0x29d5])
        return;
    /* Preserve a8004..a8024 completion bookkeeping exactly once. */
    if (!CALL(0x92d2c, int (*)(u8 *))(a))
        CALL(0x493f4, void (*)(u8 *, u32))(a, 1);
    u8 *owner = CALL(0x70290, u8 *(*)(void))();
    u8 *ui = owner ? PTR(owner, 0x18) : 0;
#ifdef R61
    /* Native Next after iterator release. Bit 4 follows automatic order,
     * bit 0 selects without starting playback. A null successor clears it. */
    if (transport(ui) != audio || owner[0x98] || WORD(ui, 0x1868) != 65535)
        return;
    CALL(0xa8904, void (*)(u8 *, u32))(audio, 0x11);
    if (!WORD(audio, 0x2768) && !S.mode && WORD(ui, 0x1868) == 65535)
        CALL(0x7c85c, void (*)(u8 *))(owner);
#else
    if (transport(ui) == audio && !owner[0x98] && WORD(ui, 0x1868) == 65535)
        CALL(0x7c85c, void (*)(u8 *))(owner);
    /* If power is vetoed the completed song must still stop, even with
     * Repeat One set. Never stop a replacement request. */
    if (S.pending && WORD(audio, 0x2768) == 1 && generation(ACTIVE(audio)) == S.cookie)
        CALL(0xa9e34, void (*)(u8 *, u32))(audio, 0);
    S.pending = 0;
#endif
}
