/* 4.3.1.1 only. MusicUI owns the session. The only live allocation across
 * disk mode is our own block, never an Apple track, entry or playlist. */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
#define W(p,o) (*(volatile u32 *)((u32)(p)+(o)))
#define H(p,o) (*(volatile u16 *)((u32)(p)+(o)))
#define B(p,o) (*(volatile u8 *)((u32)(p)+(o)))
#define F(a) ((u32 (*)(u32))(a))
#define F2(a) ((u32 (*)(u32,u32))(a))
#define F4(a) ((u32 (*)(u32,u32,u32,u32))(a))
#define LIMIT 16384
#define NONE 65535
#define UNRANKED 32767
#define MANUAL 0x80u /* r52_queue.c, per occurrence even for duplicate songs */
extern int queue_create(u8 *, u8 **);
extern u8 *queue_initial(u8 *, u32, u32, u32);

struct row {
    u32 lo, hi, scratch;
    u16 rank:15, manual:1;
    u16 link;
};
_Static_assert(sizeof(struct row) == 16 && LIMIT < UNRANKED, "USB snapshot bounds");
struct session {
    struct row *rows;
    u32 count, current, ms, shuffle, check;
};
static struct session saved;
static u32 phase;

static u32 mask(u32 n) {
    u32 k = 16;
    while (k < n && k < 8192)
        k <<= 1;
    return k-1;
}
static u32 hash(u32 x, u32 y, u32 m) {
    u32 k = (x * 0x9e3779b1u) ^ (y * 0x85ebca6bu);
    return (k ^ (k >> 16)) & m;
}
static u32 digest(const struct session *s) {
    u32 x = ((s->current * 33 + s->shuffle) * 16777619u ^ s->ms) + s->count;
    for (u32 i = 0; i < s->count; ++i) {
        x = (x ^ s->rows[i].lo) * 16777619u;
        x = (x ^ s->rows[i].hi) * 16777619u;
        x = (x ^ s->rows[i].rank ^ (s->rows[i].manual << 15)) * 16777619u;
        /* Drop temporary addresses in the same pass that checks each row. */
        s->rows[i].scratch = 0;
    }
    return x;
}
static u32 size(u32 q) {
    u32 h = W(q, 0x24);
    return h ? H(h, 0x2e) : 0;
}
static int music(u32 t, u32 db) {
    return t && W(t, 0) == db && W(t, 0x5c) && !(B(t, 0xa6) & 1);
}
static void discard(void) {
    struct row *r = saved.rows;
    saved.rows = 0;
    phase = 0;
    if (r)
        F(0x9b6fc)((u32)r);
}

/* The live selector is resolved by 9afbc. Keep base order for Shuffle,
 * recording each occurrence by entry address while the DB lock is held. */
static int capture(u32 query, u32 db, u32 audio) {
    u32 q = W(query, 0x44), current = W(audio, 0x2a8);
    if (!q || !current || q != W(audio, 0x2a4) || W(q, 4) != 0x706c7374 ||
        W(q, 12) != db || B(audio, 0x233) || W(audio, 0x2768) > 2 ||
        B(audio, 0x29b0) || B(audio, 0x29d5) || W(audio, 0x2748) > 1)
        return 0;
    u32 n = size(q), shuffle = B(q, 0xe4) & 1, order = 39;
    u8 rev = B(q, 0xe5) & 2;
    if (!n || n > LIMIT)
        return 0;
    ((void (*)(u32, u32 *, u8 *))0x9afbc)(q, &order, &rev);
    if (!order || order > 38 || F2(0x3a768)(q, order))
        return 0;
    u32 active = W(q, 0x264 + 4*order), base = shuffle ? W(q, 0x268) : active;
    if (!active || !base || W(active, 12) != n || W(base, 12) != n)
        return 0;
    u32 m = mask(n), budget = n * 16 + 64;
    struct row *r = (struct row *)F(0x9b8e0)(n * sizeof(*r) + (m+1) * sizeof(u16));
    if (!r)
        return 0;
    saved.rows = r;
    u16 *heads = (u16 *)(r+n);
    for (u32 i = 0; i <= m; ++i)
        heads[i] = NONE;
    saved.current = NONE;
    for (u32 i = 0; i < n; ++i) {
        u32 k = !shuffle && rev ? n-1-i : i;
        u32 e = W(base, 16+4*k);
        if (!e || W(e, 0) != q || (B(e, 29)&1) || !W(e, 16))
            return 0;
        u32 t = W(e, 32);
        if (!music(t, db))
            return 0;
        /* b6a38..b6a44 copies the full mhit+0x70 ID to track+0xe0. */
        u32 lo = W(t, 0xe0), hi = W(t, 0xe4);
        if (!(lo | hi))
            return 0;
        u32 b = hash(lo, hi, m);
        for (u32 j = heads[b]; j != NONE; j = r[j].link) {
            if (!budget--) return 0;
            if (r[j].lo == lo && r[j].hi == hi) {
                if (r[j].scratch != t) return 0;
                break;
            }
        }
        r[i] = (struct row){lo, hi, t, shuffle ? UNRANKED : i,
                            !!(B(e, 29) & MANUAL), heads[b]};
        heads[b] = i;
        if (e == current)
            saved.current = i;
    }
    if (saved.current >= n)
        return 0;
    if (shuffle) {
        for (u32 i = 0; i <= m; ++i)
            heads[i] = NONE;
        for (u32 i = 0; i < n; ++i) {
            u32 e = W(base, 16+4*i), b = hash(e, 0, m);
            r[i].scratch = e;
            r[i].link = heads[b];
            heads[b] = i;
        }
        for (u32 i = 0; i < n; ++i) {
            u32 e = W(active, 16+4*i), j = heads[hash(e, 0, m)];
            while (j != NONE && r[j].scratch != e) {
                if (!budget--) return 0;
                j = r[j].link;
            }
            if (j == NONE || r[j].rank != UNRANKED) return 0;
            r[j].rank = rev ? n-1-i : i;
        }
        saved.current = r[saved.current].rank;
    }
    saved.count = n;
    saved.shuffle = shuffle;
    saved.ms = W(audio, 0x2778);
    saved.check = digest(&saved);
    return W(query, 0x44) == q && W(audio, 0x2a4) == q &&
           W(audio, 0x2a8) == current && size(q) == n;
}

u32 usb_capture(u32 query) {
    discard();
    u32 db = W(query, 0xa70), prefs = W(query, 0);
    if (db && prefs && W(prefs, 4)) {
        F(0x98b48)(db);
        u32 audio = W(prefs, 4);
        int ok = audio && W(query, 0xa70) == db && capture(query, db, audio);
        F(0xdfa74)(db);
        if (ok) phase = 1;
        else discard();
    }
    return F(0xd3734)(query);
}
u32 usb_disk(u32 query) {
    phase = phase == 1 ? 2 : 0;
    return F(0xd3c34)(query);
}
u32 usb_loaded(void) {
    if (phase == 2) phase = 3;
    return ((u32 (*)(void))0x7b06c)();
}

/* Walk the new master playlist once. Resolve each ID to a new source
 * entry for Apple's clone service. An ambiguous match is never cued. */
static int match(const struct session *s, u32 master, u32 db, u32 *chosen, u32 *row) {
    u32 n = s->count, m = mask(n), total = size(master);
    struct row *r = s->rows;
    u16 *heads = (u16 *)(r+n);
    for (u32 i = 0; i <= m; ++i)
        heads[i] = NONE;
    for (u32 i = 0; i < n; ++i) {
        u32 b = hash(r[i].lo, r[i].hi, m);
        r[i].link = heads[b];
        heads[b] = i;
    }
    if (!total) return 0;
    u32 e = W(W(master, 0x24), 32), budget = (n+total)*12+64;
    for (u32 i = 0; i < total; ++i) {
        if (!e || W(e, 0) != master || (B(e, 29)&1)) return 0;
        u32 t = W(e, 32);
        if (!t || W(t, 0) != db) return 0;
        u32 lo = W(t, 0xe0), hi = W(t, 0xe4);
        for (u32 j = heads[hash(lo, hi, m)]; j != NONE; j = r[j].link) {
            if (!budget--) return 0;
            if (r[j].lo == lo && r[j].hi == hi)
                r[j].scratch = r[j].scratch || !music(t, db) ? 1 : e;
        }
        e = W(e, 8);
    }
    if (e || size(master) != total) return 0;
    u32 best = NONE;
    for (u32 i = 0; i < n; ++i) {
        if (r[i].scratch <= 1) continue;
        if (r[i].rank < s->current) ++*row;
        else if (r[i].rank < best) {
            best = r[i].rank;
            *chosen = i;
        }
    }
    return best != NONE;
}

static int empty(u32 query, u32 p) {
    return !W(query, 0x44) && !W(p, 0x2a4) && !W(p, 0x2a8) &&
           !W(p, 0x2768) && !W(p, 12);
}
static int cued(u32 query, u32 p, u32 q, u32 entry) {
    return W(query, 0x44) == q && W(p, 0x2a4) == q && W(p, 0x2a8) == entry &&
           !W(p, 0x2768) && !W(p, 12);
}
static int restore(const struct session *s, u32 query, u32 db, u32 p) {
    u32 lists = W(query, 0xa7c), row = 0, chosen = 0;
    if (!lists || !W(query, 0xa80) || !empty(query, p)) return 0;
    u32 master = W(lists, 0);
    if (!master || W(master, 4) != 0x706c7374 || W(master, 12) != db ||
        !match(s, master, db, &chosen, &row)) return 0;
    u8 *dest;
    if (queue_create((u8 *)query, &dest)) return 0;
    u32 q = (u32)dest, entry = 0, n = 0;
    if (W(q, 12) != db || !W(q, 0x24) || size(q) || !(B(q, 0xe4)&0x40))
        goto fail;
    for (u32 i = 0; i < s->count; ++i) {
        struct row *r = &s->rows[i];
        if (r->scratch <= 1) continue;
        if (W(r->scratch, 0) != master || !W(r->scratch, 32)) goto fail;
        /* match() already validated the owner. With no insertion position
         * aa7d0 always returns true, so enter the same clone body directly. */
        u32 e = F4(0x47efc)(r->scratch, q, 0, 0);
        if (!e || W(e, 0) != q || W(e, 32) != W(r->scratch, 32) || size(q) != ++n)
            goto fail;
        if (r->manual) B(e, 29) |= MANUAL;
        if (s->shuffle) W(e, 36) = r->rank;
        if (i == chosen) entry = e;
    }
#ifdef R68
    /* Bit 1 marks the shuffle keys as assigned, which the loop above did.
     * Without it the queue refuses edits and d0abc would shuffle again. */
    B(q, 0xe4) = (B(q, 0xe4) & ~3u) | (s->shuffle ? 3 : 0);
#else
    B(q, 0xe4) = (B(q, 0xe4) & ~1u) | s->shuffle;
#endif
    if (!entry || F4(0x6e400)(q, 39, 0, row) != entry) goto fail;
    /* A surviving song keeps its position even if selected explicitly.
     * A replacement follows the same shuffle exclusions as normal Play. */
    int same = s->rows[chosen].rank == s->current;
    if (!same && s->shuffle) {
        entry = (u32)queue_initial(dest, 39, 0, row);
        if (!entry) goto fail;
    }
    if (W(query, 0xa70) != db || !empty(query, p)) goto fail;
    W(query, 0x44) = q;
    /* Native stopped selection, then the cached seek path. Play later
     * reads elapsed at a7cc4. No decoder request during USB return. */
    if (F2(0xa91b0)(p, entry) || !cued(query, p, q, entry) || !W(p, 0x2998))
        goto cancel;
    u32 ms = same ? s->ms : 0;
    if (ms >= W(p, 0x2998) || !F(0xa7acc)(p)) ms = 0;
    if (ms != W(p, 0x2778) && (F2(0xa9c14)(p, ms) ||
        !cued(query, p, q, entry) || W(p, 0x2778) != ms)) goto cancel;
    return 1;
cancel:
    /* Once published, a reentrant player callback can replace and dispose
     * this queue. Never reclaim it as a private allocation after that. */
    if (cued(query, p, q, entry)) F2(0xa91b0)(p, 0);
    if (W(query, 0x44) == q && W(p, 0x2a4) != q) F(0x5378c)(query);
    return 0;
fail:
    if (W(query, 0x44) != q && W(query, 0x48) != q && W(p, 0x2a4) != q)
        F2(0x537bc)(q, 0);
    return 0;
}

void usb_return(u32 ui) {
    /* Detach before stock callbacks. A subsequent capture owns its own
     * block, even when it occurs before this return has unwound. */
    struct session snapshot = saved;
    const struct session *s = &snapshot;
    saved.rows = 0;
    int ready = phase == 3;
    phase = 0;
    F(0x4aa98)(ui);
    u32 query = W(ui, 28), prefs = query ? W(query, 0) : 0;
    int ok = 0;
    if (ready && !phase && s->rows && s->count && s->count <= LIMIT &&
        s->current < s->count && s->shuffle <= 1 && B(ui, 0x18a1) &&
        prefs && B(prefs, 3) && W(prefs, 4) && W(query, 0xa70) &&
        s->check == digest(s)) {
        u32 db = W(query, 0xa70);
        F(0x98b48)(db);
        u32 p = W(prefs, 4);
        ok = p && W(query, 0xa70) == db && restore(s, query, db, p);
        F(0xdfa74)(db);
    }
    if (s->rows) F(0x9b6fc)((u32)s->rows);
    if (ok) F(0xe0de4)(ui);
}
