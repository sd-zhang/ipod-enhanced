/* 4G live title search. r56 overlays the first row, r57 paints a dedicated
 * editor. Done changes focus on the same list without pushing history. */
#ifdef R58
enum { KEY_BACK=sizeof(keys)-1, KEY_CLEAR, KEY_DONE, KEY_COUNT };
#elif defined(R57)
#define KEY_CLEAR 36
#define KEY_DONE 37
#define KEY_COUNT 38
#else
#define KEY_COUNT ((int)sizeof(keys))  /* NUL slot is Done */
#endif

/* As soon as the five visible titles are available, stop reading the
 * library. Done resumes the same page at the first unexamined row. */
static u32 match_limit(void) {
    return find.browsing ? LIMIT : PREVIEW;
}

static int pending(void) {
    return find.length && find.count<match_limit() && find.next<find.size;
}

/* Shift-And fits the 31-character query in a single ARM word. Work per
 * title is linear even for repeated letters. Reset at a non-ASCII unit
 * instead of joining two unrelated pieces of a title. */
static void scan_titles(u8 *q) {
    if (!pending() || !valid_index(q)) return;
#ifdef R58
    scan_library(q,match_limit(),0);
#else
    u32 end=find.next+BATCH, limit=match_limit();
    if (end>find.size) end=find.size;
    u32 hit=1u<<(find.length-1);
    u16 name[256];
    while (find.next<end && find.count<limit) {
        u32 row=find.next++;
        u8 *track=song(q,row);
        if (!track || !library_name(q,0xb0,W(track,0x24),name) || name[0]<find.length)
            continue;
        u32 state=0;
        for (u32 j=1;j<=name[0];j++) {
            u32 c=name[j];
            state=c<128 ? ((state<<1)|1u)&find.masks[c] : 0;
            if (state&hit) {
                find.results[find.count++]=(u16)row;
                break;
            }
        }
    }
#endif
}

static void matches_page(u8 *q,u32 start) {
    find.start=find.next=start;
    find.count=0;
    scan_titles(q);
}

static u32 search_rows(u8 *q) {
#ifdef R57
    /* Reserve six 18px rows even when the factory runs before MusicUI
     * has bound Songs. The editor owns the full viewport until Done. */
    if (!find.browsing) return 1+PREVIEW;
#endif
    if (!valid_index(q)) return 1;
    if (find.browsing) return find.count+extra();
    return 1+(!find.count ? 1 : find.count>PREVIEW ? PREVIEW : find.count);
}

static int edit_key(u8 *q,char c) {
    find.playing=-1;
    if (find.browsing || !valid_index(q)) return 0;
    u32 key, start=0;
    if (c) {
        if (find.length>=sizeof(find.prefix)-1) return 0;
#ifdef R57
        if (c==' ' && (!find.length || find.prefix[find.length-1]==' ')) return 0;
#endif
        /* Appending cannot admit an earlier title that failed the shorter
         * prefix. Deletion can, so it always restarts at row zero. */
#ifdef R58
        /* Done may have collected a full page. Only retain the visible
         * rows and resume at the sixth match if the new query needs it. */
        if (find.length) start=find.count>PREVIEW ? match_position(PREVIEW) : find.next;
#else
        if (find.length) start=find.count ? find.results[0] : find.next;
#endif
        key=(u8)c;
        find.masks[key]|=1u<<find.length;
        find.prefix[find.length++]=key;
    } else {
        if (!find.length) return 0;
        key=find.prefix[--find.length];
        find.masks[key]&=~(1u<<find.length);
    }
    if (key>='A' && key<='Z') find.masks[key+32]=find.masks[key];
    find.prefix[find.length]=0;
#ifdef R58
    u32 cached=c ? (find.count>PREVIEW ? PREVIEW : find.count) : 0;
#endif
    find.start=find.count=0;
    find.next=start;
#ifdef R58
    if (find.length) scan_library(q,PREVIEW,cached);
#else
    scan_titles(q);
#endif
    return 1;
}

static int finish_typing(u8 *q) {
    find.playing=-1;
    if (find.browsing || !valid_index(q) || (!find.count && !pending())) return 0;
    find.browsing=1;
#ifdef R58
    if (find.size-find.next<=BATCH) scan_titles(q);
#endif
    return 1;
}

static int pick(u8 *q) {
    find.playing=-1;
    if (!valid_index(q)) return 0;
    if (!find.browsing) {
#ifdef R57
#ifdef R58
        if (find.key==KEY_BACK) return edit_key(q,0);
#endif
        if (find.key==KEY_DONE) return finish_typing(q);
        if (find.key==KEY_CLEAR) {
            if (!find.length) return 0;
            find.length=find.start=find.count=find.next=find.prefix[0]=0;
            for (u32 i=0;i<128;i++) find.masks[i]=0;
            return 1;
        }
#endif
        char c=keys[find.key];
        return c ? edit_key(q,c) : finish_typing(q);
    }
    u32 row=selected();
#ifdef R58
    if (row<find.count) find.playing=row;
#else
    if (row<find.count) find.playing=find.results[row];
#endif
    else if (row==find.count && find.next<find.size) {
        if (pending()) {
            /* Center on Searching... retries a dropped timer. Stay on
             * that row, or the last match if the status row vanished. */
            scan_titles(q);
            u32 size=search_rows(q);
            find.resume=row<size ? row : size-1;
        } else matches_page(q,find.next);
        return 1;
    }
    return 0;
}

static int search_list(u8 *l) {
    return l && H(l,0x1c)==FIND && W(l,0)==0x29030;
}

/* The list owns its accelerator and the embedded one-shot timer. FIND
 * never runs letter/disc jumps. Reuse their timer, including native teardown.
 * Only a visible, foreground Search can read the live Songs index. */
static void schedule_search(u8 *l,u8 *q) {
    if (!search_list(l)) return;
    u8 *s=P(l,0xe4);
    if (!pending() || !valid_index(q)) {
        if (s && W(s,44)==0x4c545234 && W(s,88))
            FN(0xd3aa0,void (*)(void *))(s+48);
        return;
    }
    if (!s) {
        /* Same construction and threshold as 866a4..866b0. A user can
         * enter the initial A without having moved the wheel yet. */
        s=FN(0x35ba9c,u8 *(*)(void))();
        if (!s) return;
        W(l,0xe4)=(u32)s;
        FN(0xcb2e0,void (*)(void *,u32))(s,32);
    }
    if (W(s,44)!=0x4c545234) return;
    if (!W(s,88)) {
        FN(0x8bddc,void (*)(void *,void *,u32))(l,s+48,0);
        W(s,88)=1;
    }
    if (W(s,52)!=16) FN(0xcdd84,void (*)(void *,u32))(s+48,16);
    FN(0xd2bd0,void (*)(void *))(s+48);
}

u32 search_event(u8 *l,u8 *event) {
    if (H(l,0x1c)==FIND && W(event,4)==0x74696d65) {
        u8 *s=P(l,0xe4);
        if (s && W(s,44)==0x4c545234 && W(s,88) && P(event,8)==s+48) {
            if (pending() && list()==l && FN(0xe3ddc,u32 (*)(void *))(l)) {
                u8 *model=P(l,0x8c);
                u8 *ui=model && W(model,0)==0x22fd4 ? P(model,0x18) : 0;
                u8 *q=ui && W(ui,0)==0x26294 ? P(ui,0x1c) : 0;
                if (valid_index(q)) {
                    u32 count=find.count;
                    scan_titles(q);
                    if (!pending() || (count!=find.count && (find.browsing || count<PREVIEW)))
                        publish_rows(ui,FIND);
#ifdef R58
                    restore_search_row();
#endif
                    schedule_search(l,q);
                }
            }
            return 1;
        }
    }
    return FN(0x35c128,u32 (*)(u8 *,u8 *))(l,event);
}

static int wrapped(int key) {
    if (key<0) return key+KEY_COUNT;
    return key>=KEY_COUNT ? key-KEY_COUNT : key;
}

int search_wheel(u8 *l,int delta) {
#ifdef R58
    if (H(l,0x1c)==FIND && delta) catalog.return_to=0;
#endif
    if (H(l,0x1c)!=FIND || find.browsing)
        return FN(0x362e8c,int (*)(u8 *,int))(l,delta);
    if (delta && W(l,0xa0)>1) {
        /* Native acceleration can exceed a single turn of this small dial. */
        if (delta>5) delta=5;
        if (delta< -5) delta=-5;
        find.key=wrapped(find.key+delta);
        FN(0x625f4,void (*)(u32))(delta<0 ? -delta : delta);
#ifdef R57
        int dirty[4]={W(l,0x60)-21,W(l,0x5c),W(l,0x60),W(l,0x64)};
        if (dirty[0]>=(int)W(l,0x58)) FN(0x9100c,void (*)(u8 *,const int *))(l,dirty);
        else FN(0x9107c,void (*)(u8 *))(l);
#else
        /* Only the strip moved. 9107c passes the entire content rectangle
         * to 9100c. Use the same absolute row coordinates as bfe68. */
        u8 *row=P(l,0x90);
        u32 h=row ? W(row,0x60)-W(row,0x58) : 0;
        if (h>=13 && h<=32) {
            int dirty[4]={W(l,0x58),W(l,0x5c),W(l,0x58)+h,W(l,0x64)};
            FN(0x9100c,void (*)(u8 *,const int *))(l,dirty);
        } else FN(0x9107c,void (*)(u8 *))(l);
#endif
    }
    return 1;
}

#ifdef R57
#include "r57_editor.h"
#else
static void draw_key(u32 *ctx,int key,int x,int w,int baseline,u8 align) {
    char ch[2]={keys[key],0};
    const char *label=ch[0] ? ch : "Done";
    int n=FN(0x9b440,int (*)(void *,const char *))(ctx,label);
    FN(0x9cc0c,void (*)(void *,int,int))(ctx,x+(w-n)/2,baseline);
    FN(0x5aed8,void (*)(void *,const char *,int,u32))(ctx,label,w,align);
}

/* Draw over the blank selected row only. Use the same Espy Sans and
 * clipped one-bit fills as the disc headers. No shared clip mutation. */
void search_draw(u8 *l,void *model,const int *clip) {
    FN(0x38f714,void (*)(u8 *,void *,const int *))(l,model,clip);
    if (H(l,0x1c)!=FIND || find.browsing || W(l,0xa0)<2 || !P(l,0x90) ||
        !clip || !FN(0xe3ddc,u32 (*)(void *))(l)) return;
    u8 *row=P(l,0x90);
    int h=W(row,0x60)-W(row,0x58), w=W(l,0x64)-W(l,0x5c);
    if (h<13 || h>32 || w<80 || w>160) return;
    int bounded[4], *visible=(int *)(l+0x78);
    int top=W(l,0x58), left=W(l,0x5c);
    int rect[4]={top,left,top+h,left+w};
    for (int i=0;i<4;i++) {
        int v=rect[i];
        if (i<2) {
            if (clip[i]>v) v=clip[i];
            if (visible[i]>v) v=visible[i];
        } else {
            if (clip[i]<v) v=clip[i];
            if (visible[i]<v) v=visible[i];
        }
        bounded[i]=v;
    }
    if (bounded[2]<=bounded[0] || bounded[3]<=bounded[1]) return;
    u32 ctx[17],white=0xffffff,black=0;
    const u32 style[4]={0x252f,9,0,1};
    u8 align;
    FN(0xf745c,void *(*)(void *))(ctx);
    FN(0x66efc,void (*)(void *,void *))(l,ctx);
    FN(0xca9d8,void (*)(void *,void *,const int *))(ctx,P(0x103cdcc8,0),bounded);
    FN(0xcac44,void (*)(void *,const void *,void *,void *))(l,style,ctx,&align);
    FN(0xcac3c,void (*)(void *,const void *))(ctx,&white);
    int strip[4]={0,0,h,w};
    FN(0xa4a38,void (*)(void *,const int *))(ctx,strip);
    FN(0xcac3c,void (*)(void *,const void *))(ctx,&black);
    int rule[4]={h-1,0,h,w};
    FN(0xa4a38,void (*)(void *,const int *))(ctx,rule);
    /* Center the active key. Fit whole keys on either side, with extra
     * width only for Done. Avoid variable-width jitter on ordinary letters. */
    int half=keys[find.key] ? 7 : 17;
    int baseline=(h-13)/2+10;
    int box[4]={0,w/2-half,h-1,w/2+half};
    FN(0xa4a38,void (*)(void *,const int *))(ctx,box);
    for (int direction=-1;direction<=1;direction+=2) {
        int edge=w/2+direction*half;
        for (int i=1;i<KEY_COUNT;i++) {
            int key=wrapped(find.key+direction*i);
            int width=keys[key] ? 13 : 34;
            int x=direction>0 ? edge : edge-width;
            if (x<0 || x+width>w) break;
            draw_key(ctx,key,x,width,baseline,align);
            edge+=direction*width;
        }
    }
    /* 8b5f8 initializes the transfer mode, 5af84 passes it to the
     * rasterizer. Mode 3 inverts just the glyph against the black cell. */
    FN(0xcac3c,void (*)(void *,const void *))(ctx,&white);
    ((u8 *)ctx)[0x10]=3;
    draw_key(ctx,find.key,w/2-half,2*half,baseline,align);
    FN(0x102318,void (*)(void *,u32))(ctx,0);
}
#endif
