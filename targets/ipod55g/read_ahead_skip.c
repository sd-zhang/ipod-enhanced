/* 5.5G 1.3, r23: do not spend the read-ahead on embedded cover art.
 *
 * The stock read-ahead (0x1153d4) loads the next track's file from byte 0 for
 * as many cache blocks as are free. The cache is twelve 512 KiB blocks on the
 * reporting unit. An MP4 written with its metadata first carries the sample
 * tables, then the cover art, then the audio, so megabytes of art can use the
 * whole read-ahead and none of the audio is in memory when the track starts.
 *
 * When the file is an MP4 whose 'moov' box comes first and holds a 'udta'
 * box large enough to be worth skipping, this asks for two ranges instead of
 * the stock prefix: the head of the file up to just past the start of
 * 'udta', and a window from just before the end of 'udta' onward, which is
 * where the audio begins. Everything else, and every failure, takes the
 * stock request. r23 and r24 did this for a following track only, in place
 * of the request for the whole file. r25 does it in place of the prefix
 * request, which also covers a track that is about to play: there the stock
 * prefix loads the art and the parser's kept 'moov' then holds those blocks
 * for the whole track, six of twelve for the reported album's files.
 *
 * r25 does the same for a file that starts with an ID3v2 tag, which is where
 * an MP3 carries its art. The native MP3 routines read the tag's ten-byte
 * header and nothing else of it: 0x2778f0 takes the audio offset as ten plus
 * the four size bytes (0x277a60..0x277a88), seeks there and reads frame
 * headers, and the decoder's open (0x1279a4) seeks to that offset and reads
 * on from it (0x127f04..0x127f68). So the head is the first 0x40000 bytes and
 * the window starts just before that offset.
 *
 * The stock cache slides one type-0 range per playing entry (0xb08d4, range
 * index 0, ordered by offset), and its reload path (0x1153d4) removes and
 * re-requests that one range. ipod55g_read_ahead_window keeps stock code away
 * from an entry while it has two: it reports no range, so 0xb08d4 leaves the
 * entry for its next pass, until the reader is past the head, the head is
 * fully loaded and nothing views it. Then it removes the head, holding both
 * entry locks as every stock path that frees a live entry's blocks does, and
 * hands 0xb08d4 the window as the entry's only range.
 *
 * r25 keeps an MP4's head instead of removing it. The stock MP4 parser asks
 * the cache at open to keep the whole 'moov' box (control 0x34, 0x20371c ->
 * 0xa8c9c, a type-1 node). With one range from byte 0 that succeeds, and the
 * first slide detaches the node with its blocks (0xfd188: type 1, parent 0).
 * The cache read (0x2038b0) does not move the wanted position for a read
 * inside the entry's first type-1 node, so a later table read leaves the
 * slide alone. With a head and a window no range holds all of 'moov', the
 * request needs free blocks it does not get, and after the head was removed
 * the decoder's next table read, 107 s into the track, came from a stopped
 * disk, moved the wanted position and made the slide reload the cache from
 * there. So the head is turned into the node 0xfd188 leaves: type 1, parent
 * 0. 0x99c54 no longer counts it as a range and teardown (0x10a4c4) frees
 * its blocks. It is also the first node of the entry's list, which the cache
 * read requires before it copies from a node, so table reads are served
 * from memory; stock's detached node comes second in the list and its table
 * reads go to the file. An ID3 head holds no tables, but is kept in the
 * same way for the reason that follows.
 *
 * The entry then has no type-0 range at byte 0, which the gate 0x87b94
 * requires before a start reuses a cached entry. handover_hold.c answers
 * that gate with the kept head while the window still holds the audio
 * start, so starting the same track again plays from memory as it does on
 * stock before its range first slides.
 */
typedef unsigned int u32;
typedef unsigned char u8;

#define REQUEST ((u8 *(*)(u8 *, u32, u32, u32))0xfc4fc)        /* entry, offset, length, type */
#define NTH_RANGE ((u8 *(*)(u8 *, u32, u32))0x99c54)            /* entry, type, index */
#define REMOVE_RANGE ((void (*)(u8 *, u8 *))0x95f50)            /* entry, range */
#define POOL_FREE ((u32 (*)(u8 *))0x9c1ec)                      /* pool: free bytes */
#define LOCK ((void (*)(u8 *))0xc9a84)
#define UNLOCK ((void (*)(u8 *))0xc9b58)
#define FILE_OPEN ((int (*)(u8 *, u32, u32, u32 *))0xa449c)     /* spec, type, mode, descriptor */
#define FILE_SEEK ((int (*)(u32, u32, u32, u32))0xa4544)        /* descriptor, -, offset low, high */
#define FILE_READ ((int (*)(u32, u8 *, u32, u32, u32 *))0xa4504)
#define FILE_CLOSE ((int (*)(u32))0xa4400)

enum {
    KEEP = 0x10000,             /* bytes kept on each side of the skipped art */
    HEAD_MIN = 0x48000,         /* the MP4 parser reads 0x40000 bytes from the start */
    ID3_HEAD = 0x40000,         /* an MP3 start reads ten bytes */
    SKIP_MIN = 0x100000,        /* not worth a second range for less */
    FTYP_MAX = 0x1000, CHILDREN_MAX = 16,
};

static u32 word(const u8 *p, u32 at) { return *(const u32 *)(p + at); }
static u8 *pointer(const u8 *p, u32 at) { return *(u8 *const *)(p + at); }
static u32 big(const u8 *p) { return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3]; }

/* One box header at `at`: size and type. A 64-bit or malformed size fails. */
static int box(u32 descriptor, u32 at, u32 limit, u32 *size, u32 *type)
{
    u8 header[8];
    u32 count = 0;
    if (at > limit || limit - at < 8 || FILE_SEEK(descriptor, 0, at, 0) ||
        FILE_READ(descriptor, header, 8, 1, &count) || count != 8)
        return 0;
    *size = big(header);
    *type = big(header + 4);
    return *size >= 8 && *size <= limit - at;
}

/* A skip of [head, window) is taken when it saves at least SKIP_MIN. */
static int skip(u32 head, u32 window, u32 file, u32 *head_end, u32 *window_start)
{
    if (window <= head || window - head < SKIP_MIN || window >= file)
        return 0;
    *head_end = head;
    *window_start = window;
    return 1;
}

/* An ID3v2 tag at the start of the file: the audio follows it. The offset is
 * computed as native 0x277a60 computes it, from the size bytes as they are. */
static int id3(u32 descriptor, u32 file, u32 *head_end, u32 *window_start)
{
    u8 header[10];
    u32 count = 0, audio;
    if (file < 10 || FILE_SEEK(descriptor, 0, 0, 0) || FILE_READ(descriptor, header, 10, 1, &count) || count != 10 ||
        header[0] != 'I' || header[1] != 'D' || header[2] != '3')
        return 0;
    audio = 10 + ((u32)header[6] << 21) + ((u32)header[7] << 14) + ((u32)header[8] << 7) + header[9];
    return audio >= KEEP && audio < file && skip(ID3_HEAD, (audio - KEEP) & ~0xfffu, file, head_end, window_start);
}

/* Where the art may be skipped: [*head_end, *window_start). */
static int layout(u8 *entry, u32 file, u32 *head_end, u32 *window_start)
{
    u32 descriptor = 0, size, type, at, end, found = 0;
    if (FILE_OPEN(entry + 0x48, 0x64617461 /* 'data', as the loader passes */, 1, &descriptor))
        return 0;
    if (!box(descriptor, 0, file, &size, &type)) {
        found = id3(descriptor, file, head_end, window_start);     /* not a box: perhaps a tag */
    } else if (type == 0x66747970 /* ftyp */ && size <= FTYP_MAX) {
        at = size;
        if (box(descriptor, at, file, &size, &type) && type == 0x6d6f6f76 /* moov */) {
            end = at + size;
            at += 8;
            for (u32 i = 0; i < CHILDREN_MAX && box(descriptor, at, end, &size, &type); i++) {
                if (type == 0x75647461 /* udta */) {
                    u32 head = at + KEEP, window = at + size - KEEP;
                    if (head < HEAD_MIN)
                        head = HEAD_MIN;
                    head = (head + 0xfff) & ~0xfffu;
                    window &= ~0xfffu;
                    found = size >= 2 * KEEP && skip(head, window, file, head_end, window_start);
                    break;
                }
                at += size;
            }
        }
    }
    FILE_CLOSE(descriptor);
    return found;
}

/* Replaces the prefix request in 0x1153d4, "0xfc4fc(entry, offset, length, 0)"
 * at 0x1154fc. Native code gets there after its request for the whole file
 * found too few blocks, after it has evicted the other entries when told to,
 * and after its refusal of a small partial load of a flagged kind; `length`
 * is the smaller of the rest of the file and the free pool bytes.
 * `reloading` is that routine's r5 at this point. The routine has two
 * callers. 0x87cec loads a new entry, with read-ahead 1 and evict 0 for a
 * following track or 1 for a track about to play; r5 is then 0, either as
 * the evict argument or because the eviction loop used it as its cursor.
 * The slide 0xb08d4 reloads a range at the reader's position with evict 1
 * and read-ahead 0, which skips that loop and leaves r5 at 1. */
u8 *ipod55g_read_ahead_request(u8 *entry, u32 offset, u32 length, u8 *settings, u32 reloading)
{
    u32 head_end, window_start, size = word(entry, 0x28);
    if (!reloading && !offset && length && layout(entry, size, &head_end, &window_start)) {
        u8 *head = REQUEST(entry, 0, head_end, 0);
        if (head) {
            u32 rest = size - window_start, free = POOL_FREE(settings + 0xb94);
            if (rest > free)
                rest = free;
            if (rest)
                REQUEST(entry, window_start, rest, 0);
            return head;
        }
    }
    return REQUEST(entry, offset, length, 0);
}

/* The range 0xb08d4 is to slide for this entry, or 0 to leave the entry for
 * its next pass. Called with the cache lock held. */
static u8 *window_range(u8 *entry)
{
    u8 *head = NTH_RANGE(entry, 0, 0), *window = head ? NTH_RANGE(entry, 0, 1) : 0, *result = 0;
    if (!window)
        return head;                            /* one range or none: stock */
    if (word(entry, 0x38) < word(head, 0xc) + word(head, 8))
        return 0;                               /* reader still in the head */
    LOCK(entry + 8);                            /* views are added under this lock (0xa8c9c) */
    LOCK(entry + 0x10);                         /* the loader reads into blocks under this one (0xe1ff4) */
    int busy = word(head, 0x10) != word(head, 8);       /* loader has not finished the head */
    for (u8 *node = pointer(entry, 0x2c); node; node = pointer(node, 0))
        if (word(node, 0x14) == 1 && pointer(node, 0x18) == head)
            busy = 1;                           /* still viewed */
    if (!busy) {
        /* Native 0x112a5c, which gives blocks back when another part of the
         * firmware asks for them (0x9aae8), works on the playing entry's first
         * type-0 range, which is the head until this point. It can free the
         * head's leading blocks and move its offset, and it rewrites the
         * length and loaded count to whole blocks. A head as requested starts
         * at 0, has blocks and ends on a 4 KiB boundary, which a whole number
         * of blocks does not; one that fails any of those is removed. */
        u32 intact = !word(head, 0xc) && pointer(head, 4) && !(word(head, 8) & 0xfff);
        if (intact && !NTH_RANGE(entry, 1, 0)) {
            *(u32 *)(head + 0x14) = 1;          /* keep it, as a detached view */
            *(u8 **)(head + 0x18) = 0;
        } else {
            REMOVE_RANGE(entry, head);
        }
        result = window;
    }
    UNLOCK(entry + 0x10);
    UNLOCK(entry + 8);
    return result;
}

/* Replaces "0x99c54(entry, 0, 0)" in 0xb08d4. Returns the range in r0 and,
 * in r1, whether the hook is to set that routine's r8 to the range's offset.
 *
 * Stock 0xb08d4 has one path that reads r8 before setting it. When the wanted
 * position is inside a fully loaded range and the first block does not end
 * before it, nothing can be freed, and 0xb09ec..0xb09fc goes to the
 * comparison "r8 == range offset" at 0xb0a48 with r8 as the routine's caller
 * left it. Unequal, the range gets r8 as its offset and is reloaded there;
 * the next read that misses moves it back. Every other path sets r8 first:
 * 0xb0968, 0xb09bc, 0xb09cc and 0xb0a24. With r8 preset to the offset the
 * comparison holds and the pass changes nothing, which is what "nothing to
 * free" should do.
 *
 * The offset that comparison uses is the one 0xfd188 returns. That is the
 * range's own unless the entry's first view still belongs to this range and
 * is cut out of it there, so in that one case r8 is left alone and stock
 * behaves as it always has. */
unsigned long long ipod55g_read_ahead_window(u8 *entry)
{
    u8 *range = window_range(entry), *view = range ? NTH_RANGE(entry, 1, 0) : 0;
    u32 preset = range && !(view && pointer(view, 0x18) == range);
    return (unsigned long long)preset << 32 | (u32)range;
}
