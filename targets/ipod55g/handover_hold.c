/* 5.5G 1.3, r22, r24 and r25: keep the disk powered across the end of a track
 * when the next track's start is not in memory.
 *
 * The stock read-ahead may hold only a prefix of the next file. When that
 * file's audio begins beyond the prefix, starting it needs one disk read, and
 * the stock power management has switched the disk off by then: on the
 * reporting unit that read took 458 ms and the old track's buffered audio ran
 * out first. Native 0x91054 wakes the disk before a track's end only when the
 * next track has no cache entry at all.
 *
 * This runs after native 0x91054 on each Music UI position check, which stays
 * unchanged. Inside the last LEAD_MS of a playing track it asks whether the
 * next track's cache entry holds the whole file or, from r25, its start. If not, it casts the loader
 * client's power vote the way the native code does: state 0 to power the
 * disk, then a timed release. The vote changes nothing else; the read-ahead,
 * the cache and the track change stay stock.
 *
 * The vote's receiver is the task at 0x284b0c, which reads queue 0x14. It
 * keeps, for each of 45 clients, a held flag and a remaining time. Kind 0
 * (0x94e6c) sets the client held with no time limit. Kind 2 (0x94d80)
 * replaces the client's remaining time with ms + 1; the client stops being
 * held when that runs out. The disk is wanted while any client is held.
 * The native loader casts the same pair for client 6 with 500 ms whenever it
 * runs, which would replace a release set here. So from r24 the vote is cast
 * again on every check inside the lead, not once per track; it keeps no
 * state.
 *
 * Whole-file completeness is more than a start needs, and with it the disk
 * was powered for about eight seconds at nearly every change. From r25 no
 * vote is cast either when the cache already holds what a start reads: the
 * first HEAD_NEED bytes, which the native parsers read, and START_NEED bytes
 * from the audio offset. The offset is taken from those cached first bytes:
 * for an MP4 whose 'moov' follows 'ftyp' it is the end of 'moov', and for an
 * ID3v2 tag it is ten plus the size bytes as native 0x277a60 adds them. Any
 * other layout, and anything not loaded yet, gets the vote as before.
 *
 * Neither test counts unless native code will reuse the entry. Every start
 * goes through 0x92750, whose gate 0x87b94 takes a cached entry only when
 * its first type-0 range starts at byte 0; otherwise it evicts and loads the
 * file again from the disk. An entry that has played has no such range once
 * its range has slid, so a track that follows itself or comes round again
 * gets the vote.
 *
 * r25's read-ahead leaves a playing entry with its head kept as a view and a
 * window that does not start at byte 0, which would fail that gate from the
 * first moment where stock passes until its range first slides.
 * ipod55g_reuse_gate answers the gate's range lookup instead: the stock
 * range when it starts at byte 0, and otherwise the kept head, but only
 * while it is the entry's first node, which is what lets the cache read
 * serve it, and the cache still holds what a start reads. Then the track
 * starts again from memory, as stock's would.
 */
typedef unsigned int u32;
typedef unsigned char u8;

#define QUEUE ((u8 *(*)(void))0x196418)
#define NEXT_IN_QUEUE ((u8 *(*)(u8 *, u32, u32))0x1968c0)      /* queue, current index, 0 */
#define CACHE_ENTRY ((u8 *(*)(u8 *, u32, u32))0x99ca4)          /* settings, track id, 0 */
#define ENTRY_COMPLETE ((int (*)(u8 *))0x904d4)                 /* under the cache lock */
#define NTH_NODE ((u8 *(*)(u8 *, u32, u32))0x99c54)             /* entry, type, index */
#define CONTAINING ((u8 *(*)(u8 *, u32, u32))0x99c00)           /* entry, offset, length: the node that spans it */
#define LOCK ((void (*)(u32))0xc9a84)
#define UNLOCK ((void (*)(u32))0xc9b58)
#define POWER_STATE ((void (*)(u32, u32))0x94e6c)               /* client, 0: power the disk */
#define POWER_TIMER ((void (*)(u32, u32))0x94d80)               /* client, ms: release after */

enum {
    CACHE_LOCK = 0x1081e070, LOADER_CLIENT = 6, LEAD_MS = 3000, HOLD_MS = 5000,
    HEAD_NEED = 0x40000,        /* the MP4 parser reads this much from byte 0; an MP3 start reads ten bytes */
    START_NEED = 0x80000,       /* audio kept from the offset: the loader has time to bring the rest */
    PIECE = 0x8000,             /* the stream fetches 32 KiB-aligned pieces */
    FTYP_MAX = 0x1000,
};

static u32 word(const u8 *p, u32 at) { return *(const u32 *)(p + at); }
static u8 *pointer(const u8 *p, u32 at) { return *(u8 *const *)(p + at); }
static u32 big(const u8 *p) { return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3]; }

/* The read or view node spanning [offset, offset + length), loaded that far. */
static u8 *loaded(u8 *entry, u32 offset, u32 length)
{
    u8 *node = CONTAINING(entry, offset, length);
    return node && word(node, 0x14) <= 1 && pointer(node, 4) &&
           offset + length - word(node, 0xc) <= word(node, 0x10) ? node : 0;
}

/* Does the cache hold what starting this file reads? Called under the cache lock. */
static int start_cached(u8 *entry)
{
    u32 size = word(entry, 0x28), audio, need, from;
    u8 *first;
    const u8 *data;
    if (NTH_NODE(entry, 2, 0) || !(first = loaded(entry, 0, HEAD_NEED)) || word(first, 0xc))
        return 0;
    data = pointer(first, 4) + 0x10;            /* the first block's bytes (0x9b880) */
    if (data[0] == 'I' && data[1] == 'D' && data[2] == '3') {
        audio = 10 + ((u32)data[6] << 21) + ((u32)data[7] << 14) + ((u32)data[8] << 7) + data[9];
    } else {
        u32 ftyp = big(data), moov;
        if (big(data + 4) != 0x66747970 || ftyp < 8 || ftyp > FTYP_MAX || big(data + ftyp + 4) != 0x6d6f6f76)
            return 0;
        moov = big(data + ftyp);
        if (moov < 8 || moov > size || ftyp > size - moov)
            return 0;
        audio = ftyp + moov;
    }
    if (audio >= size)
        return 0;
    need = size - audio < START_NEED ? size - audio : START_NEED;
    from = audio & ~(u32)(PIECE - 1);
    return loaded(entry, from, audio - from + need) != 0;
}

/* The node native 0x87b94 will test for offset 0 before it reuses this
 * entry, or 0 when it will load the file again. Under the cache lock. */
static u8 *reuse_node(u8 *entry)
{
    u8 *range = NTH_NODE(entry, 0, 0), *head;
    if (range && !word(range, 0xc))
        return range;                           /* stock: its range still starts at byte 0 */
    head = NTH_NODE(entry, 1, 0);
    return head && pointer(entry, 0x2c) == head && !word(head, 0xc) && !pointer(head, 0x18) && start_cached(entry)
           ? head : 0;
}

/* Replaces "0x99c54(entry, 0, 0)" in 0x87b94, which holds the cache lock. A
 * result of 0 fails the gate exactly as a range that starts past byte 0. */
u8 *ipod55g_reuse_gate(u8 *entry)
{
    return reuse_node(entry);
}

void ipod55g_handover_hold(u8 *player, u32 position)
{
    u8 *current = pointer(player, 0x2a4);
    u32 length = word(player, 0x29a0);
    if (word(player, 0x2768) != 1 || !current || position >= length || length - position >= LEAD_MS)
        return;
    u8 *next = NEXT_IN_QUEUE(QUEUE(), word(current, 0x10), 0);
    if (!next)
        return;
    u8 *entry = CACHE_ENTRY(pointer(player, 0), word(pointer(next, 0x20), 0x18), 0);
    if (entry) {
        LOCK(CACHE_LOCK);
        int ready = (ENTRY_COMPLETE(entry) || start_cached(entry)) && reuse_node(entry);
        UNLOCK(CACHE_LOCK);
        if (ready)
            return;
    }
    POWER_STATE(LOADER_CLIENT, 0);
    POWER_TIMER(LOADER_CLIENT, HOLD_MS);
}
