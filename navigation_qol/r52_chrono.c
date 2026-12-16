/* Monochrome 4G, Apple 3.1.1. The UI owns the session mode. Keep both
 * indexes in the native query and retain no album or track pointers. */
#include <stdint.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define WORD(p,o) (*(u32 *)((u8 *)(p)+(o)))
#define HALF(p,o) (*(u16 *)((u8 *)(p)+(o)))
#define PTR(p,o) ((u8 *)WORD(p,o))
#define CALL(a,t) ((t)(a))
#define LOCK CALL(0x98b48,void (*)(u8 *))
#define UNLOCK CALL(0xdfa74,void (*)(u8 *))
#define ALLOC CALL(0x9b8e0,void *(*)(u32))
#define FREE CALL(0x9b6fc,void (*)(void *))
#define ALBUMS(q) CALL(0x4a1d0,int (*)(u8 *,u32,u32))((q),2,0)

enum { TITLE, OLDEST, NEWEST };
u32 chrono_mode;

#ifdef R64
/* During the locked song scan the selected album (query + 0x670)
 * is fixed. Copy the last title, never retain a storage pointer. */
struct album_match {
    u32 length;
    int result;
    u16 title[40];
};
_Static_assert(sizeof(struct album_match) <= 96-4, "song index scan frame");

int album_scan_compare(struct album_match *last,const u16 *name,u32 n,const u16 *selected)
{
    if (n && n<=40) {
        u32 i=0;
        if (last->length==n) {
            while (i<n && last->title[i]==name[i]) ++i;
            if (i==n) return last->result;
        }
        for (;i<n;++i) last->title[i]=name[i];
        last->length=n;
    } else last->length=0;
    u8 *query=(u8 *)selected-0x672;
    int result=CALL(0x413d0,int (*)(u8 *,const u16 *,u32,const u16 *,u32))
        (PTR(query,0),name,n,selected,HALF(query,0x670));
    last->result=result;
    return result;
}
#endif

#ifdef R62
#include "r62_recent.h"

static void recent_insert(struct recent_index *index,u32 date,u32 row,u32 id)
{
    if (!date) return;
    struct recent_album *a=index->album;
    u32 i=index->count;
    if (i==RECENT_LIMIT) {
        if (date<=a[i-1].date) return;
        --i;
    } else ++index->count;
    while (i && date>a[i-1].date) {
        a[i]=a[i-1];
        --i;
    }
    a[i]=(struct recent_album){date,row,id};
}

#ifdef R64
static int named_album(u8 *track)
{
    u16 *name;
    u32 bytes;
    return PTR(track,0) && !CALL(0x76af8,int (*)(u8 *,u32,u16 **,u32 *))
        (PTR(track,0)+0x134,WORD(track,0x30),&name,&bytes) && name && bytes;
}

/* With a locked order we can defer an alias lookup until we know
 * which date wins. Only a blank or unreadable winner needs a second
 * look at this album's rows. Never retain a track across the unlock. */
static u32 recent_date(u8 **order,u32 start,u32 end,u32 id,u32 date,u8 *alias)
{
    if (!alias || named_album(alias)) return date;
    date=0;
    for (u32 i=start;i<end;++i) {
        u8 *item=order[i];
        if (!item || item[0x1c]!=1) continue;
        u8 *t=PTR(item,0x20);
        if (!t || t==alias || WORD(t,0x58)<=date || !WORD(t,0x30)) continue;
        if (WORD(t,0x30)==id || named_album(t)) date=WORD(t,0x58);
    }
    return date;
}
#endif

/* Revisit the same filtered selector 6 as 4a320 on explicit entry only.
 * Use the IDs published by 4a454 as group boundaries. Aliases with
 * equal names can have distinct string IDs. Skip unnamed tracks. */
int recent_build(u8 *q,struct recent_index *index)
{
    index->count=index->total=0;
    if (!PTR(q,0xa70) || ALBUMS(q)) return 0;
    u8 *list=CALL(0x6bdac,u8 *(*)(u8 *))(q);
    if (!list || !PTR(list,0x24)) return 0;
    u8 *lock=PTR(q,0xa70);
    LOCK(lock);
    u32 *ids=(u32 *)PTR(q,0xa9c), n=WORD(q,0xaa0);
    u8 *header=PTR(list,0x24);
    u32 total=HALF(header,0x2c)+HALF(header,0x2e), group=0, newest=0;
    /* 6e4ac -> 6e400 -> 9afbc. Selector 6 is unchanged, forward,
     * with +264+6*4 pointing at the array if there are no folders. */
    u8 **order=WORD(list,4)==0x706c7374 && !HALF(header,0x2c) && PTR(list,0x27c)
        ? (u8 **)(PTR(list,0x27c)+0x10) : 0;
    if (ids && n && n<=65535) {
#ifdef R64
        u8 *alias=0;
        u32 start=0;
#endif
        for (u32 i=0;i<total;++i) {
            u8 *item=order ? order[i] : CALL(0x6e4ac,u8 *(*)(u8 *,u32,u32,u32))(list,6,0,i);
            if (!item || !PTR(item,0x20)) continue;
            /* Same cached predicate as 4e030 and 4e234. */
            if (item[0x1c] ? item[0x1c]!=1 : !CALL(0x4e028,int (*)(u8 *,u8 *))(q,item)) continue;
            u8 *track=PTR(item,0x20);
            u32 id=WORD(track,0x30);
            if (!id) continue;
            if (group<n && id==ids[group]) {
#ifdef R64
                if (alias) newest=recent_date(order,start,i,ids[group-1],newest,alias);
                start=i;
                alias=0;
#endif
                if (group) recent_insert(index,newest,group,ids[group-1]);
                ++group;
                newest=0;
            } else if (!group || WORD(track,0x58)<=newest) continue;
#ifdef R64
            else if (order) alias=id==ids[group-1] ? 0 : track;
            else if (id!=ids[group-1] && !named_album(track)) continue;
#else
            else if (id!=ids[group-1]) {
                u16 *name;
                u32 bytes;
                if (!PTR(track,0) || CALL(0x76af8,int (*)(u8 *,u32,u16 **,u32 *))
                    (PTR(track,0)+0x134,id,&name,&bytes) || !name || !bytes) continue;
            }
#endif
            if (WORD(track,0x58)>newest) newest=WORD(track,0x58);
        }
        if (group==n) {
#ifdef R64
            if (alias) newest=recent_date(order,start,total,ids[n-1],newest,alias);
#endif
            recent_insert(index,newest,n,ids[n-1]);
            index->total=n;
        } else index->count=0;
    }
    UNLOCK(lock);
    return index->count;
}
#endif

#ifdef R54
/* The native query's first word is the preferences owner. During a sort
 * change only the synchronous index constructor sees the proposed mode. */
#define SORT_SHIFT 27
#define SORT_MASK (3u << SORT_SHIFT)
u32 chrono_get(u8 *q)
{
    if (chrono_mode)
        return chrono_mode-1;
    u8 *prefs = q ? PTR(q,0) : 0;
    u32 mode = prefs ? (WORD(prefs,0xb34) & SORT_MASK) >> SORT_SHIFT : TITLE;
    return mode <= NEWEST ? mode : TITLE;
}
#define ORDER(q) chrono_get(q)
#else
#define ORDER(q) chrono_mode
#endif

static int artist_all(u8 *q)
{
    return q && PTR(q,0xa70) && !WORD(q,0x40) && !q[0xab4] && !q[0xab5] &&
           HALF(q,0x270) && HALF(q,0x270)<=255 && !HALF(q,0x670);
}

/* Fixed queue_copy ABI for direct Play on All, before Songs has opened.
 * 0 aborts the copy, 1 keeps native traversal, 2 consumes the visible index. */
__attribute__((section(".first")))
int chrono_ensure_songs(u8 *q)
{
    if (!ORDER(q) || !artist_all(q))
        return 1;
    if (CALL(0x4bc64,int (*)(u8 *))(q) || !PTR(q,0xaac))
        return 0;
    return 2;
}

#ifndef R54
u32 chrono_get(void)
{
    return chrono_mode;
}
#endif

/* Rebuild through the original index constructor. Save the live cache
 * through both allocations so a failed sort leaves every old row usable. */
int chrono_set(u8 *ui,u32 mode)
{
    u8 *q=ui ? PTR(ui,0x1c) : 0;
    if (mode>NEWEST || !artist_all(q) || !PTR(q,0xa9c))
        return 0;
#ifdef R54
    if (!PTR(q,0) || chrono_mode) return 0;
#endif
    u32 prior=ORDER(q);
    if (prior==mode)
        return 1;
    u8 *old=PTR(q,0xa9c);
    u32 count=WORD(q,0xaa0);
    WORD(q,0xa9c)=WORD(q,0xaa0)=0;
#ifdef R54
    chrono_mode=mode+1;
    int failed=ALBUMS(q);
    chrono_mode=0;
    if (failed || !PTR(q,0xa9c)) {
#else
    chrono_mode=mode;
    if (ALBUMS(q) || !PTR(q,0xa9c)) {
        chrono_mode=prior;
#endif
        WORD(q,0xa9c)=(u32)old;
        WORD(q,0xaa0)=count;
        return 0;
    }
    FREE(old);
#ifdef R54
    /* cb258 loads the owner through its single-word bridge and marks
     * +b44 dirty only when the full saved mask actually changed. */
    u32 mask=WORD(PTR(q,0),0xb34);
    CALL(0xcb258,void (*)(u8 *,u32))(q,(mask & ~SORT_MASK) | (mode << SORT_SHIFT));
#endif
    CALL(0x9129c,void (*)(u8 *))(q);  /* dependent Songs cache and disc footer */
    WORD(ui,0x1504)=~0u;            /* e033c must publish even at equal count */
    CALL(0xe033c,void (*)(u8 *))(ui);
    return 1;
}

/* One transient allocation per publish. Heapsort uses constant stack and
 * the original row as the final key for stable ties in either direction. */
struct row { u32 key, tie, value; };

static int before(struct row a,struct row b)
{
    return a.key<b.key || (a.key==b.key && a.tie<b.tie);
}

static void sift(struct row *rows,u32 n,u32 i)
{
    struct row top=rows[i];
    while (2*i+1<n) {
        u32 child=2*i+1;
        if (child+1<n && before(rows[child],rows[child+1]))
            ++child;
        if (!before(top,rows[child]))
            break;
        rows[i]=rows[child];
        i=child;
    }
    rows[i]=top;
}

static void sort(struct row *rows,u32 n)
{
    for (u32 i=n/2;i;)
        sift(rows,n,--i);
    while (n>1) {
        struct row first=rows[0];
        rows[0]=rows[--n];
        rows[n]=first;
        sift(rows,n,0);
    }
}

static void map_albums(struct row *rows,const u32 *ids,u32 n)
{
    for (u32 i=0;i<n;++i)
        rows[i]=(struct row){ids[i],i,0};
    sort(rows,n);
}

/* Native 4a390 deduplicates by text, so a track can carry a different
 * string ID from its displayed album. Match those aliases with the same
 * database comparer. Copy the first string before borrowing the other. */
static struct row *alias(struct row *rows,u32 n,u8 *track,struct row *last)
{
    u16 name[256];
    u8 *table=PTR(track,0)+0x134;
    if (CALL(0x76c90,int (*)(u8 *,u32,u16 *))(table,WORD(track,0x30),name) ||
        !name[0] || name[0]>255)
        return 0;
    for (u32 i=0;i<=n;++i) {
        struct row *row=i ? &rows[i-1] : last;
        u16 *data=0;
        u32 bytes=0;
        if (!row || (i && row==last) ||
            CALL(0x76af8,int (*)(u8 *,u32,u16 **,u32 *))(table,row->key,&data,&bytes) ||
            !data || bytes!=2u*name[0])
            continue;
        if (!CALL(0x413d0,int (*)(u8 *,u16 *,u32,u16 *,u32))
                (PTR(track,0),name+1,name[0],data,bytes/2))
            return row;
    }
    return 0;
}

static struct row *find_album(struct row *rows,u32 n,u8 *track,struct row *last)
{
    u32 id=WORD(track,0x30),lo=0,hi=n;
    if (!id || !n)
        return 0;
    if (last && last->key==id)
        return last;
    while (lo<hi) {
        u32 mid=(lo+hi)/2;
        if (rows[mid].key<id)
            lo=mid+1;
        else
            hi=mid;
    }
    if (lo<n && rows[lo].key==id)
        return &rows[lo];
    return alias(rows,n,track,last);
}

/* 4a498, Albums only. The old letters_finish has already compacted the
 * per-album initials behind the IDs. Revisit selector 6 under the native
 * query lock, applying its cached predicate before considering the year. */
int chrono_albums(u8 *q,u32 *ids,u32 n,u8 *list)
{
    if (!artist_all(q) || n<2)
        return 1;
#ifdef R54
    u32 mode=ORDER(q);
    if (!mode) return 1;
#define ALBUM_ORDER mode
#else
#define ALBUM_ORDER chrono_mode
#endif
    if (n>65535 || !list || !PTR(list,0x24))
        return 0;
    struct row *rows=ALLOC(n*sizeof(*rows)),*last=0;
    if (!rows)
        return 0;
    map_albums(rows,ids,n);
    u8 *letters=(u8 *)(ids+n);
    u8 *lock=PTR(q,0xa70);
    LOCK(lock);
    u8 *header=PTR(list,0x24);
    u32 total=HALF(header,0x2c)+HALF(header,0x2e);
    for (u32 i=0;i<total;++i) {
        u8 *item=CALL(0x6e4ac,u8 *(*)(u8 *,u32,u32,u32))(list,6,0,i);
        if (!item || !PTR(item,0x20) || !CALL(0x4e028,int (*)(u8 *,u8 *))(q,item))
            continue;
        u8 *track=PTR(item,0x20);
        u32 year=HALF(track,0x7a);  /* b69a4 maps mhit +34 */
        if (!year || year>9999)
            continue;
        last=find_album(rows,n,track,last);
        if (last && (!last->value || year<last->value))
            last->value=year;
    }
    UNLOCK(lock);
    for (u32 i=0;i<n;++i) {
        u32 year=rows[i].value,pos=rows[i].tie;
        u32 key=!year ? 65535 : ALBUM_ORDER==NEWEST ? 65535-year : year;
        rows[i]=(struct row){(key<<16)|pos,letters[pos],ids[pos]};
    }
    sort(rows,n);
    for (u32 i=0;i<n;++i) {
        ids[i]=rows[i].value;
        letters[i]=rows[i].tie;
    }
    FREE(rows);
    return 1;
}

/* 4bd28, after the original query unlock. Only Artist All orders songs by
 * the actual published album row. Unnamed albums follow the named ones.
 * A specific album continues through its native order and disc headings. */
int chrono_songs(u8 *q,u8 **index,u32 count)
{
    if (!artist_all(q) || count<2)
        return 1;
#ifdef R54
    if (!ORDER(q)) return 1;
#endif
    if (count>65535 || ALBUMS(q))
        return 0;
    u32 n=WORD(q,0xaa0);
    if (!n)
        return 1;
    if (n>65535 || !PTR(q,0xa9c))
        return 0;
    struct row *rows=ALLOC((n+count)*sizeof(*rows)),*last=0;
    if (!rows)
        return 0;
    struct row *songs=rows+n;
    u8 *lock=PTR(q,0xa70);
    LOCK(lock);
    map_albums(rows,(u32 *)PTR(q,0xa9c),n);
    for (u32 i=0;i<count;++i) {
        u8 *track=PTR(index[i],0x20);
        last=track ? find_album(rows,n,track,last) : 0;
        /* b696c/b697c import track and disc from mhit +2c/+5c. */
        u32 rank=last ? last->tie : n;
        u32 disc=last ? HALF(track,0x88) : 0;
        u32 number=last ? HALF(track,0x84) : 0;
        songs[i]=(struct row){(rank<<16)|disc,(number<<16)|i,(u32)index[i]};
    }
    UNLOCK(lock);
    sort(songs,count);
    for (u32 i=0;i<count;++i)
        index[i]=(u8 *)songs[i].value;
    FREE(rows);
    return 1;
}
