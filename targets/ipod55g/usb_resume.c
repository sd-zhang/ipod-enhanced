/* 25.1.3 MusicUI. One volatile session, consumed at most once. The disk
 * handoff destroys the entire database. Keep only IDs, ranks and time
 * across it, with no player, queue or track pointers. No file writes. */
#pragma clang section text = ".usb_code" bss = ".usb_state"
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
#define W(p, o) (*(volatile u32 *)((u32)(p) + (o)))
#define B(p, o) (*(volatile u8 *)((u32)(p) + (o)))
#define H(p, o) (*(volatile u16 *)((u32)(p) + (o)))
#define F(a) ((u32 (*)(u32))(a))
#define F2(a) ((u32 (*)(u32, u32))(a))
#define F3(a) ((u32 (*)(u32, u32, u32))(a))
#define F4(a) ((u32 (*)(u32, u32, u32, u32))(a))
#define LIMIT 16384
#define BUCKETS 8192
#define NONE 65535
/* Indexed in original playlist order. rank is the actual playback order.
 * scratch holds transient track or occurrence pointers during capture.
 * On return 0 means missing, 1 ambiguous, otherwise a fresh track. */
struct record {
    u32 lo, hi, scratch;
    u16 rank, link;
};
static struct record rows[LIMIT];
static u16 heads[BUCKETS];
static struct {
    u32 count, row, time, shuffle, phase, check;
} saved;

/* Power of two, cleared only to the capacity needed by this queue. */
static u32 mask_for(u32 n) {
    u32 buckets = 16;
    while (buckets < n && buckets < BUCKETS)
        buckets *= 2;
    for (u32 i = 0; i < buckets; i++)
        heads[i] = NONE;
    return buckets - 1;
}
static u32 hash(u32 x, u32 y, u32 mask) {
    u32 z = (x * 0x9e3779b1u) ^ (y * 0x85ebca6bu);
    return (z ^ (z >> 16)) & mask;
}
static u32 player(u32 query) {
    u32 prefs = W(query, 0xca0);
    return prefs ? W(prefs, 4) : 0;
}
static u32 manager(u32 query) {
    u32 m = W(0x1081d9cc, 0);
    return m && W(m, 8) == query && B(m, 0x10) != 2 ? m : 0;
}
/* Detect a damaged snapshot before trusting its contents after USB. */
static u32 digest(void) {
    u32 x = 0x83cf0391 ^ saved.time ^ (saved.shuffle << 24) ^ saved.row;
    for (u32 i = 0; i < saved.count; i++) {
        x = (x ^ rows[i].lo) * 16777619u;
        x = (x ^ rows[i].hi) * 16777619u;
        x = (x ^ rows[i].rank) * 16777619u;
    }
    return x;
}
static int music(u32 t) { return W(t, 0x58) && !(H(t, 0xb6) & ~1u); }
static int capture(u32 query, u32 m, u32 db, u32 p) {
    u32 q = W(m, 4), cursor = W(m, 20), current = W(p, 0x2a4);
    if (!q || !current || W(q, 4) != 0x706c7374 || W(q, 12) != db || W(p, 0x2768) > 2 ||
        B(p, 0x29b0) || B(p, 0x29d5))
        return 0;
    u32 h = W(q, 40), shuffle = B(q, 0xec) & 1, rev = B(q, 0xed) & 2;
    u32 n = h ? H(h, 50) : 0, base = W(q, 0x300), active = W(q, 0x300 + 4 * shuffle);
    if (!n || n > LIMIT || cursor >= n || H(h, 48) || !base || !active || W(base, 12) != n ||
        W(active, 12) != n)
        return 0;
    u32 mask = mask_for(n), budget = n * 16 + 64;
    saved.count = n;
    for (u32 i = 0; i < n; i++) {
        u32 k = rev && !shuffle ? n - 1 - i : i;
        u32 e = W(base, 16 + 4 * k);
        if (!e || W(e, 0) != q || !W(e, 16) || (B(e, 29) & 1))
            return 0;
        u32 t = W(e, 32);
        if (!t || W(t, 0) != db || !music(t))
            return 0;
        u32 lo = W(t, 0x108), hi = W(t, 0x10c);
        if (!(lo | hi))
            return 0;
        u32 b = hash(lo, hi, mask);
        u32 j = heads[b];
        while (j != NONE) {
            if (!budget--)
                return 0;
            if (rows[j].lo == lo && rows[j].hi == hi) {
                if (rows[j].scratch != t)
                    return 0;
                break;
            }
            j = rows[j].link;
        }
        if (!shuffle && i == cursor && e != current)
            return 0;
        rows[i] = (struct record){lo, hi, t, shuffle ? NONE : i, heads[b]};
        if (j == NONE)
            heads[b] = i;
    }
    /* Link by entry address to distinguish repeated tracks in Shuffle.
     * Unshuffled reverse order was already flattened in the loop above. */
    if (shuffle) {
        mask = mask_for(n);
        for (u32 i = 0; i < n; i++) {
            u32 e = W(base, 16 + 4 * i), b = hash(e, 0, mask);
            rows[i].scratch = e;
            rows[i].link = heads[b];
            heads[b] = i;
        }
    }
    for (u32 i = 0; shuffle && i < n; i++) {
        u32 e = W(active, 16 + 4 * i), j = heads[hash(e, 0, mask)];
        while (j != NONE && rows[j].scratch != e) {
            if (!budget--)
                return 0;
            j = rows[j].link;
        }
        if (j == NONE || rows[j].rank != NONE)
            return 0;
        u32 rank = rev ? n - 1 - i : i;
        if (rank == cursor && e != current)
            return 0;
        rows[j].rank = rank;
    }
    saved.row = cursor;
    saved.shuffle = shuffle;
    saved.time = F(0x9bb30)(query);
    return W(p, 0x2a4) == current && W(m, 20) == cursor && W(m, 4) == q;
}
static void clear_scratch(void) {
    for (u32 i = 0; i < saved.count; i++)
        rows[i].scratch = 0;
}
/* 0x1eda18 precedes the first reset of elapsed time. At the later
 * disk-mode transition the queue has already been torn down. */
u32 usb_before_stop(u32 query) {
    u32 m = manager(query), p = player(query), db = W(query, 0xcf8);
    saved.phase = 0;
    saved.count = 0;
    if (m && db && p) {
        F(0xc9a84)(m + 28);
        F(0xa7200)(db);
        int ok = capture(query, m, db, p);
        F(0xb9f20)(db);
        F(0xc9b58)(m + 28);
        clear_scratch();
        if (ok) {
            saved.check = digest();
            saved.phase = 1;
        }
    }
    return F(0xb4fac)(query);
}
u32 usb_disk(u32 query) {
    saved.phase = saved.phase == 1 ? 2 : 0;
    return F(0xb4fe4)(query);
}
/* 0xb4c44 joins only the two successful database imports. The empty
 * fallback at 0xb4c58 can also leave a live database and ready flag. */
u32 usb_imported(void) {
    if (saved.phase == 2)
        saved.phase = 3;
    return ((u32 (*)(void))0xa0450)();
}
/* Match the active occurrence by ordinal, never by its song ID alone. */
static int match(u32 db, u32 *chosen, u32 *row) {
    u32 n = saved.count, mask = mask_for(n), size = W(db, 28), t = W(db, 32), prev = 0;
    if (!size || size > 65535)
        return 0;
    for (u32 i = 0; i < n; i++) {
        struct record *r = &rows[i];
        r->scratch = 0;
        u32 b = hash(r->lo, r->hi, mask);
        r->link = heads[b];
        heads[b] = i;
    }
    u32 budget = (n + size) * 12 + 64;
    for (u32 i = 0; i < size; i++) {
        if (!t || W(t, 0) != db || W(t, 8) != prev)
            return 0;
        u32 lo = W(t, 0x108), hi = W(t, 0x10c);
        if (lo | hi) {
            for (u32 j = heads[hash(lo, hi, mask)]; j != NONE; j = rows[j].link) {
                if (!budget--)
                    return 0;
                struct record *r = &rows[j];
                if (r->lo == lo && r->hi == hi)
                    r->scratch = r->scratch || !music(t) ? 1 : t;
            }
        }
        prev = t;
        t = W(t, 4);
    }
    if (t || W(db, 36) != prev || W(db, 28) != size)
        return 0;
    u32 pos = NONE, before = 0;
    for (u32 i = 0; i < n; i++) {
        if (rows[i].scratch <= 1)
            continue;
        u32 rank = rows[i].rank;
        if (rank < saved.row)
            before++;
        else if (rank < pos) {
            pos = rank;
            *chosen = i;
        }
    }
    *row = before;
    return pos != NONE;
}
static int rebuild(u32 query, u32 m, u32 p, u32 db, u32 chosen, u32 row) {
    if (W(m, 4) || W(m, 20) != ~0u || W(p, 0x2a4) || W(p, 0x2768) || W(p, 12))
        return 0;
    /* A successful shuffled creation can return a nonzero value. Test
     * the new playlist and its listener attachment flag instead. */
    F4(0x1966c0)(m, saved.shuffle, 0, 0);
    u32 q = W(m, 4), entry = 0, n = 0;
    if (!q)
        return 0;
    if (W(q, 12) != db || !(B(q, 0xec) & 0x40) || !W(q, 40) || H(W(q, 40), 50))
        goto fail;
    /* 196714 also turns shuffle on from the saved preference. The queue may
     * have been started without it. Nothing is in the new queue yet. */
    B(q, 0xec) = (B(q, 0xec) & ~1u) | saved.shuffle;
    for (u32 i = 0; i < saved.count; i++) {
        u32 t = rows[i].scratch;
        if (t <= 1)
            continue;
        u32 e = F3(0x88944)(q, t, 0);
        if (W(m, 4) != q)
            return 0;
        if (!e || W(e, 0) != q || W(e, 32) != t || H(W(q, 40), 50) != ++n)
            goto fail;
        if (saved.shuffle)
            W(e, 36) = rows[i].rank;
        if (i == chosen)
            entry = e;
    }
    if (!entry || row >= n || F2(0x235a54)(m, row) != entry || W(m, 4) != q || W(p, 0x2a4) ||
        W(p, 0x2768) || W(p, 12))
        goto fail;
    /* The stock UI Play command will start the decoder later. Selecting
     * the entry and seeking while stopped should not open an audio request. */
    W(m, 20) = row;
    if (F2(0xacd80)(p, entry) || W(p, 0x2a4) != entry || W(p, 0x2768) || W(p, 12))
        goto fail;
    u32 ms = rows[chosen].rank == saved.row ? saved.time : 0;
    if (!W(p, 0x2998))
        goto fail;
    if (ms && ms < W(p, 0x2998) && F(0x10d9f8)(p)) {
        F2(0xb3030)(query, ms);
        if (F(0x9bb30)(query) != ms)
            goto fail;
    }
    return 1;
fail:
    if (W(m, 4) == q && (!W(p, 0x2a4) || W(p, 0x2a4) == entry))
        F(0x91288)(query);
    return 0;
}
void usb_return_art(u32 art) {
    u32 ready = saved.phase == 3;
    saved.phase = 0;
    /* MusicUI has finished its return callback. Re-enable Apple's providers
     * before refreshing the stopped track or posting a cover request. */
    F(0x1bfb94)(art);
    u32 ui = W(0x1081da18, 0);
    if (!ready || !ui || !B(ui, 0x489) || !saved.count || saved.count > LIMIT ||
        saved.row >= saved.count || saved.shuffle > 1 || saved.check != digest())
        return;
    u32 query = W(ui, 28);
    if (!query || !W(query, 0xcfc) || !W(query, 0xd00))
        return;
    u32 m = manager(query), p = player(query), db = W(query, 0xcf8);
    if (!m || m != W(ui, 32) || !p || !db || !B(W(query, 0xca0), 3) || W(db, 4) != 0x74646174 ||
        W(m, 4) || W(p, 0x2a4))
        return;
    u32 chosen = 0, row = 0;
    F(0xc9a84)(m + 28);
    F(0xa7200)(db);
    int ok = match(db, &chosen, &row);
    F(0xb9f20)(db);
    if (ok && W(query, 0xcf8) == db && W(m, 8) == query)
        ok = rebuild(query, m, p, db, chosen, row);
    else
        ok = 0;
    clear_scratch();
    F(0xc9b58)(m + 28);
    if (ok) {
        /* Audio open normally queues this at 0x87dd4. Use the surviving
         * track's persistent ID, even when sync removed the old selection. */
        u32 lo = rows[chosen].lo, hi = rows[chosen].hi;
        F(0x1ea6f8)(ui);
        F4(0x1bfe84)(art, 0, lo, hi);
    }
}
