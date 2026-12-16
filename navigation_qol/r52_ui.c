/* Apple 4G 3.1.1 only. The UI task owns all state in this translation unit.
 * The MusicUI selector only reserves the explicitly listed negative values.
 * Playback, queue edits, ordering and timers are separate native services. */
#include "../clock_pomodoro/interval.h"
#define W(p,n) (*(u32 *)((u8 *)(p)+(n)))
#define H(p,n) (*(u16 *)((u8 *)(p)+(n)))
#define P(p,n) ((u8 *)W(p,n))
#define STR 0x53747220u
#define QUEUE 0x6216
#define FIND 0x621a
#define TITLE 0x3367
#define ICON 0x3368

#ifdef SEARCH_PIN
/* 0x6b1b8 dispatches by Main Menu option. Bit 24 is Alarm Backlight. */
u32 search_home_mask(void) {
    return 1u << 25;
}
#endif
#ifdef R54
u32 queue_home_mask(void) { return 1u << 26; }
u32 chrono_get(u8 *);
void queue_forget(void);
#endif

int otg_album(u8 *, int);
int queue_current(u8 *);
int queue_count(u8 *);
int queue_stats(u8 *, int *);
int queue_title(u8 *, int, u16 *);
void *queue_speaker(u8 *, u32);
int queue_command(u8 *, u32, u32, u32, u32, int *);
u32 queue_token(u8 *, u32, u32, u16 *);
int chrono_set(u8 *, int);
int sleep_arm(u8 *, int);
int sleep_available(u8 *, int);

static u8 *renderer(void) {
    return W(0x1041a218,0) ? FN(0x64a48,u8 *(*)(int))(0x2500) : 0;
}

static u8 *list(void) {
    u8 *r = renderer();
    return r ? P(r,0x24) : 0;
}

static int selected(void) {
    u8 *r = renderer();
    return r ? FN(0x76374,int (*)(u8 *))(r) : -1;
}

#ifdef R62
#include "r62_recent.h"
static struct recent_index recent;
u32 recent_home_mask(void) { return 1u << 29; }

static int recent_row(u8 *q,u32 row) {
    if (!q || row>=recent.count || !P(q,0xa9c) || W(q,0xaa0)!=recent.total) return -1;
    struct recent_album *a=recent.album+row;
    if (!a->row || a->row>recent.total || W(P(q,0xa9c),4*(a->row-1))!=a->id) return -1;
    return a->row;
}

static int in_recent(void) {
    u8 *l=list();
    return l && W(l,0)==0x29030 && H(l,0x1c)==RECENT_LIST;
}
#endif

static void reveal(u32 key, int row) {
    u8 *l = list();
    if (!l || H(l,0x1c)!=key || W(l,0)!=0x29030 || row<0 || (u32)row>=W(l,0xa0))
        return;
    FN(0xd10e8,void (*)(u8 *,int))(l,row);
    FN(0xbfdd4,void (*)(u8 *))(l);
}

static void copy(u16 *dst, const u16 *src, u32 count) {
    while (count--) *dst++ = *src++;
}

static char *text(u8 *ui, u16 *p) {
    if (!p || !*p || *p>255) return "";
    FN(0xcbda8,void (*)(u8 *,u16 *))(ui,p);
    return (char *)(ui+0x1520);
}

int enhanced_property(u8 *owner, u32 tag, u32 key, void **out) {
    if (tag==STR && (key==0x6142 || key==0x6144)) {
        State s;
        pomo_snapshot(&s,0);
        static const char *const focus[] = {"Focus 1 of 4","Focus 2 of 4","Focus 3 of 4","Focus 4 of 4"};
        const char *label;
        if (key==0x6142)
            label = s.phase==2 ? "Long Break" : s.phase ? "Break" : focus[s.round & 3];
        else
            label = s.running ? "Pause" : (s.remaining && s.remaining <
                    (s.phase==2 ? 900u : s.phase ? 300u : 1500u)) ? "Resume" : "Start";
        *out = (void *)label;
        return 1;
    }
    return FN(0x384618,int (*)(u8 *,u32,u32,void **))(owner,tag,key,out);
}

/* Present the one-shot stop on the same native row in Clock and Actions.
 * Retain Apple's serialized setting and PRID for ordinary minute choices. */
#ifdef R64
static int ending_label(void **out) {
    u32 mode=*(volatile u32 *)0x14534664;
    if (!mode || mode>3) return 0;
    *out=mode==1 ? "Track" : mode==3 ? "Disc" : "Album";
    return 1;
}
#endif

int timer_property(u8 *owner, u32 tag, u32 key, void **out) {
    if (key==0x27d9 && tag==STR) {
#ifdef R64
        if (ending_label(out)) return 1;
#else
        u32 mode=*(volatile u32 *)0x14534664;
        if (mode==1 || mode==2) {
            *out=mode==1 ? "Track" : "Album";
            return 1;
        }
#endif
    }
    return FN(0x732d0,int (*)(u8 *,u32,u32,void **))(owner,tag,key,out);
}

struct position { u32 id; int row, top; };
#ifdef R55
struct shortcut {
    struct shortcut *previous;
#else
static struct {
#endif
    u32 db, playlist, sort, track;
    int active, album;
    u8 reverse, flags[2];
    u16 name[256], filters[5*256];
    u32 selection[6], counts[5];
    struct position pos[2];
#ifdef R55
};
/* The first shortcut uses the original static storage. Only nested branches
 * need an allocation. A pending branch must not replace the parent's title
 * or query state while popping Actions reactivates the parent. */
static struct shortcut base, *live, *draft;
#define saved (*(live ? live : &base))

static void discard(struct shortcut *frame) {
    if (frame && frame!=&base) FN(0x9b6fc,void (*)(void *))(frame);
}

static void leave_branch(void) {
    struct shortcut *frame=live;
    if (frame) {
        live=frame->previous;
        discard(frame);
    }
}
#else
} saved;
#endif

static struct {
    int kind, row, landing;
#ifdef R54
    int search;
#endif
#ifdef R55
    int ordered;
    u32 db, index, wrapper, entry;
#endif
    u32 token, source;
    u16 name[256];
} target;

static u8 *song(u8 *q, u32 row) {
    u8 **items = (u8 **)P(q,0xaac);
    return items && row<W(q,0xab0) && items[row] ? P(items[row],0x20) : 0;
}

static u8 *current_track(u8 *q) {
    u8 *audio = P(q,0) ? P(P(q,0),4) : 0;
    u8 *entry = audio ? P(audio,0x2a8) : 0;
    return entry && W(entry,0)==W(q,0x44) ? P(entry,0x20) : 0;
}

static int library_name(u8 *q, u32 table, u32 id, u16 *out) {
    *out=0;
    if (!id || !P(q,0xa70)) return 0;
    int rc=FN(0x76c90,int (*)(u8 *,u32,u16 *))(P(q,0xa70)+table,id,out);
#ifdef R58
    if (rc) *out=0;
#else
    (void)rc;
#endif
    return *out && *out<=255;
}

static u32 source_id(u8 *q,int kind,u32 row) {
    if (kind==0) return (u32)song(q,row);
    if (kind==1 && row==0) return 0xffffffff;
    u32 at = kind==1 ? 0xa9c : 0xa7c;
    u32 i = kind==1 ? row-1 : row+1;
    if (!P(q,at) || i>=W(q,at+4)) return 0;
    return W(P(q,at),4*i);
}

/* The display tree retains the Songs and Albums widgets when Now Playing
 * covers them. Resolve them again on return, retaining no widget pointer. */
static u8 *find_list(u8 *view, u32 key, u32 depth) {
    if (!view || !depth) return 0;
    if (W(view,0)==0x29030 && H(view,0x1c)==key) return view;
    u32 n=W(view,0x6c);
    u8 **children=(u8 **)P(view,0x70);
    if (!children || n>256) return 0;
    for (u32 i=0;i<n;i++) {
        u8 *child=find_list(children[i],key,depth-1);
        if (child) return child;
    }
    return 0;
}

static void positions(int returning) {
    u8 *r=renderer();
    for (u32 i=0;i<2;i++) {
        struct position *p=&saved.pos[i];
        if (!returning) p->id=0;
        u8 *l=r ? find_list(P(r,0x18),0x3301+i,6) : 0;
        if (!l || !P(l,0x10) || !P(l,0x90) || W(l,0x9c) || !W(l,0xa0)) continue;
        if (returning) {
            if (p->id!=(u32)l || p->row<0 || (u32)p->row>=W(l,0xa0)) continue;
            FN(0xd10e8,void (*)(u8 *,int))(l,p->row);
            /* ab52c reveals only the bottom row. An upward correction
             * requires the whole saved page, bounded by the new extent. */
            u8 *parent=P(l,0x10), *row=P(l,0x90);
            int h=W(row,0x60)-W(row,0x58);
            int height=W(parent,0x60)-W(parent,0x58);
            if (h>0 && h<=128 && height>=h && height<=128 && W(l,0xa0)<=65791) {
                int first=(int)W(l,0x58);
                int top=first+p->top*h, max=first+h*W(l,0xa0)-height;
                if (top>max) top=max;
                if (top<first) top=first;
                int rect[4]={top,W(parent,0x5c),top+height,W(parent,0x64)};
                u32 vt=W(parent,0);
                FN(vt+W(vt,0xfc),void (*)(u8 *,int *))(parent,rect);
            }
            FN(0x9107c,void (*)(u8 *))(l);
        } else {
            int delta=W(P(l,0x10),0x58)-W(l,0x58);
            int h=W(P(l,0x90),0x60)-W(P(l,0x90),0x58);
            if (h<1 || delta<0) continue;
            p->id=(u32)l;
            p->row=FN(0x96fc4,int (*)(u8 *))(l);
            p->top=FN(0x348,int (*)(int,int))(h,delta);
        }
    }
}

static int same_source(u8 *q,int kind) {
    return target.kind==kind && target.source && source_id(q,kind,target.row)==target.source;
}

/* Snapshot only value metadata and opaque identities. Never restore a
 * borrowed index pointer. Hold Menu can unwind several leave callbacks. */
#ifdef R55
#ifdef R58
static int search_destination(u8 *,struct shortcut *);
#endif
static int capture(u8 *ui, u8 *q, int album, int from_row, struct shortcut *dest) {
#ifdef R58
    if (from_row==2) return search_destination(q,dest);
#endif
#define destination (*dest)
#else
static int prepare(u8 *ui, u8 *q, int album, int from_row) {
    if (saved.active || !P(q,0xa7c) || !W(q,0xa80)) return 0;
#define destination saved
#endif
    destination.album=album;
    if (from_row) {
        if (!same_source(q,0)) return 0;
        u8 *track = song(q,target.row);
        destination.track=(u32)track;
        if (!track || !library_name(q,album ? 0x134 : 0xdc,
                                    W(track,album ? 0x30 : 0x28),destination.name)) return 0;
    } else {
        u16 *name = (u16 *)(ui+(album ? 0x628 : 0x428));
        if (!W(q,0x44) || !H(ui,0x28) || !*name || *name>255) return 0;
        copy(destination.name,name,*name+1);
        destination.track=(u32)current_track(q);
    }
    return 1;
}
#undef destination

#ifdef R55
static int prepare(u8 *ui, u8 *q, int album, int from_row) {
    discard(draft);
    draft=0;
    if (!P(q,0xa7c) || W(q,0x40)>=W(q,0xa80)) return 0;
    struct shortcut *next=live ?
        FN(0x9b8e0,void *(*)(u32))(sizeof(*next)) : &base;
    if (!next) return 0;
    if (!capture(ui,q,album,from_row,next)) {
        discard(next);
        return 0;
    }
    next->previous=live;
    next->active=0;
    draft=next;
    return 1;
}
#endif

static void invalidate(u8 *ui) {
    for (u32 i=0;i<5;i++) W(ui,0x1500+4*i)=~0u;
    for (u32 i=0;i<6;i++) W(ui,0x1824+4*i)=~0u;
}

static int enter(u8 *ui,u8 *q) {
    u32 pl = W(q,0x40);
    if (saved.active || !P(q,0xa7c) || pl>=W(q,0xa80) || !saved.name[0]) return 0;
    saved.db=W(q,0xa70);
    saved.playlist=W(P(q,0xa7c),pl*4);
    saved.sort=W(q,0xa74);
    saved.reverse=q[0xa78];
    saved.flags[0]=ui[0x18a4];
    saved.flags[1]=ui[0x18a5];
    positions(0);
    copy(saved.filters,(u16 *)(q+0x70),1280);
    for (u32 i=0;i<6;i++) saved.selection[i]=W(ui,0x1824+i*4);
    for (u32 i=0;i<5;i++) saved.counts[i]=W(ui,0x1500+i*4);
#ifdef R58
    if (saved.album==2) {
        /* Playlist row zero means slot one. Match script 2056. */
        if (!FN(0xc66b8,int (*)(u8 *,u32))(ui,saved.track)) return 0;
        saved.active=1;
        FN(0xe2dac,void (*)(u8 *,int))(ui,5);
        return 1;
    }
#endif
    if (FN(0xc6724,int (*)(u8 *,int))(q,0)) return 0;
    saved.active=1;
    FN(0xe2dac,void (*)(u8 *,int))(ui,3);
    copy((u16 *)(q+(saved.album ? 0x670 : 0x270)),saved.name,saved.name[0]+1);
    invalidate(ui);
    ui[0x18a4]=0;
    ui[0x18a5]=saved.album ? 9 : 5;
    return 1;
}

#ifdef R55
static int open_branch(u8 *ui,u8 *q) {
    struct shortcut *next=draft;
    draft=0;
    if (!next || next->previous!=live) {
        discard(next);
        return 0;
    }
    live=next;
    if (enter(ui,q)) return 1;
    leave_branch();
    return 0;
}
#endif

static void restore(u8 *ui,u8 *q) {
    if (!saved.active) return;
    saved.active=0;
    if (saved.db!=W(q,0xa70) || !P(q,0xa7c)) return;
    u32 i=0,n=W(q,0xa80);
    while (i<n && W(P(q,0xa7c),4*i)!=saved.playlist) ++i;
    if (FN(0xc6724,int (*)(u8 *,int))(q,i<n ? i : 0)) return;
    invalidate(ui);
    if (i==n) return;
    copy((u16 *)(q+0x70),saved.filters,1280);
    W(q,0xa74)=saved.sort;
    q[0xa78]=saved.reverse;
    ui[0x18a4]=saved.flags[0];
    ui[0x18a5]=saved.flags[1];
    for (u32 j=0;j<6;j++) W(ui,0x1824+j*4)=saved.selection[j];
    if (i) W(ui,0x1824)=i-1;
    /* Native constructors normally populate the indexes before pushing a
     * screen. Back reactivates it without re-running the constructor. */
    static const u32 refresh[]={0xe2d40,0xe033c,0xe0c28,0xe0498,0xe1808};
    for (int j=4;j>=0;j--)
        if (saved.counts[j] && saved.counts[j]!=~0u)
            FN(refresh[j],void (*)(u8 *))(ui);
    positions(1);
}

int album_landing(u8 *q, u32 track) {
    u32 n=W(q,0xab0);
    if (!track || !n || n>65535 || !P(q,0xaac)) return -1;
    for (u32 row=0;row<n;row++) {
        if ((u32)song(q,row)!=track) continue;
        u32 *footer=(u32 *)P(q,0xaac)+n;
        u32 visual=row;
        if (H(q,0x670) && footer[0]==0x44495343 && footer[1]<=256)
            for (u32 i=0;i<footer[1] && footer[i+2]<=row;i++) ++visual;
        return (int)visual;
    }
    return -1;
}

/* Search in native index order. Bound per-step work even on a very
 * large disk. "More" continues the same query from the next storage row. */
#ifdef R56
#define LIMIT 512
#define BATCH 128
#define PREVIEW 5
#else
#define LIMIT 48
#define BATCH 512
#endif
static struct {
    u32 index, size, next, length, count, start, db;
    unsigned char prefix[32];
    u16 results[LIMIT];
    int playing;
#ifdef R56
    u16 key, resume;
    u32 masks[128];
#endif
#ifdef R54
    int browsing;
    u16 artist[256];
#endif
} find;
#ifdef R56
static const char keys[]="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
#else
static const char keys[]="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ";
#endif
static char status[48];
#ifdef R57
static char *result(u8 *ui,u32 row);
#endif
#ifdef R58
#include "r58_library.h"
#endif

static void publish_rows(u8 *ui, u32 key) {
    FN(0x39b2c,void (*)(u8 *,u32,u32))(ui,0x564d6178,key);
    u8 *l=list();
    if (l && H(l,0x1c)==key)
        FN(0x9107c,void (*)(u8 *))(l);
}

#ifndef R60
static char *number(char *p,u32 n) {
    static const u32 powers[]={10000,1000,100,10,1};
    char *first=p;
    for (u32 i=0;i<5;i++) {
        u32 v=powers[i];
        int digit=0;
        while (n>=v && digit<9) {n-=v; ++digit;}
        if (digit || v==1 || p!=first) *p++='0'+digit;
    }
    return p;
}

#endif

static int valid_index(u8 *q) {
#ifdef R58
    return catalog_valid(q);
#else
#ifdef R54
    if (!q || !find.db || !find.size || find.size>65535 || W(q,0x40)) return 0;
#endif
    return find.index && find.db==W(q,0xa70) && find.index==W(q,0xaac) &&
           find.size==W(q,0xab0);
#endif
}

#ifndef R56
static void matches_page(u8 *q,u32 start) {
    find.start=start;
    find.count=0;
    find.next=find.size;
    if (!find.length || !valid_index(q)) return;
    u16 name[256];
    u32 end=start+BATCH;
    if (end>find.size) end=find.size;
    for (u32 i=start;i<end;i++) {
        find.next=i+1;
        u8 *track=song(q,i);
        if (!track || !library_name(q,0xb0,W(track,0x24),name)) continue;
        for (u32 j=1;j+find.length<=name[0]+1u;j++) {
            u32 k=0;
            while (k<find.length) {
                u32 c=name[j+k];
                if (c>='a' && c<='z') c-=32;
                if (c!=find.prefix[k]) break;
                ++k;
            }
            if (k==find.length) {
                find.results[find.count++]=(u16)i;
                break;
            }
        }
        if (find.count==LIMIT) break;
    }
}
#endif

static u32 extra(void) { return find.next<find.size || (find.length && !find.count); }

#ifdef R54
#ifdef R56
#include "r56_search.h"
#else
/* The keyboard has a single Results row. The separate result list uses
 * exactly the same backing Songs index and page as the keyboard summary. */
static u32 search_rows(u8 *q) {
    if (!valid_index(q)) return 1;
    if (find.browsing) return find.count+extra();
    if (find.length==sizeof(find.prefix)-1) return 2;
    return (sizeof(keys)-1) + !!find.length;
}

static int pick(u8 *q,u32 row) {
    find.playing=-1;
    if (!valid_index(q) || row>=search_rows(q)) return 0;
    if (find.browsing) {
        if (row<find.count) {
            find.playing=find.results[row];
            return 0;
        }
        if (find.next>=find.size) return 0;
        matches_page(q,find.next);
        return 1;
    }
    if (find.length && !row) {
        if (!find.count && find.next>=find.size) return 0;
        find.browsing=1;
        if (!find.count) matches_page(q,find.next);
        return 1;
    }
    if (find.length==sizeof(find.prefix)-1) return 0;
    find.prefix[find.length]=keys[row-!!find.length];
    find.prefix[++find.length]=0;
    matches_page(q,0);
    return 1;
}
#endif

static char *result(u8 *ui,u32 row) {
    u8 *q=P(ui,0x1c);
    if (!valid_index(q)) return q && !W(q,0xab0) ? "No Songs" : "Unavailable";
#ifdef R58
    /* The catalog was just validated. Don't walk it twice per label. */
    if (row >= (find.browsing ? find.count+extra() : 1+PREVIEW)) return "";
#else
    if (row>=search_rows(q)) return "";
#endif
#ifdef R56
    if (!find.browsing) {
        if (!row) return "";
#ifdef R57
        if (!find.length || (row>find.count && row>1)) return "";
#else
        if (!find.length) return "Hold Center for results";
#endif
        if (find.length==sizeof(find.prefix)-1 && !find.count && !pending()) return "31 Character Limit";
        --row;
    }
    if (row==find.count)
        return pending() ? "Searching..." : find.next<find.size ? "More..." :
               find.start ? "No More Matches" : "No Matches";
    {
#else
    if (find.browsing) {
        if (row==find.count)
            return find.next<find.size ? "More..." : "No More Matches";
#endif
#ifdef R58
        if (catalog.kind[row]<=MIX) {
            u16 name[256];
            return group_name(q,catalog.kind[row],find.results[row],name) ? text(ui,name) : "Unavailable";
        }
#endif
        u8 *track=song(q,find.results[row]);
        u16 name[256];
        if (!track || !library_name(q,0xb0,W(track,0x24),name)) return "Unavailable";
        /* A title can recur across pages. Append the artist at display
         * time instead of scanning other pages to identify duplicates. */
        if (library_name(q,0xdc,W(track,0x28),find.artist)) {
            u32 a=find.artist[0], n=name[0];
            if (a>120) a=120;
            if (n+a>252) n=252-a;
            if ((name[n]&0xfc00)==0xd800) --n;
            if ((find.artist[a]&0xfc00)==0xd800) --a;
            name[++n]=' '; name[++n]='-'; name[++n]=' ';
            copy(name+n+1,find.artist+1,a);
            name[0]=n+a;
        }
        return text(ui,name);
    }
#ifndef R56
    if (find.length && !row) {
        if (!find.count) return find.next<find.size ? "More..." : "No Matches";
        const char *label="Results (";
        char *p=status;
        while (*label) *p++=*label++;
        p=number(p,find.count);
        if (find.next<find.size) *p++='+';
        *p++=')'; *p=0;
        return status;
    }
    if (find.length==sizeof(find.prefix)-1) return "31 Character Limit";
    char key=keys[row-!!find.length];
    if (key==' ') return "Space";
    status[0]=key; status[1]=0;
    return status;
#endif
}
#else
static int pick(u8 *q, u32 r) {
    find.playing=-1;
    if (!valid_index(q)) return 0;
    if (r<find.count) {
        find.playing=find.results[r];
        return 0;
    }
    if (r==find.count && find.next<find.size) {
        matches_page(q,find.next);
        return 1;
    }
    r-=find.count+extra();
    if (r>=sizeof(keys)-1 || find.length==sizeof(find.prefix)-1) return 0;
    find.prefix[find.length++]=keys[r];
    find.prefix[find.length]=0;
    matches_page(q,0);
    return 1;
}

static char *result(u8 *ui,u32 r) {
    u8 *q=P(ui,0x1c);
    if (!q || !valid_index(q)) return "";
    if (r<find.count)
        return FN(0x6f648,char *(*)(u8 *,u32,u32,u32))(ui,STR,TITLE,find.results[r]);
    if (r==find.count && extra()) return find.next<find.size ? "More..." : "No Matches";
    r-=find.count+extra();
    if (r>=sizeof(keys)-1) return "";
    if (keys[r]==' ') return "Space";
    status[0]=keys[r]; status[1]=0;
    return status;
}
#endif

static char *caption(u8 *ui, u32 key) {
    if (key==0x6230) return text(ui,saved.name);
    if (key==0x6231) return target.name[0] ? text(ui,target.name) : "Actions";
    if (key==0x6233) {
#ifdef R56
        /* Preserve the insertion end, including a just-entered space, in
         * the narrow title bar. Never change the actual search string. */
        if (find.length && (find.length>10 || find.prefix[find.length-1]==' ')) {
            char *p=status;
            u32 i=0;
            if (find.length>10) {
                i=find.length-8;
                *p++='.'; *p++='.'; *p++='.';
            }
            for (;i<find.length;i++) *p++=find.prefix[i];
            if (p[-1]==' ') p[-1]='_';
            *p=0;
            return status;
        }
#endif
        return find.length ? (char *)find.prefix : "Search";
    }
#ifdef R54
    if (key==0x6234) {
        u32 mode=chrono_get(P(ui,0x1c));
        return mode==1 ? "Oldest First" : mode==2 ? "Newest First" : "Title";
    }
#endif
#ifdef R60
    return "Playing Next";
#else
    int minutes=0, n=queue_stats(ui,&minutes);
#ifdef R56
    if (n<=0 || minutes<0) return "Playing Next";
#else
    if (n<=0 || minutes<0) return "Playing Queue";
#endif
    char *p=status;
    *p++='+';
    p=number(p,n);
    *p++=' '; *p++='/'; *p++=' ';
    p=number(p,minutes>99999 ? 99999 : minutes);
    *p++=' '; *p++='m'; *p++='i'; *p++='n'; *p=0;
    return status;
#endif
}

#ifdef R62
/* Keep ordinary model reads out of the caption and editor stack frames. */
static __attribute__((noinline)) int extended_music(u8 *ui,u32 tag,u32 key,void **out);
int music_property(u8 *ui,u32 tag,u32 key,void **out) {
    if ((key>>8)==0x62 || key==0x3366) return extended_music(ui,tag,key,out);
    return FN(0x7492c,int (*)(u8 *,u32,u32,void **))(ui,tag,key,out);
}
static int extended_music(u8 *ui,u32 tag,u32 key,void **out) {
#else
int music_property(u8 *ui,u32 tag,u32 key,void **out) {
#endif
#ifdef R62
    if (key==RECENT_LIST && (tag==0x564d6178 || tag==0x564d696e)) {
        *out=(void *)(tag==0x564d6178 ? recent.count : 0);
        return 1;
    }
#endif
#ifdef R61
    /* The status bar binds Str 3366. Keep the numeric minute setting Off. */
    if (tag==STR && key==0x3366) {
#ifdef R64
        if (ending_label(out)) return 1;
#else
        u32 mode=*(volatile u32 *)0x14534664;
        if (mode==1 || mode==2) {
#ifdef R63
            *out=mode==1 ? "Track" : "Album";
#else
            *out=mode==1 ? "Trk" : "Alb";
#endif
            return 1;
        }
#endif
    }
#endif
#ifdef R54
    if (tag==STR && key==0x6234) {
        *out=caption(ui,key);
        return 1;
    }
#endif
    if (tag==STR && key>=0x6230 && key<=0x6233) {
        *out=caption(ui,key);
        return 1;
    }
    if ((key==QUEUE || key==FIND) && (tag==0x564d6178 || tag==0x564d696e)) {
#ifdef R54
        int n=key==QUEUE ? queue_count(ui) : (int)search_rows(P(ui,0x1c));
        if (key==QUEUE && n<=0) n=1;
#else
        int n=key==QUEUE ? queue_count(ui) : (int)(find.count+extra()+sizeof(keys)-1);
#endif
        *out=(void *)(tag==0x564d6178 && n>0 ? n : 0);
        return 1;
    }
    return FN(0x7492c,int (*)(u8 *,u32,u32,void **))(ui,tag,key,out);
}

#ifdef R62
static __attribute__((noinline)) int extended_row(u8 *model,u32 tag,u32 key,void **out);
int row_property(u8 *model,u32 tag,u32 key,void **out) {
    if (key-TITLE<=0x336a-TITLE) {
        u8 *l=P(model,0x1c);
        /* Upper byte of the list ID. Only the added 62xx views
         * need the large scratch buffers in extended_row. */
        if (l && l[0x1d]==0x62) return extended_row(model,tag,key,out);
    }
    return FN(0x38e698,int (*)(u8 *,u32,u32,void **))(model,tag,key,out);
}
static int extended_row(u8 *model,u32 tag,u32 key,void **out) {
#else
int row_property(u8 *model,u32 tag,u32 key,void **out) {
#endif
#ifdef R62
    if (key==0x336a && tag==STR && P(model,0x1c) && H(P(model,0x1c),0x1c)==RECENT_LIST) {
        u8 *ui=P(model,0x18), *q=ui ? P(ui,0x1c) : 0;
        u32 row=W(model,0x14);
        u16 name[256];
        *out=recent_row(q,row)>0 && library_name(q,0x134,recent.album[row].id,name)
            ? text(ui,name) : "";
        return 1;
    }
#endif
    if (key==TITLE || key==ICON) {
        u8 *l=P(model,0x1c), *ui=P(model,0x18);
        u32 id=l ? H(l,0x1c) : 0;
        if (ui && (id==QUEUE || id==FIND)) {
            int row=W(model,0x14);
            *out=0;
#ifdef R59
            if (key==ICON && tag==0x424d6170 && id==QUEUE)
                *out=queue_speaker(ui,row);
#endif
#ifdef R58
            if (key==ICON && tag==0x424d6170 && id==FIND && find.browsing &&
                (u32)row<find.count && catalog.kind[row]<TRACK && catalog_valid(P(ui,0x1c)))
                *out=(void *)&badges[catalog.kind[row]];
#endif
            if (key==TITLE) {
                u16 name[256];
                if (id==FIND) *out=result(ui,row);
#ifdef R54
                else if (queue_title(ui,row,name)) *out=text(ui,name);
                else *out=queue_count(ui)<=0 ? "Queue Empty" : "Untitled";
#else
                else *out=queue_title(ui,row,name) ? text(ui,name) : "";
#endif
            }
            return 1;
        }
    }
    return FN(0x38e698,int (*)(u8 *,u32,u32,void **))(model,tag,key,out);
}

#ifdef R55
/* Artist All is the only Songs index reordered after Apple's traversal.
 * 0xb1d54 would append the Nth native match, which can be a different song. */
static int artist_ordered(u8 *q) {
    return !W(q,0x40) && !q[0xab4] && !q[0xab5] && H(q,0x270) &&
           H(q,0x270)<=255 && !H(q,0x670) && chrono_get(q);
}

static int add_ordered(u8 *ui,u8 *q) {
    u8 *lock=P(q,0xa70);
    if (!lock || (u32)lock!=target.db || !FN(0x756a8,int (*)(u8 *))(ui)) return 0;
    FN(0x98b48,void (*)(u8 *))(lock);
    int ok=0;
    if (P(ui,0x1c)==q && P(q,0xa70)==lock && P(q,0) && artist_ordered(q) &&
        P(q,0xa7c) && W(q,0xa80) && W(q,0xaac)==target.index && same_source(q,0)) {
        u8 *src=P(P(q,0xa7c),0), *dst=P(q,0x48);
        u8 *item=P(P(q,0xaac),4*target.row);
        /* Same limit and append as b1cd4 and 472f0. Read the live
         * wrapper, never a stored address, and dirty only on success. */
        if (src && dst && src!=dst && P(src,0xc)==lock && P(dst,0xc)==lock &&
            FN(0xaa4f4,int (*)(u8 *))(dst) && P(dst,0x24) &&
            H(P(dst,0x24),0x2e)<1000 && (u32)item==target.wrapper &&
            P(item,0)==src && target.entry && W(item,0x10)==target.entry &&
            !(item[0x1d]&1) &&
            FN(0x47ea4,u8 *(*)(u8 *,u8 *,int,int))(item,dst,0,0)) {
            P(q,0)[0xb46]=1;
            ok=1;
        }
    }
    FN(0xdfa74,void (*)(u8 *))(lock);
    if (ok) FN(0xe0de4,void (*)(u8 *))(ui);
    return ok;
}
#endif

static int stage(u8 *ui,u8 *q,int kind) {
    int row=selected();
#ifdef R62
    if (kind==1 && in_recent()) row=recent_row(q,row);
#endif
    if (row<0) return 0;
#ifdef R54
    target.search=kind==4;
    if (target.search) {
        if (!find.browsing || !valid_index(q) || (u32)row>=find.count) return 0;
#ifdef R58
        if (catalog.kind[row]<=MIX) return 0;
#endif
        row=find.results[row];
        kind=0;
    }
#endif
    target.kind=kind;
    target.row=row;
    *target.name=0;
    target.token=queue_token(ui,kind,row,target.name);
    target.source=kind==3 ? target.token : source_id(q,kind,row);
    if (!target.source) return 0;
#ifdef R55
    target.ordered=kind==0 && !target.search && artist_ordered(q);
    if (target.ordered) {
        u8 *item=P(P(q,0xaac),4*row);
        target.db=W(q,0xa70);
        target.index=W(q,0xaac);
        target.wrapper=(u32)item;
        target.entry=W(item,0x10);
    }
#endif
    if (kind==0)
        library_name(q,0xb0,W(song(q,row),0x24),target.name);
    if (kind==1 && row)
        library_name(q,0x134,target.source,target.name);
    return 1;
}

int enhanced_album(u8 *ui, int op) {
    if (op>=-7) return otg_album(ui,op);
    u8 *q=ui ? P(ui,0x1c) : 0;
    if (!q) return 0;
    int n=-op;
#ifdef R54
    /* The context menu can outlive a rebuilt Search index, even when the
     * same track happens to be at the same row in the replacement. */
    if (target.search && (n==15 || n==16 || n==27 || n==28 || n==59) &&
        (!valid_index(q) || !same_source(q,0))) return 0;
#endif
    switch (n) {
    case 10: case 11: case 15: case 16:
        return prepare(ui,q,n==10 || n==15,n>=15);
#ifdef R55
    case 12: return open_branch(ui,q);
#else
    case 12: return enter(ui,q);
#endif
    case 13:
        if (saved.active && saved.album)
            reveal(0x3301,album_landing(q,saved.track));
        return 1;
    case 14:
        restore(ui,q);
#ifdef R55
        leave_branch();
#endif
        return 1;
    case 20: case 21: case 22: return stage(ui,q,n-20);
    case 23:
        if (target.kind==1 && (!H(q,0x270) || H(q,0x670) || W(q,0x40) ||
                              q[0xab4] || q[0xab5])) return 0x6208;
        return 0x6200+target.kind*4;
    case 24: case 25: case 26:
#ifdef R62
        if (n==25 && in_recent()) return same_source(q,1) && recent_row(q,selected())==target.row;
#endif
        return same_source(q,n-24) && selected()==target.row;
#ifdef R62
    case 75: return recent_build(q,&recent);
    case 76: return in_recent() ? recent_row(q,selected()) : -1;
    case 77: return in_recent();
    case 78: {
        /* This retained Albums widget can predate the first snapshot.
         * Use Apple's VMax setter, which also updates layout and bounds.
         * Preserve the current row on return from Songs. */
        u8 *l=list();
        if (!l || W(l,0)!=0x29030 || H(l,0x1c)!=RECENT_LIST || !P(l,0x90)) return 0;
        if (W(l,0xa0)!=recent.count)
            FN(0xcb30c,void (*)(u8 *,u32))(l,recent.count);
        if (recent.count && (u32)selected()>=recent.count) reveal(RECENT_LIST,0);
        FN(0x9107c,void (*)(u8 *))(l);
        return 1;
    }
#endif
    case 27: case 28: case 44: case 45: case 46:
        return queue_command(ui,target.kind,target.row,n<=28 ? n-26 : n-41,
                             target.token,&target.landing);
    case 30: case 31: case 32: return chrono_set(ui,n-30);
#ifdef R54
    case 34: case 35: {
        u8 *menu=list();
        if (!menu || H(menu,0x1c)!=(n==34 ? 0x6212 : 0x621e)) return 0;
        FN(0xc60ac,void (*)(u8 *,int))(menu,n==34 ? chrono_get(q) : 0);
        return 1;
    }
    case 48:
#endif
    case 40:
#if defined(R54) && !defined(R60)
        queue_forget();
#endif
        target.landing=queue_current(ui);
        return target.landing>=0;
    case 41: {
        int size=queue_count(ui);
        reveal(QUEUE,target.landing<size ? target.landing : size-1);
        return 1;
    }
    case 42: return queue_command(ui,3,selected(),0,0,0);
    case 43: return stage(ui,q,3);
    case 47: publish_rows(ui,QUEUE); return 1;
    case 50:
#ifdef R58
        catalog.return_to=0;
#endif
#ifdef R56
        find.key=find.resume=0;
        for (u32 i=0;i<128;i++) find.masks[i]=0;
#endif
#ifdef R54
        find.browsing=0;
        find.index=find.size=find.next=find.count=0;
#endif
        find.length=find.start=find.prefix[0]=0;
        find.db=W(q,0xa70);
        /* fall through */
    case 56:
        /* Only rebind on Search activation. A browse shortcut can rebuild
         * the Songs index while Now Playing covers the search results. */
        find.playing=-1;
        if (find.db!=W(q,0xa70) || W(q,0x40)) return 0;
        if (n==56 && valid_index(q)) return 1;
#ifdef R58
        bind_catalog(q);
#else
        find.index=W(q,0xaac);
        find.size=W(q,0xab0);
#endif
        matches_page(q,find.start<find.size ? find.start : 0);
        return 1;
#ifdef R56
    case 51: return pick(q);
#else
    case 51: return pick(q,selected());
#endif
    case 52:
#ifdef R58
        if ((u32)find.playing>=find.count || catalog.kind[find.playing]<=MIX) return 0;
        return valid_index(q) &&
            FN(0xc6b54,int (*)(u8 *,int,int))(ui,find.results[find.playing],0);
    case 72:
        if (!find.browsing || (u32)find.playing>=find.count ||
            catalog.kind[find.playing]>MIX || !valid_index(q)) return 0;
        if (!prepare(ui,q,0,2) || !open_branch(ui,q)) return 0;
        catalog.return_to=find.playing+1;
        find.index=0;
        return 1;
    case 73: return live && saved.album==0;
    case 74: return live && saved.album==2 && W(q,0x40)<W(q,0xa80) &&
        P(q,0xa7c) && W(P(q,0xa7c),4*W(q,0x40))==W(q,0x48);
#else
        return find.playing>=0 && valid_index(q) &&
            FN(0xc6b54,int (*)(u8 *,int,int))(ui,find.playing,0);
#endif
    case 53:
#ifdef R58
        catalog.return_to=0;
#endif
#ifdef R54
        find.playing=-1;
        if (find.browsing) {
            find.browsing=0;
            if (find.start) matches_page(q,0);
            return 1;
        }
#ifdef R56
        return 0;
#endif
#endif
        if (!find.length) return 0;
        find.prefix[--find.length]=0;
        matches_page(q,0);
        return 1;
#ifdef R56
    case 54:
        reveal(FIND,find.resume);
        find.resume=0;
        return 1;
    case 55:
#ifdef R57
    case 71: /* After show(), the widget may still carry its pre-index extent. */
        publish_rows(ui,FIND);
#ifdef R58
        restore_search_row();
#endif
#else
        publish_rows(ui,FIND); /* fall through */
    case 71:
#endif
        schedule_search(list(),q); return 1;
    case 67: case 68: return edit_key(q,n==67 ? 0 : ' ');
    case 69: return finish_typing(q);
    case 70: return find.browsing;
#else
    case 54: reveal(FIND,0); return 1;
    case 55: publish_rows(ui,FIND); return 1;
#endif
#ifdef R54
    case 57: return stage(ui,q,4);
    case 58:
#ifdef R55
        if (target.ordered) return 1;
#endif
        return target.search;
    case 59:
#ifdef R55
        if (target.ordered) return add_ordered(ui,q);
#endif
        return target.search &&
            FN(0x756a8,int (*)(u8 *))(ui) &&
            FN(0xb200c,int (*)(u8 *,int))(ui,target.row);
#endif
    case 61: case 62: return sleep_arm(ui,n-60);
    case 63: case 64: return sleep_available(ui,n-62);
    case 65: case 66: return *(volatile u32 *)0x14534664==(u32)(n-64);
#ifdef R64
    case 79: return sleep_arm(ui,3);
    case 80: return sleep_available(ui,3);
    case 81: return *(volatile u32 *)0x14534664==3;
#endif
    default: return 0;
    }
}
