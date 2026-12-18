/* Stock 25.1.3 filtered queue. Never carry a pointer across an observer,
 * an allocator, an index destructor or a return to the native loop. */
typedef unsigned int u32;
typedef unsigned char u8;
typedef unsigned short u16;
#define W(p, k) (*(volatile u32 *)((u32)(p) + (k)))
#define B(p, k) (*(volatile u8 *)((u32)(p) + (k)))
#define H(p, k) (*(volatile u16 *)((u32)(p) + (k)))

/* At 0x105054 the event is always 'apli'. Both stock callbacks return
 * pure arithmetic results for this event (110110..110144 and 102290).
 * The sender discards both results. No disabled or nested delivery. */
#define LISTENER __attribute__((section(".listeners"), noinline))
static LISTENER int quiet(u32 s, u32 db, u32 q)
{
    if (W(s, 0) != 0x4d536e64 || W(s, 4) || W(s, 8) || W(s, 16) != 0x61726179 || W(s, 20) != 8 ||
        W(s, 24) != 2)
        return 0;
    u32 handle = W(s, 40);
    if (!handle) return 0;
    u32 a = W(handle, 0), d = db + 0x7c;
    if (!a || !db) return 0;
    u32 r = W(a, 8);
    if (r <= 0xca4 || (q && r != q + 0xca4)) return 0;
    return a && W(a, 0) == d && !B(a, 4) && W(a, 8) == r && !B(a, 12) && W(d, 0) == 0x4d526376 &&
           !W(d, 4) && W(d, 48) == 0x102290 && W(d, 52) == db && W(r, 0) == 0x4d526376 && !W(r, 4) &&
           W(r, 48) == 0x110110 && W(r, 52) == r - 0xca4;
}

/* d6770 posts mtri with (0,0x1000) when the store is ready. For this
 * mask fc790..fc894 only sets bit 1 of playlist+10c if bit 12 of
 * playlist+12c is set. Let Apple do that first write. A later send is
 * redundant only if every active listener already has the required state. */
static LISTENER int tracks_quiet(u32 db)
{
    u32 s = db + 0x48;
    if (W(s, 0) != 0x4d536e64 || W(s, 4) || W(s, 8) ||
        W(s, 16) != 0x61726179 || W(s, 20) != 8) return 0;
    u32 n = W(s, 24), h = W(s, 40);
    if (!n || n > 65535 || !h) return 0;
    u32 a = W(h, 0);
    if (!a) return 0;
    while (n) {
        u32 slot = a + 8 * --n, r = W(slot, 0);
        if (!r || B(slot, 4) || W(r, 0) != 0x4d526376 || W(r, 4) ||
            W(r, 48) != 0xfc790 || W(r, 52) != r - 0x64) return 0;
        u32 p = r - 0x64;
        if ((W(p, 0x12c) & 0x1000) && !(B(p, 0x10c) & 2)) return 0;
    }
    return 1;
}

typedef u32 (*send_fn)(u32, u32, u32, u32, u32);
extern u32 ipod55g_queue_notify(u32, u32, u32, u32, u32);

/* a83e0 follows the dirty call. On a completed outer dispatch b2c94
 * returns the sender generation when there was no observer mutation. */
LISTENER u32 ipod55g_track_event(u32 s, u32 event, u32 track, u32 mask, u32 arg)
{
    if (event == 0x6d747269 && !W(mask, 0) && W(mask, 4) == 0x1000 &&
        W(track, 36) && W(track, 0) + 0x48 == s && tracks_quiet(s - 0x48))
        return W(s, 12);
    return ((send_fn)0xb2bc4)(s, event, track, mask, arg);
}

/* 105054, including individual appends outside the Songs block copy. */
LISTENER u32 ipod55g_clone_event(u32 s, u32 event, u32 entry, u32 flags, u32 arg)
{
    u32 dst = s - 0x30;
    if (event == 0x61706c69 && W(dst, 4) == 0x706c7374 && (B(dst, 0xec) & 0x40) &&
        quiet(s, W(dst, 12), 0)) return W(s, 12);
    return ipod55g_queue_notify(s, event, entry, flags, arg);
}

/* A single call-free run consumes at most the current block of 25 cells.
 * Any populated cache, including an index created by the last callback,
 * requires normal invalidation. Include unused index zero conservatively. */
static inline int clear_indexes(u32 dst)
{
    for (u32 k = 0x174; k < 0x554; k += 32) {
        u32 p = dst + k;
        if (W(p, 0) | W(p, 4) | W(p, 8) | W(p, 12) | W(p, 16) | W(p, 20) | W(p, 24) | W(p, 28)) return 0;
    }
    return !W(dst, 0x554);
}

u32 ipod55g_song_run(const u32 *frame, u32 first, u32 row, u32 matched)
{
    /* Stack after the 9388c prologue. Words 6..10 hold the bound,
     * query, source, sort and direction. Words 20..23 hold the new
     * queue, shuffle flag, requested rank and selected-entry output. */
    u32 src = frame[8], dst = frame[20], count = frame[6], query = frame[7];
    if (frame[21] || (u8)frame[10] || !matched || row + 1 >= count || !dst || dst == src ||
        W(dst, 4) != 0x706c7374 || W(src, 4) != 0x706c7374 || (B(dst, 0xed) & 8) || B(query, 0xc94) == 1)
        return 0;
    u32 q = B(query, 0) == 2 ? W(query, 0xc9c) : query;
    if (!q || W(q, 0xcec) == src) return 0;
    u32 order = W(src, 0x310), root = W(dst, 0x28), pool = W(dst, 0x24);
    if (!order || H(W(src, 0x28), 0x32) != count || W(order, 16 + 4 * row) != first || !pool ||
        W(pool, 0) != 0x46697841 || W(pool, 4) != 64 || W(pool, 8) != 25 || !root || W(root, 4) ||
        H(root, 0x32) != matched || H(root, 0x30))
        return 0;
    u32 block = W(pool, 12), tail = W(root, 0x24);
    if (!block || W(block, 0) != 0x4669784c || W(block, 4) != pool || !tail || W(tail, 8)) return 0;
    u32 free = W(block, 16);
    if (free < 2 || free > 25) return 0;
    /* 1142d8..1145e4: only a leaf without text filters can be evaluated
     * inline while its result is cold. 114460 skips just the +828 test
     * without bit 7. The media masks at +c2c and +c30 apply to every list. */
    u32 only = W(query, 0xc2c), never = W(query, 0xc30);
    int all = !H(query, 0x28) && !H(query, 0x228) && !H(query, 0x428) && !H(query, 0x628) &&
              !B(query, 0xc95) && !H(query, 0xa28) && W(query, 0xc28) == ~0u &&
              (!(B(src, 0xed) & 128) || !H(query, 0x828));
    u32 next = W(order, 20 + 4 * row);
    if (!next || (!all && B(next, 0x1c) != 1)) return 0;
    u32 db = W(dst, 12), store = W(dst, 8);
    if (!db || W(src, 12) != db || W(db, 4) != 0x74646174 || !(B(db, 0x18) & 4) || !store ||
        !quiet(dst + 0x30, db, q) || !clear_indexes(dst))
        return 0;
    int ready = B(store, 3);
    if (ready && !tracks_quiet(db)) return 0;
    u32 n = 0;
    while (n < free && row + n < count) {
        u32 e = W(order, 16 + 4 * (row + n));
        if (!e || W(e, 0) != src || (B(e, 0x1d) & 1)) break;
        u32 cached = B(e, 0x1c);
        if (cached ? cached != 1 : !all) break;
        u32 song = W(e, 32), cell = W(block, 28);
        if (!song || (ready && W(song, 0) != db) || !cell || (cell & 3) ||
            cell < W(block, 20) || cell > W(block, 24)) break;
        if (!cached) {
            /* Untyped tracks pass both masks. Leave a rejected row and its
             * cached result to Apple's predicate. */
            u32 type = H(song, 0xb6);
            if (type && ((only && !(type & only)) || (type & never))) break;
            B(src, 0x168) = 1;
            B(e, 0x1c) = 1;
        }
        /* d1df0 and 104edc initialise one cell. Link both chains before
         * advancing the accepted count as d6614 and 939f8 do. */
        W(block, 16) = free - n - 1;
        W(block, 28) = W(cell, 0);
        u32 id = W(0x10821478, 0);
        W(0x10821478, 0) = id + 1;
        W(cell, 0) = dst;
        W(cell, 4) = root;
        W(cell, 8) = 0;
        W(cell, 12) = tail;
        W(cell, 16) = id;
        W(cell, 20) = 0;
        W(cell, 24) = W(e, 16);
        W(cell, 28) = 0;
        W(cell, 32) = song;
        W(cell, 36) = id;
        W(cell, 40) = W(song, 36);
        for (u32 k = 44; k < 64; k += 4)
            W(cell, k) = 0;
        W(song, 36) = cell;
        W(tail, 8) = cell;
        W(root, 36) = cell;
        W(root, 44) |= H(song, 0xb6);
        H(root, 0x32) = matched + n + 1;
        if (matched + n == frame[22] && frame[23]) W(frame[23], 0) = cell;
        tail = cell;
        ++n;
    }
    return n;
}

/* 196218 only. The first unshuffled lookup needs one rank. Keep Apple's
 * forward table for playback. Other consumers may request the reverse
 * table lazily through the unchanged 9e57c. */
#define RANK ((u32 (*)(u32, u32, u32))0x9e57c)
#define ORDER ((u32 (*)(u32, u32))0x1120bc)
__attribute__((section(".queue_rank")))
u32 ipod55g_forward_rank(u32 entry, u32 sort, u32 reverse, u32 hint)
{
    u32 owner = W(entry, 0);
    if (!owner || !W(entry, 4) || W(owner, 4) != 0x706c7374 || W(owner, 0x3c4) || (B(owner, 0xec) & 1))
        return RANK(entry, sort, reverse);
    if (ORDER(owner, 1)) return ~0u;
    u32 index = W(owner, 0x300);
    if (index && W(entry, 0) == owner && !W(owner, 0x3c4)) {
        u32 n = W(index, 12);
        if (hint < n && W(index, 16 + 4 * hint) == entry) return hint;
        for (u32 i = 0; i < n; ++i)
            if (W(index, 16 + 4 * i) == entry) return i;
    }
    return RANK(entry, sort, reverse);
}
