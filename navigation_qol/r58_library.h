/* 4G 3.1.1 MusicUI only. The cursor spans four arrays, while each match
 * retains a row relative to its own source. Podcast episodes and audiobooks
 * already occur in Songs. Never append a second copy from a special list. */
/* Collection kinds also select the three native browse destinations.
 * Ordinary songs use the 5.5G's plain row, with no bitmap. */
enum { ARTIST, RECORD, MIX, PODCAST, BOOK, TRACK };
static struct {
    u32 artists, albums, playlists, tracks;
    u32 artist_index, album_index, playlist_index, master;
    u32 track_start, return_to;
    u8 kind[LIMIT];
} catalog;

/* Native 1-bit BMap, big-endian pixels in aligned 4-byte scanlines.
 * The list's 3368 property and the editor draw from these same pixels. */
struct badge { u32 header[7], row[11]; };
#define BADGE {0,0,11,12,0x10004,0,44}
#define B(v) ((((v)&0xff0)>>4)|(((v)&15)<<12))
static const struct badge badges[]={
    {BADGE,{B(0x0f0),B(0x1f8),B(0x1f8),B(0x1f8),B(0x0f0),B(0x060),
            B(0x0f0),B(0x3fc),B(0x7fe),B(0x7fe),B(0x7fe)}},
    {BADGE,{B(0x0f0),B(0x30c),B(0x442),B(0x482),B(0x961),B(0x891),
            B(0x869),B(0x412),B(0x422),B(0x30c),B(0x0f0)}},
    {BADGE,{B(0x000),B(0x006),B(0xf8e),B(0x00a),B(0x008),B(0xf88),
            B(0x008),B(0x038),B(0xf78),B(0x070),B(0x000)}},
    {BADGE,{B(0x0f0),B(0x30c),B(0x4f2),B(0x50a),B(0xa65),B(0xa65),
            B(0x909),B(0x4f2),B(0x2f4),B(0x060),B(0x060)}},
    {BADGE,{B(0x000),B(0x79e),B(0x861),B(0x861),B(0x861),B(0x861),
            B(0x861),B(0x861),B(0x861),B(0xf9f),B(0x060)}}
};
#undef B
#undef BADGE

static void bind_catalog(u8 *q) {
    /* 7157c and 714f8 are the cache getters behind Artists and Albums.
     * Only bind on activation, never from an event or paint callback. */
    find.index=find.size=0;
    if (!find.db || q[0xab5] || W(q,0xa80)>65536 || W(q,0xab0)>65535) return;
    u8 **lists=(u8 **)P(q,0xa7c);
    if (W(q,0xa80) && (!lists || !lists[0])) return;
    catalog.master=W(q,0xa80) ? (u32)lists[0] : 0;
    if (catalog.master && W(q,0xab0) && W(lists[0],4)==0x706c7374 &&
        W(lists[0],0xc)==find.db && W(lists[0],0x24)) {
        FN(0x7157c,u32 (*)(u8 *))(q);
        FN(0x714f8,u32 (*)(u8 *))(q);
    }
    catalog.artists=W(q,0xa90);
    catalog.albums=W(q,0xaa0);
    catalog.playlists=W(q,0xa80);
    catalog.tracks=W(q,0xab0);
    catalog.artist_index=W(q,0xa8c);
    catalog.album_index=W(q,0xa9c);
    catalog.playlist_index=W(q,0xa7c);
    if (catalog.artists>65535 || catalog.albums>65535 ||
        (catalog.artists && !catalog.artist_index) || (catalog.albums && !catalog.album_index) ||
        (catalog.tracks && !W(q,0xaac))) return;
    find.index=W(q,0xaac);
    catalog.track_start=catalog.artists+catalog.albums+
                        (catalog.playlists ? catalog.playlists-1 : 0);
    find.size=catalog.track_start+catalog.tracks;
}

static int catalog_valid(u8 *q) {
    return q && find.size && !W(q,0x40) && !q[0xab5] && W(q,0xa70)==find.db &&
        W(q,0xaac)==find.index && W(q,0xab0)==catalog.tracks &&
        W(q,0xa8c)==catalog.artist_index && W(q,0xa90)==catalog.artists &&
        W(q,0xa9c)==catalog.album_index && W(q,0xaa0)==catalog.albums &&
        W(q,0xa7c)==catalog.playlist_index && W(q,0xa80)==catalog.playlists &&
        (!catalog.playlists || W(P(q,0xa7c),0)==catalog.master);
}

static int group_name(u8 *q,u32 kind,u32 row,u16 *name) {
    if (kind==ARTIST)
        return row<catalog.artists && library_name(q,0xdc,W(P(q,0xa8c),4*row),name);
    if (kind==RECORD)
        return row<catalog.albums && library_name(q,0x134,W(P(q,0xa9c),4*row),name);
    if (kind!=MIX || row+1>=catalog.playlists) return 0;
    u8 *pl=P(P(q,0xa7c),4*(row+1));
    if (!pl || (u32)pl==catalog.master || W(pl,4)!=0x706c7374 ||
        W(pl,0xc)!=find.db || (pl[0xe5]&128)) return 0;
    /* 6ebd8 discards the getter's status. The checked playlist is already
     * in hand, so ask the same accessor directly and honor a failed read. */
    return !FN(0x71f08,int (*)(u8 *,u16 *))(pl,name) && *name && *name<=255;
}

static u32 match_position(u32 hit) {
    u32 kind=catalog.kind[hit], row=find.results[hit];
    if (kind==ARTIST) return row;
    if (kind==RECORD) return catalog.artists+row;
    if (kind==MIX) return catalog.artists+catalog.albums+row;
    return catalog.track_start+row;
}

static int contains_query(const u16 *s,u32 n,u32 hit) {
    if (n<find.length) return 0;
    const u16 *end=s+n;
    if (hit==1) {
        u32 key=find.prefix[0],lower=key>='A' ? key+32 : key;
        while (s<end) {
            u32 c=*s++;
            if (c==key || c==lower) return 1;
        }
    } else {
        u32 state=0;
        while (s<end) {
            u32 c=*s++;
            state=c<128 ? ((state<<1)|1u)&find.masks[c] : 0;
            if (state&hit) return 1;
        }
    }
    return 0;
}

static void unpin(u8 **held) {
    if (*held) FN(0xdfa48,int (*)(u8 *))(*held);
    *held=0;
}

/* 76c90 copies up to 510 bytes and pins the table once per name.
 * 76af8 gives the same UTF-16 bytes while the table is pinned. Consume
 * them before any other service call. No pointer survives the batch. */
static int match_name(u8 *q,u32 kind,u32 row,u8 *track,u8 **held,u32 hit) {
    u16 name[256];
    if (kind==MIX) {
        unpin(held);
        return group_name(q,kind,row,name) && contains_query(name+1,name[0],hit);
    }
    u32 offset,id;
    if (kind==ARTIST) {
        offset=0xdc;
        id=W(catalog.artist_index,4*row);
    } else if (kind==RECORD) {
        offset=0x134;
        id=W(catalog.album_index,4*row);
    } else {
        if (!track) return 0;
        offset=0xb0;
        id=W(track,0x24);
    }
    if (!id) return 0;
    u8 *table=P(q,0xa70)+offset;
    if (*held!=table) {
        unpin(held);
        if (!FN(0x98b20,int (*)(u8 *))(table)) *held=table;
    }
    if (*held) {
        u16 *s=0;
        u32 bytes=0;
        if (FN(0x76af8,int (*)(u8 *,u32,u16 **,u32 *))(table,id,&s,&bytes) ||
            !s || (bytes&1)) return 0;
        if (!((u32)s&1)) return contains_query(s,bytes>510 ? 255 : bytes/2,hit);
        unpin(held);
    }
    /* An unaligned or unpinned value needs the bounded copying getter. */
    return library_name(q,offset,id,name) && contains_query(name+1,name[0],hit);
}

static u32 track_kind(u8 *q,u32 row,u8 *t,u32 *budget) {
    /* Check just the matched titles. Use Apple's record loader and suffix
     * test from 49744. Only a successful load exposes the path. */
    if (t[0x12]!=1) {
        --*budget;
        u8 *db=P(q,0xa70);
        FN(0x98b48,void (*)(u8 *))(db);
        int current=catalog_valid(q) && t==song(q,row);
        int rc=current ? FN(0xacd10,int (*)(u8 *,int))(t,0) : -1;
        FN(0xdfa74,void (*)(u8 *))(db);
        if (!current || !catalog_valid(q) || t!=song(q,row)) return ~0u;
        if (rc || t[0x12]!=1) return TRACK;
    }
    if (t[0xa6]&1) return PODCAST;
    const u8 *name=t+0xb0;
    u32 n=0;
    while (n<36 && name[n]) ++n;
    return n<36 && FN(0x91c20,int (*)(const u8 *,u32))(name,n) ? BOOK : TRACK;
}

/* Compact the old preview in place before continuing at the first
 * unchecked row. Output can never overtake the input being filtered. */
static void scan_library(u8 *q,u32 limit,u32 cached) {
    u32 hit=1u<<(find.length-1),loads=PREVIEW,k=0;
    u8 *held=0;
    for (u32 n=0;n<BATCH && find.count<limit;n++) {
        u32 row,kind;
        if (k<cached) {
            row=find.results[k];
            kind=catalog.kind[k++];
        } else {
            if (find.next>=find.size) break;
            row=find.next++;
            if (row>=catalog.track_start) {
                row-=catalog.track_start;
                kind=TRACK;
            } else if (row<catalog.artists) kind=ARTIST;
            else if ((row-=catalog.artists)<catalog.albums) kind=RECORD;
            else {
                row-=catalog.albums;
                kind=MIX;
            }
        }
        u8 *t=kind>MIX ? song(q,row) : 0;
        if (!match_name(q,kind,row,t,&held,hit)) continue;
        if (kind>MIX) {
            if (t[0x12]!=1) unpin(&held);
            kind=track_kind(q,row,t,&loads);
            if (kind>TRACK) {
                find.size=find.count=0;
                break;
            }
        }
        catalog.kind[find.count]=kind;
        find.results[find.count++]=(u16)row;
        if (!loads) break;
    }
    unpin(&held);
}

static int search_destination(u8 *q,struct shortcut *dest) {
    u32 hit=find.playing, kind=catalog.kind[hit];
    u32 row=find.results[hit];
    if (!group_name(q,kind,row,dest->name)) return 0;
    dest->album=kind; /* 0 opens Albums, 1 opens Songs, 2 selects a playlist */
    dest->track=kind==MIX ? row : 0;
    return 1;
}

static void restore_search_row(void) {
    if (!catalog.return_to) return;
    if (catalog.return_to<=find.count) {
        reveal(FIND,catalog.return_to-1);
        catalog.return_to=0;
    } else if (find.next>=find.size) catalog.return_to=0;
}
