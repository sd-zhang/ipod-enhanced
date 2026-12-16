/* Stock 5.5G 1.3 UI-thread conveniences. No retained metadata/queue pointers. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define W(p,o) (*(u32 *)((u8 *)(p)+(o)))
#define H(p,o) (*(u16 *)((u8 *)(p)+(o)))
#define F(a,t) ((t)(a))

static u8 *list_renderer(u32 key) {
    u8 *renderer=F(0x1d3050,u8 *(*)(int))(0x5e00);
    u8 *list=renderer?(u8 *)W(renderer,0x28):0;
    return list && W(list,0)==0x677290 && H(list,0x1c)==key ? renderer : 0;
}

/* A retained widget may have been built with VMax zero. Mirror the count
 * and extent change at 23b8bc..23b924. Keep an existing selection on Back. */
static void refresh_list(u8 *renderer,u32 count) {
    if (!renderer) return;
    u8 *list=(u8 *)W(renderer,0x28);
    if (W(list,0xb8)!=count) {
        F(0x2395c8,void (*)(u8 *,u32,int))(list,count,1);
        F(0x23a2ec,void (*)(u8 *))(list);
    }
    F(0x21ac04,void (*)(u8 *))(list);
}

#include "recent_albums.h"
#include "playing_next.h"
#include "sleep_timer.h"

static int safe_parents(void) {
    u8 *app=F(0x1d30d8,u8 *(*)(void))();
    if (!app) return 0;
    u8 *history=(u8 *)W(app,0xe0);
    if (!history || W(history,0)!=0x6670b4 || history[8]) return 0;
    u8 *node=(u8 *)W(history,4);
    const u32 scripts[]={5094,4244,4002};
    /* Reuse only the complete, ordinary Actions -> NP -> Home chain.
     * Old library parents still require the stock unwind/cleanup path. */
    for (u32 i=0;i<3;++i) {
        if (!node || W(node,0)!=0x66dbf0 || node[0x1c] || node[0x1d] ||
            W(node,0x24)!=scripts[i]*4+2) return 0;
        node=(u8 *)W(node,0x10);
    }
    return !node;
}

static int browse(u8 *ui, int operation, int album) {
    if (!ui || !W(ui,0x1c) || W(ui,0x28)!=0x676608 ||
        !F(0x255c60,int (*)(u8 *))(ui+0x28)) return 0;
    u16 name[256];
    u8 *track=(u8 *)W(ui,0x2c), *query=(u8 *)W(ui,0x1c);
    if (F(album?0x9f8a4:0x9f8f0,int (*)(u8 *,u16 *))(track,name) ||
        !name[0] || name[0]>255) return 0;
    if (operation==-2) return 1;
    /* Native source selection clears all browse filters/indexes. Playback has
     * its own SPlaylist (ui+0x20), never replaced by this browse operation. */
    if (F(0xb29b0,int (*)(u8 *,int))(query,0)) return 0;
    F(0xb2894,void (*)(u8 *,int,int))(query,1,3);
    F(0x1e7628,void (*)(u8 *,int))(ui,3);
    u16 *filter=(u16 *)(query+(album?0x628:0x228));
    for (u32 i=0;i<=name[0];++i) filter[i]=name[i];
    for (u32 o=0xc0;o<=0xd0;o+=4) W(ui,o)=~0u;
    for (u32 o=0x3ec;o<=0x404;o+=4) W(ui,o)=~0u;
    ui[0x48d]=album?9:5;
    return 1;
}

/* Only scalar identities survive activation. Neither an index position nor
 * a track alone identifies one occurrence of a duplicated song. */
static struct {
    u32 db,queue,otg,item,id,track;
} ipod55g_actions_target __attribute__((used));

struct context { u8 *query,*base,*playing,*queue,*otg,*item; int removing; };
static int current(u8 *ui, struct context *c, int operation) {
    if (!ui || !(c->query=(u8 *)W(ui,0x1c)) ||
        !(c->playing=(u8 *)W(ui,0x20))) return 0;
    c->base=F(0x9bc6c,u8 *(*)(u8 *))(c->query);
    if (!c->base || !(c->queue=(u8 *)W(c->playing,4)) ||
        !(c->otg=(u8 *)W(c->base,0xce0))) return 0;
    c->removing=c->queue==c->otg;
    /* ad56c checks the tag alone. The count load at 9c864 assumes a
     * live header. Reject incomplete records before accessing either. */
    if (W(c->queue,4)!=0x706c7374 || W(c->otg,4)!=0x706c7374 ||
        !W(c->queue,0x28) || !W(c->otg,0x28)) return 0;
    u32 db=W(c->queue,0xc), row=W(c->playing,0x14);
    u32 count=H((u8 *)W(c->queue,0x28),0x32);
    if (!db || db!=W(c->otg,0xc) || row>=count) return 0;
    /* Reject stale or impossible edits before Apple can build a new index. */
    if (operation!=-5 && (!ipod55g_actions_target.item ||
        c->removing!=(operation==-7) || !W(c->base,0xca0) ||
        ipod55g_actions_target.queue!=(u32)c->queue ||
        ipod55g_actions_target.otg!=(u32)c->otg ||
        ipod55g_actions_target.db!=db ||
        (!c->removing && H((u8 *)W(c->otg,0x28),0x32)>=1000))) return 0;

    u32 flags=H(c->queue,0xec)&0x201;
    u32 order=1+(flags&1), reverse=flags>>9;
    u8 *index=(u8 *)W(c->queue,0x2fc+4*order);
    if (index) {
        /* eae38 leaves explicit orders 1 and 2 alone. This is 9c880..9c8d0
         * for an existing vector. No borrowed index survives this lookup. */
        u32 at=reverse ? count-1-row : row;
        c->item=(u8 *)W(index,0x10+4*at);
    } else {
        /* Only Apple builds a missing index. 1120bc can allocate and
         * traverse the playlist. SDatabaseScope is not an exclusive lock.
         * Recheck owners before following any returned entry. */
        c->item=F(0x9c838,u8 *(*)(u8 *,int,int,u32))(c->queue,order,reverse,row);
        if (W(ui,0x1c)!=(u32)c->query || W(ui,0x20)!=(u32)c->playing ||
            W(c->playing,4)!=(u32)c->queue || W(c->playing,0x14)!=row ||
            F(0x9bc6c,u8 *(*)(u8 *))(c->query)!=c->base ||
            W(c->base,0xce0)!=(u32)c->otg || (H(c->queue,0xec)&0x201)!=flags ||
            W(c->queue,0xc)!=db || W(c->otg,0xc)!=db ||
            !W(c->queue,0x28) || !W(c->otg,0x28) ||
            H((u8 *)W(c->queue,0x28),0x32)!=count) return 0;
    }
    if (!c->item || W(c->item,0)!=(u32)c->queue ||
        !W(c->item,0x10) || !W(c->item,0x20) || (c->item[0x1d]&1)) return 0;
    return 1;
}

static int otg(u8 *ui,int operation) {
    u32 scope[2];
    F(0x17ca6c,void (*)(u32 *))(scope);
    struct context c;
    int valid=current(ui,&c,operation), success=0;
    if (operation==-5) {
        ipod55g_actions_target.item=0;
        if (valid) {
            ipod55g_actions_target.db=W(c.queue,0xc);
            ipod55g_actions_target.queue=(u32)c.queue;
            ipod55g_actions_target.otg=(u32)c.otg;
            ipod55g_actions_target.id=W(c.item,0x10);
            ipod55g_actions_target.track=W(c.item,0x20);
            ipod55g_actions_target.item=(u32)c.item;
        }
        int view=valid?(c.removing?0x7107:0x7100):0x710a;
        F(0x17ca8c,void (*)(u32 *))(scope);
        return view;
    }
    if (!valid || !W(c.base,0xca0) ||
        ipod55g_actions_target.item!=(u32)c.item ||
        ipod55g_actions_target.id!=W(c.item,0x10) ||
        ipod55g_actions_target.track!=W(c.item,0x20)) goto end;
    if (operation==-6) {
        if (H((u8 *)W(c.otg,0x28),0x32)>=1000) goto end;
        if (!F(0x93504,u8 *(*)(u8 *,u8 *,int,int))(c.item,c.otg,0,0)) goto end;
    } else {
        /* dpli notification runs before unlink/free. Do not touch item after. */
        ipod55g_actions_target.item=0;
        if (F(0x95958,int (*)(u8 *))(c.item)) goto end;
        F(0xad504,void (*)(u8 *))(c.otg);
        F(0xa376c,void (*)(u8 *))(c.query);
        F(0xa37a8,void (*)(u8 *))(c.query);
    }
    ((u8 *)W(c.base,0xca0))[0xb76]=1;
    success=1;
end:
    F(0x17ca8c,void (*)(u32 *))(scope);
    if (success) {
        if (operation==-6) F(0x1ea6f8,void (*)(u8 *))(ui);
        else F(0x1e7f08,void (*)(u8 *))(ui);
    }
    return success;
}

extern u32 discs_song_row(void *ui,u32 song);

/* Resolve after 4162 publishes the filtered list. No title comparison or
 * dependence on the playing playlist's sort order. Fall back to the first
 * row, which the disc selector advances past a heading when necessary. */
static int playing_row(u8 *ui) {
    if (!ui || W(ui,0x28)!=0x676608 || !W(ui,0x2c) ||
        !F(0x255c60,int (*)(u8 *))(ui+0x28)) return 0;
    u8 *query=(u8 *)W(ui,0x1c);
    if (!query || !H(query,0x628)) return 0;
    u8 **index=(u8 **)W(query,0xc88);
    u32 count=W(query,0xc90),track=W(ui,0x2c);
    if (!index || count>65535 || count!=W(ui,0xc0)) return 0;
    for (u32 i=0;i<count;i++)
        if (index[i] && W(index[i],0x20)==track) return discs_song_row(ui,i);
    return 0;
}

int actions_artist(u8 *ui,int operation) {
    if (operation==-2 || operation==-3) return browse(ui,operation,0);
    return F(0x1e969c,int (*)(u8 *,int))(ui,operation);
}
static __attribute__((noinline)) int album_command(u8 *ui,int operation) {
    if (operation>=-11 && operation<=-9) return next_command(ui,operation);
    if (operation==-14) return recent_build(ui);
    if (operation==-15) return recent_selected(ui);
    if (operation==-16) {
        u8 *renderer=list_renderer(RECENT_ROWS);
        refresh_list(renderer,recent_count);
        /* The model can report row zero before the renderer has a
         * selection. Only initialize a missing or out-of-range focus. */
        if (renderer && recent_count && F(0x19ec7c,u32 (*)(u8 *))(renderer)>=recent_count)
            F(0x19d4bc,void (*)(u8 *,u32))(renderer,0);
        return 0;
    }
    if (operation==-12) return sleep_arm(ui,SLEEP_TRACK);
    if (operation==-13) return sleep_arm(ui,SLEEP_ALBUM);
    if (operation==-17) return sleep_arm(ui,SLEEP_DISC);
    if (operation==-8) return playing_row(ui);
    if (operation==-2 || operation==-3) return browse(ui,operation,1);
    if (operation==-4) return safe_parents();
    if (operation>=-7 && operation<=-5) return otg(ui,operation);
    return F(0x1e8e04,int (*)(u8 *,int))(ui,operation);
}

int actions_album(u8 *ui,int operation) {
    if (operation>=-1) return F(0x1e8e04,int (*)(u8 *,int))(ui,operation);
    return album_command(ui,operation);
}
