/* Monochrome 4G Apple 3.1.1. All state belongs to the UI task or the native
 * playlist services. No cached queue or track pointers cross invocations.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define WORD(p, o) (*(volatile u32 *)((u8 *)(p) + (o)))
#define HALF(p, o) (*(volatile u16 *)((u8 *)(p) + (o)))
#define PTR(p, o) ((u8 *)WORD(p, o))
#define CALL(a, t) ((t)(a))
#define LOCK CALL(0x98b48, void (*)(u8 *))
#define UNLOCK CALL(0xdfa74, void (*)(u8 *))
#define ITEM CALL(0x6e400, u8 *(*)(u8 *, u32, u32, u32))
#define CLONE CALL(0x47ea4, u8 *(*)(u8 *, u8 *, u8 **, int))

#if defined(R54) && !defined(R60)
/* UI-owned. Addresses are compared as identities only. Never follow a
 * pointer from a previous query. The actual rows are always read live. */
static struct {
    u32 queue, current, entry_id, size, revision, flags, order, songs, minutes;
} totals;

void queue_forget(void) {
    totals.queue = 0;
}
#endif

static u32 count(u8 *list) {
    u8 *head = list ? PTR(list, 0x24) : 0;
    return head ? HALF(head, 0x2e) : 0;
}

/* 9d92c can fail at 9d97c after the native queue has already been created.
 * It leaves the object in the output slot when listener installation fails. */
int queue_create(u8 *query, u8 **out) {
#if defined(R54) && !defined(R60)
    queue_forget();
#endif
    *out = 0;
    int rc = CALL(0x9d92c, int (*)(u8 *, u8 **))(query, out);
    if (*out && *out != PTR(query, 0x44) && *out != PTR(query, 0x48)) {
        if (!rc)
            return 0;
        CALL(0x537bc, void (*)(u8 *, int))(*out, 0);
    }
    *out = 0;
    return rc ? rc : -108;
}

/* Stock 0x4bc64 and 0x48878 use the same source indexed by 0x79418,
 * direction and cached predicate. Only Shuffle Songs and Music Quiz have
 * extra copy filters. Reuse the visible array for ordinary explicit rows.
 * Every clone still runs Apple's insertion and cache invalidation paths.
 */
u8 *queue_copy(u8 *query, u8 *source, u32 sort, u32 reverse, u8 *dest, u32 row) {
    u8 *old = PTR(query, 0x44);
    u8 *selected = 0;
    int ordinary = !query[0xab4] && PTR(query, 0x50) != source;
    /* The r52 artist sort can also publish the visible index when Play is
     * pressed directly on All. Other automatic play modes stay native. */
    int mode = ordinary && row == ~0u ?
        CALL(0x1b58c0, int (*)(u8 *))(query) : 1;
    if (!mode || (mode == 2 && !PTR(query, 0xaac)))
        goto discard;
    if ((mode == 2 || row != ~0u) && ordinary && PTR(query, 0xaac)) {
        u8 *lock = PTR(query, 0xa70);
        LOCK(lock);
        u8 **index = (u8 **)PTR(query, 0xaac);
        u32 size = WORD(query, 0xab0);
        u32 checked_row = row == ~0u ? 0 : row;
        if (index && checked_row < size && size <= count(source)) {
            u8 *requested = index[checked_row];
            u8 *track = requested ? PTR(requested, 0x20) : 0;
            u32 i = 0;
            for (; i < size; ++i) {
                if (PTR(query, 0xaac) != (u8 *)index || !index[i] ||
                    PTR(index[i], 0) != source || !PTR(index[i], 0x20))
                    break;
#ifdef R65
                /* A failed append makes this queue unusable. Avoid retrying
                 * the allocator on every remaining row of a long list. */
                if (!CLONE(index[i], dest, 0, 0))
                    break;
#else
                CLONE(index[i], dest, 0, 0);
#endif
            }
            if (i == size && count(dest) == size && WORD(query, 0xab0) == size &&
                PTR(query, 0xaac) == (u8 *)index && index[checked_row] == requested && track) {
                selected = ITEM(dest, 1, 0, checked_row);
                if (selected && (PTR(selected, 0x20) != track ||
                    WORD(selected, 0x18) != WORD(requested, 0x10)))
                    selected = 0;
            }
        }
        UNLOCK(lock);
        if (!selected)
            goto discard;
        if (row == ~0u)
            selected = 0;  /* allow the native shuffle and automatic start */
    } else {
        CALL(0x48878, void (*)(u8 *, u8 *, u32, u32, u8 *))
            (query, source, sort, reverse, dest);
        if (!count(dest))
            goto discard;
    }
    if (PTR(query, 0x44) != old)
        goto discard;
    CALL(0x5378c, void (*)(u8 *))(query);
    return selected;
discard:
    if (dest && dest != PTR(query, 0x44))
        CALL(0x537bc, void (*)(u8 *, int))(dest, 0);
    return (u8 *)~0u;
}

/* Queue actions inspired by Rosselman/ipod-mini-pixo-plus (e9cd3741),
 * play_next, up_next and skip_shuffle. 4G services and layout checked against
 * the 4.3.1.1 image. The 4G only edits an ephemeral playback playlist.
 *
 * MIT License
 *
 * Copyright (c) 2026 sd-zhang
 * Copyright (c) 2026 Franco Rossel
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */
#define REMOVE CALL(0x515e0, int (*)(u8 *))
#define ALLOC CALL(0x9b8e0, void *(*)(u32))
#define FREE CALL(0x9b6fc, void (*)(void *))
#define HANDOFF ((volatile u32 *)0x1452f030) /* playback.elf: gapless_handoff_state */
#define MANUAL 0x80u  /* high bit of the temporary entry flags, not track data */
enum { SONG, ALBUM, PLAYLIST, QUEUE };
enum { JUMP, NEXT, LAST, MOVE, DELETE, CLEAR };

struct context {
    u8 *query, *lock, *prefs, *audio, *queue, *current;
    u32 size, order, reverse;
};

static int valid_item(u8 *list, u8 *item) {
    return item && PTR(item, 0) == list && WORD(item, 0x10) &&
           !(item[0x1d] & 1) && PTR(item, 0x20);
}

static int same_queue(struct context *c) {
    return PTR(c->query, 0x44) == c->queue && PTR(c->audio, 0x2a4) == c->queue &&
           PTR(c->audio, 0x2a8) == c->current;
}

/* Use the same rank and lookup parameters as a8344..a8388 and a84b8..a8508.
 * Selector 39 resolves the current shuffle or playlist order at 9afbc.
 */
static int acquire(u8 *ui, struct context *c) {
    if (!ui || !(c->query = PTR(ui, 0x1c)) || !(c->lock = PTR(c->query, 0xa70)))
        return 0;
    LOCK(c->lock);
    if (PTR(ui, 0x1c) != c->query || PTR(c->query, 0xa70) != c->lock ||
        !(c->prefs = PTR(c->query, 0)) || !(c->audio = PTR(c->prefs, 4)) ||
        !(c->queue = PTR(c->query, 0x44)) || WORD(c->queue, 4) != 0x706c7374 ||
        !(c->current = PTR(c->audio, 0x2a8)) || !same_queue(c) ||
        !valid_item(c->queue, c->current) || !(c->size = count(c->queue))) {
        UNLOCK(c->lock);
        return 0;
    }
    c->order = c->audio[0x233] ? 4 : 39;
    c->reverse = c->order == 39 && (c->queue[0xe5] & 2);
    return 1;
}

static u8 *at(struct context *c, u32 row) {
    if (row >= c->size)
        return 0;
    u8 *item = ITEM(c->queue, c->order, c->reverse, row);
    return valid_item(c->queue, item) ? item : 0;
}

static int position(struct context *c) {
    u32 row = CALL(0x7205c, u32 (*)(u8 *, u32, u32))(c->current, c->order, c->reverse);
    return at(c, row) == c->current ? (int)row : -1;
}

int queue_count(u8 *ui) {
    struct context c;
    if (!acquire(ui, &c))
        return 0;
    UNLOCK(c.lock);
    return c.size;
}

int queue_current(u8 *ui) {
    struct context c;
    if (!acquire(ui, &c))
        return -1;
    int row = position(&c);
    UNLOCK(c.lock);
    return row;
}

/* The 4G importer maps mhit+0xa5 to track+0xa6 bit 1. The stock Shuffle
 * Songs command already filters it at 48914. Honour the same bit when the
 * setting changes in place. Explicit requests and album shuffle stay intact.
 */
static int skipped(u8 *item) {
    u8 *list = PTR(item, 0);
    u8 *prefs = PTR(list, 8);
    if (!(list[0xe4] & 1) || !prefs || prefs[0x92] || (item[0x1d] & (1 | MANUAL)))
        return 0;
    u8 *audio = PTR(prefs, 4);
    return (!audio || !audio[0x233]) && (PTR(item, 0x20)[0xa6] & 2);
}

int queue_eligible(u8 *item) {
    return CALL(0xaaa50, int (*)(u8 *))(item) && !skipped(item);
}

u8 *queue_initial(u8 *list, u32 order, u32 reverse, u32 row) {
    u8 *item = ITEM(list, order, reverse, row);
    if (!item || !skipped(item))
        return item;
    for (u32 i = row + 1, n = count(list); i < n; ++i) {
        item = ITEM(list, order, reverse, i);
        if (item && queue_eligible(item))
            return item;
    }
    return 0;
}

#ifdef R59
/* The stock Songs model (767b0) asks the UI provider for bitmap 3337.
 * A queue position identifies a single occurrence even in shuffle order. */
void *queue_speaker(u8 *ui, u32 row) {
    struct context c;
    if (!acquire(ui, &c))
        return 0;
    int playing = at(&c, row) == c.current;
    UNLOCK(c.lock);
    u8 *provider = PTR(ui, 0x10);
    return playing && provider ? CALL(0x69b30, void *(*)(u8 *, int))(provider, 0x3337) : 0;
}
#endif

static void title_locked(struct context *c, u8 *item, u16 *out) {
    /* 78a20 reads track+0x24 in the title table at DB+0xb0. The 76c90
     * accessor bounds the copy at 510 bytes. */
    if (!item || CALL(0x78a20, int (*)(u8 *, u16 *))(PTR(item, 0x20), out) ||
        out[0] > 255) {
        out[0] = 0;
#ifdef R59
    } else if (out[0] && item != c->current && skipped(item)) {
#else
    } else if (out[0] && (item == c->current || skipped(item))) {
#endif
        u32 n = out[0] > 253 ? 253 : out[0];
        for (u32 i = n; i; --i)
            out[i + 2] = out[i];
#ifdef R59
        out[1] = '-';
#else
        out[1] = item == c->current ? '>' : '-';
#endif
        out[2] = ' ';
        out[0] = n + 2;
    }
}

int queue_title(u8 *ui, u32 row, u16 *out) {
    struct context c;
    if (!out)
        return 0;
    out[0] = 0;
    if (!acquire(ui, &c))
        return 0;
    title_locked(&c, at(&c, row), out);
    UNLOCK(c.lock);
    return out[0] != 0;
}

#ifndef R60
int queue_stats(u8 *ui, u32 *minutes) {
    struct context c;
    if (!minutes)
        return 0;
    *minutes = 0;
    if (!acquire(ui, &c)) {
#ifdef R54
        queue_forget();
#endif
        return 0;
    }
#ifdef R54
    u32 flags = HALF(c.queue, 0xe4) | ((u32)c.prefs[0x92] << 16);
    if (totals.queue == (u32)c.queue && totals.current == (u32)c.current &&
        totals.entry_id == WORD(c.current, 0x10) && totals.size == c.size &&
        totals.revision == WORD(c.queue, 0xe0) && totals.flags == flags &&
        totals.order == c.order) {
        *minutes = totals.minutes;
        u32 n = totals.songs;
        UNLOCK(c.lock);
        return n;
    }
    queue_forget();
#endif
    int row = position(&c);
    u32 songs = 0, fraction = 0;
    unsigned long long whole = 0;
    if (row >= 0) {
        for (u32 i = row + 1; i < c.size; ++i) {
            u8 *item = at(&c, i);
            if (!item)
                goto invalid;
            if (skipped(item))
                continue;
            /* a9728..a9768 imports start, stop, full duration in ms.
             * Split before summing so even 65,535 long tracks cannot wrap. */
            u8 *track = PTR(item, 0x20);
            u32 ms = WORD(track, 0x5c), start = WORD(track, 0x60), stop = WORD(track, 0x64);
            if (stop && stop < ms)
                ms = stop;
            if (start < ms)
                ms -= start;
            whole += ms / 60000;
            fraction += ms % 60000;
            ++songs;
        }
    }
#ifndef R54
    UNLOCK(c.lock);
#endif
    whole += (fraction + 59999) / 60000;
    *minutes = whole > 0x7fffffff ? 0x7fffffff : (u32)whole;
#ifdef R54
    if (row >= 0 && same_queue(&c)) {
        totals.current = (u32)c.current;
        totals.entry_id = WORD(c.current, 0x10);
        totals.size = c.size;
        totals.revision = WORD(c.queue, 0xe0);
        totals.flags = flags;
        totals.order = c.order;
        totals.songs = songs;
        totals.minutes = *minutes;
        totals.queue = (u32)c.queue;
    }
    UNLOCK(c.lock);
#endif
    return songs;
invalid:
    UNLOCK(c.lock);
    return 0;
}

#endif

/* Never change an On-The-Go, Music Quiz, Audiobooks, podcast, library or
 * user playlist. 9d98c..9d994 marks a newly allocated playing queue. */
static int editable(struct context *c) {
    u8 *list = c->queue;
    u8 *query = c->query;
    if (!(list[0xe4] & 0x40) || (list[0xe5] & 0x80) || c->reverse ||
        c->order != 39 || WORD(list, 0xa8) > 1 ||
        WORD(c->audio, 0x2748) > 1 || /* a9708: one ID for ordinary playback */
        ((list[0xe4] & 3) == 1 && c->size > 1) ||
        PTR(list, 0xc) != c->lock || PTR(list, 8) != c->prefs)
        return 0;
    for (u32 off = 0x48; off <= 0x58; off += 4)
        if (PTR(query, off) == list)
            return 0;
    u8 **library = (u8 **)PTR(query, 0xa7c);
    u32 n = WORD(query, 0xa80);
    if (!library || !n || n > 65535)
        return 0;
    for (u32 i = 0; i < n; ++i)
        if (library[i] == list)
            return 0;
    return 1;
}

static u8 *source_for(struct context *c, u32 kind, u32 row) {
    u8 *q = c->query;
    if (kind == PLAYLIST) {
        /* c66fc adds one to skip the master playlist. UI row 0 is valid. */
        u8 **lists = (u8 **)PTR(q, 0xa7c);
        if (!lists || row >= 65535 || row + 1 >= WORD(q, 0xa80))
            return 0;
        return lists[row + 1];
    }
    if (kind == SONG || kind == ALBUM) {
        if (q[0xab5] || !PTR(q, 0xa7c) || WORD(q, 0x40) >= WORD(q, 0xa80))
            return 0;
        return CALL(0x6bdac, u8 *(*)(u8 *))(q);
    }
    return 0;
}

static u8 *song_at(struct context *c, u8 *source, u32 row) {
    u8 **index = (u8 **)PTR(c->query, 0xaac);
    if (!index || row >= WORD(c->query, 0xab0))
        return 0;
    return valid_item(source, index[row]) ? index[row] : 0;
}

/* Stage the title and selection under the same lock. At commit, keep the
 * lock from revalidation through the last mutation. */
static u32 token_locked(struct context *c, u32 kind, u32 row, u16 *name) {
    u32 id = 0;
    if (editable(c)) {
        if (kind == QUEUE) {
            u8 *item = at(c, row);
            if (name)
                title_locked(c, item, name);
            if (item)
                id = WORD(item, 0x10);
        } else {
            u8 *src = source_for(c, kind, row);
            if (src && count(src)) {
                if (kind == SONG) {
                    u8 *item = song_at(c, src, row);
                    if (item)
                        id = WORD(item, 0x10);
                } else if (kind == PLAYLIST) {
                    id = (u32)src;
                } else if (row && row <= WORD(c->query, 0xaa0) && PTR(c->query, 0xa9c)) {
                    id = WORD(PTR(c->query, 0xa9c), (row - 1) * 4);
                }
                if (id)
                    id ^= (u32)src >> 3;
            }
        }
    }
    if (id) {
        id = id * 65599u ^ (u32)c->queue ^ WORD(c->current, 0x10) ^
             (c->size << 16) ^ WORD(c->queue, 0xe0) ^ ((c->queue[0xe4] & 3u) << 14);
        if (!id)
            id = 1;
    }
    return id;
}

u32 queue_token(u8 *ui, u32 kind, u32 row, u16 *name) {
    struct context c;
    if (!acquire(ui, &c))
        return 0;
    u32 id = token_locked(&c, kind, row, name);
    UNLOCK(c.lock);
    return id;
}

static int busy(void) {
    /* The wake cookie and output phase both clear at reuse/drain. Dispatch
     * can keep the preceding track's cookie until the next EOF. */
    return HANDOFF[32/4] || HANDOFF[56/4];
}

static void invalidate(struct context *c) {
    /* UI-owned prospect is published last in gapless_monitor_request.
     * Revoke before changing or freeing a successor. Keep all decoder-owned
     * words, including the generation and handoff phase, untouched. */
    HANDOFF[44/4] = 0;
    HANDOFF[48/4] = 0;
    HANDOFF[52/4] = 0;
    WORD(c->prefs, 0xb54) = 0;  /* cache lookahead at 3f114..3f1e8 */
}

/* Match the 4G query's four ordinary filters without changing the selected
 * album, cached per-item predicate or visible index. 4e028 checks the same
 * fields using the native Unicode comparer. */
static int matches(u8 *q, u8 *track, u16 *album) {
    const u32 getter[4] = {0x78854, 0x78604, 0x786e8, 0x785b8};
    const u8 field[4] = {0x3c, 0x28, 0x38, 0x30};
    for (u32 i = 0; i != 4; ++i) {
        u16 *filter = i == 3 ? album : (u16 *)(q + 0x70 + i * 0x200);
        if (!filter[0])
            continue;
        u16 *data = 0;
        u32 length = 0;
        if (!WORD(track, field[i]))
            return 0;
        if (CALL(getter[i], int (*)(u8 *, u16 **, u32 *))(track, &data, &length))
            return -1;
        if (!data || !length ||
            CALL(0x413d0, int (*)(u8 *, u16 *, u32, u16 *, u32))
            (PTR(q, 0), data, length, filter + 1, filter[0]))
            return 0;
    }
    return 1;
}

/* Resolve the complete source before the first insertion. A bad index, empty
 * album, allocation error or oversized batch must leave the queue alone. */
static u8 **collect(struct context *c, u32 kind, u32 row, u32 *length) {
    u8 *list = source_for(c, kind, row);
    if (!list || list == c->queue || WORD(list, 4) != 0x706c7374 ||
        PTR(list, 0xc) != c->lock || !count(list))
        return 0;
    u32 total = kind == SONG ? 1 : count(list);
    u16 album[256];
    if (kind == ALBUM && (!row || !PTR(c->query, 0xa9c) ||
        CALL(0x6e5d0, int (*)(u8 *, u32, u16 *))(c->query, row - 1, album) ||
        !album[0] || album[0] > 255))
        return 0;
    u8 **items = ALLOC(total * sizeof(*items));
    if (!items)
        return 0;
    u32 n = 0;
    for (u32 i = 0; i < total; ++i) {
        u8 *item;
        if (kind == SONG)
            item = song_at(c, list, row);
        else if (kind == ALBUM)
            item = ITEM(list, 6, c->query[0xa78], i);
        else
            item = ITEM(list, 1, 0, i);
        if (!valid_item(list, item))
            goto fail;
        if (kind == ALBUM) {
            int match = matches(c->query, PTR(item, 0x20), album);
            if (match < 0)
                goto fail;
            if (!match)
                continue;
        }
        items[n++] = item;
    }
    if (n && n + c->size <= 65535 && source_for(c, kind, row) == list) {
        *length = n;
        return items;
    }
fail:
    FREE(items);
    return 0;
}

/* Edits invalidate the native sort vectors on each link change. Capture the
 * playing order first, including exact duplicate identities. The source and
 * rank vectors are private to this critical section. */
static int edit(struct context *c, u32 kind, u32 row, u32 op, int *landing) {
    u32 n = 0, here = ~0u;
    int success = 0;
    u8 **batch = 0;
    if (kind < QUEUE) {
        if ((op != NEXT && op != LAST) || !(batch = collect(c, kind, row, &n)))
            return 0;
    } else if (kind != QUEUE || op < MOVE || op > CLEAR ||
               (op != CLEAR && row >= c->size))
        return 0;
    u8 **order = ALLOC(c->size * sizeof(*order));
    if (!order)
        goto done;
    u8 *head = PTR(c->queue, 0x24);
    for (u32 i = 0; i < c->size; ++i) {
        order[i] = at(c, i);
        if (!order[i] || PTR(order[i], 4) != head)
            goto done;
        if (order[i] == c->current)
            here = i;
    }
    if (here == ~0u || !same_queue(c) || c->size != count(c->queue) || busy())
        goto done;
    if (op == CLEAR) {
        if (here + 1 >= c->size)
            goto done;
        invalidate(c);
        for (u32 i = c->size; i > here + 1; --i)
            if (REMOVE(order[i - 1]))
                goto done;
    } else if (op == DELETE) {
        if (row == here)
            goto done;
        invalidate(c);
        if (REMOVE(order[row]))
            goto done;
    } else {
        u8 *pos[2] = {head, c->current};
        if (op == MOVE) {
            if (row == here)
                goto done;
            invalidate(c);
            /* Native unlink and insert retain this wrapper's database ID,
             * track references and owner. Neither primitive frees an item. */
            CALL(0xdf864, void (*)(u8 *, int))(order[row], 1);
            CALL(0x9771c, void (*)(u8 *, u8 **, int))(order[row], pos, 1);
            order[row][0x1d] |= MANUAL;
        } else {
            if (op == NEXT || here + 1 == c->size)
                invalidate(c);
            for (u32 i = 0; i < n; ++i) {
                u8 *item = CLONE(batch[i], c->queue, op == LAST ? 0 : pos, 0);
                if (!item) {
                    while (i)
                        REMOVE(batch[--i]);
                    goto done;
                }
                item[0x1d] |= MANUAL;
                pos[1] = batch[i] = item;
            }
        }
        if (c->queue[0xe4] & 1) {
            /* d0b50 assigns ascending keys in playback order. Renumber from
             * the original snapshot, so gaps or large keys cannot overflow. */
            u32 key = 0;
            for (u32 i = 0; i < c->size; ++i) {
                if (op == MOVE && row == i)
                    continue;
                WORD(order[i], 0x24) = key++;
                if (here == i && op != LAST) {
                    if (op == MOVE)
                        WORD(order[row], 0x24) = key++;
                    else
                        for (u32 j = 0; j < n; ++j)
                            WORD(batch[j], 0x24) = key++;
                }
            }
            if (op == LAST)
                for (u32 j = 0; j < n; ++j)
                    WORD(batch[j], 0x24) = key++;
            c->queue[0xe4] |= 2;
            WORD(c->queue, 0xe0) += 1;
            CALL(0x53d7c, void (*)(u8 *, int))(c->queue, 2);
        }
    }
    if (landing)
        *landing = op == MOVE ? here + (row > here) : row;
    success = 1;
done:
    if (order)
        FREE(order);
    if (batch)
        FREE(batch);
    return success;
}

int queue_command(u8 *ui, u32 kind, u32 row, u32 op, u32 expected, int *landing) {
    struct context c;
    if (busy() || !acquire(ui, &c))
        return 0;
#if defined(R54) && !defined(R60)
    queue_forget();
#endif
    if (kind == QUEUE && op == JUMP) {
        u8 *target = at(&c, row);
        UNLOCK(c.lock);
        if (!target || !same_queue(&c) || busy())
            return 0;
        if (target == c.current && WORD(c.audio, 0x2768))
            return 1;
        invalidate(&c);
        /* a8c20 skips the optional reshuffle when flags are zero. */
        if (CALL(0xa8be8, int (*)(u8 *, u8 *, int))(c.audio, target, 0))
            return 0;
    } else {
        int ok = expected && expected == token_locked(&c, kind, row, 0) &&
                 edit(&c, kind, row, op, landing);
        UNLOCK(c.lock);
        if (!ok)
            return 0;
        CALL(0xaa490, void (*)(u8 *))(c.queue);
    }
    CALL(0xe0de4, void (*)(u8 *))(ui);
    return 1;
}
