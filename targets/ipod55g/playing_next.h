/* 5.5G MusicUI. The list and the two property entry points run on the UI
 * task. Remember identities only. Apple owns all playlist and title storage. */
#define NEXT_LIST 0x7112
#define NEXT_TITLE 0x7113
#define NEXT_ICON 0x7116

struct queue_view {
    u32 playing,queue,index,flags,count;
};
struct occurrence {
    u32 row,item,id,track;
};
static struct queue_view shown;
static struct occurrence visible[16];

static int queue_view(u8 *ui,struct queue_view *v) {
    u8 *playing=ui?(u8 *)W(ui,0x20):0;
    if (!playing || playing!=*(u8 **)0x1081d9cc || playing[0x10]==2) return 0;
    u8 *q=(u8 *)W(playing,4);
    if (!q || W(q,4)!=0x706c7374 || !W(q,0xc) || !W(q,0x28)) return 0;
    v->count=H((u8 *)W(q,0x28),0x32);
    v->flags=H(q,0xec)&0x201;
    v->index=W(q,0x300+4*(v->flags&1));
    v->queue=(u32)q;
    v->playing=(u32)playing;
    return v->index && W(playing,0x14)<v->count;
}

static int same_queue(u8 *ui,const struct queue_view *snapshot) {
    struct queue_view v;
    return snapshot->index && queue_view(ui,&v) && snapshot->playing==v.playing &&
        snapshot->queue==v.queue && snapshot->index==v.index && snapshot->flags==v.flags &&
        snapshot->count==v.count;
}

static int same_view(u8 *ui) { return same_queue(ui,&shown); }

/* Use the materialized vector only. A row paint must never construct a
 * playlist index. 235a54 and 9c838 use this same ordering. */
static u8 *ordered_item(const struct queue_view *view,u32 row) {
    if (row>=view->count) return 0;
    u32 i=view->flags&0x200?view->count-1-row:row;
    u8 *item=(u8 *)W((u8 *)view->index,0x10+4*i);
    if (!item || W(item,0)!=view->queue || !W(item,0x10) ||
        !W(item,0x20) || (item[0x1d]&1)) return 0;
    return item;
}

static u8 *queue_item(u8 *ui,u32 row) {
    return same_view(ui)?ordered_item(&shown,row):0;
}

static int matches(const struct occurrence *o,u8 *item,u32 row) {
    return item && o->row==row && o->item==(u32)item &&
        o->id==W(item,0x10) && o->track==W(item,0x20);
}

static u8 *queue_renderer(void) {
    return list_renderer(NEXT_LIST);
}

/* MusicUI sends VMax for 63c6 on a track change (1ea8cc). Forward the
 * original event and update our visible list without an extra timer. */
u32 actions_notify(u8 *ui,u32 tag,u32 key) {
    u32 (*notify)(u8 *,u32,u32)=F(0x21f37c,u32 (*)(u8 *,u32,u32));
    u32 result=notify(ui,tag,key);
    if (key==0x63c6 && tag==0x564d6178 && shown.index && queue_renderer()) {
        notify(ui,0x564d6178,NEXT_LIST);
    }
    return result;
}

static int next_command(u8 *ui,int op) {
    if (op==-9) {
        shown.index=0;
        for (u32 i=0;i<16;i++) visible[i].item=0;
        if (!queue_view(ui,&shown) || !queue_item(ui,W((u8 *)shown.playing,0x14))) {
            shown.index=0;
            return 0;
        }
        return 1;
    }
    if (!same_view(ui)) return 0;
    u32 current=W((u8 *)shown.playing,0x14);
    u8 *renderer=queue_renderer();
    if (op==-10) {
        refresh_list(renderer,shown.count);
        return current;
    }
    if (!renderer || W((u8 *)W(renderer,0x28),0xb8)!=shown.count) return 0;
    u32 row=F(0x19ec7c,u32 (*)(u8 *))(renderer);
    u8 *query=(u8 *)W(ui,0x1c);
    if (!query || !W(query,0xca0) || !W((u8 *)W(query,0xca0),4) ||
        !matches(&visible[row&15],queue_item(ui,row),row)) return 0;
    /* Same track at another position is a separate occurrence. Center
     * on the current occurrence simply returns to Now Playing. */
    if (row!=current) F(0x1ede14,void (*)(u8 *,u32))(ui,row);
    return 1;
}

const char *sleep_indicator(void);
static __attribute__((noinline)) int extra_property(u8 *ui,u32 tag,u32 key,u32 *out) {
    if (key==RECENT_ROWS && (tag==0x564d6178 || tag==0x564d696e)) {
        *out=tag==0x564d6178?recent_count:0;
        return 1;
    }
    if (key==0x641d && tag==0x53747220) {
        const char *label=sleep_indicator();
        if (label) {
            *out=(u32)label;
            return 1;
        }
    }
    if (key==NEXT_LIST && (tag==0x564d6178 || tag==0x564d696e)) {
        *out=tag==0x564d6178 && same_view(ui)?shown.count:0;
        return 1;
    }
    return F(0x1e804c,int (*)(u8 *,u32,u32,u32 *))(ui,tag,key,out);
}

int actions_property(u8 *ui,u32 tag,u32 key,u32 *out) {
    if ((key>>8)==0x71 || key==0x641d) return extra_property(ui,tag,key,out);
    return F(0x1e804c,int (*)(u8 *,u32,u32,u32 *))(ui,tag,key,out);
}

static const char *next_title(u8 *ui,u32 row) {
    u32 scope[2];
    const char *result="";
    struct occurrence *slot=&visible[row&15];
    slot->item=0;
    F(0x17ca6c,void (*)(u32 *))(scope);
    u8 *item=queue_item(ui,row);
    if (item) {
        u16 title[256];
        u8 *track=(u8 *)W(item,0x20);
        struct occurrence o={row,(u32)item,W(item,0x10),(u32)track};
        if (W(track,0) && !F(0x9f0c4,int (*)(u8 *,u32,u16 *))
            ((u8 *)W(track,0)+0xb4,W(track,0x28),title) && title[0]<=255 &&
            matches(&o,queue_item(ui,row),row)) {
            *slot=o;
            F(0x1e99c0,void (*)(u16 *,u8 *,u32,int))(title,ui+0xe0,0x300,0);
            result=title[0]?(const char *)(ui+0xe0):"Untitled";
        }
    }
    F(0x17ca8c,void (*)(u32 *))(scope);
    return result;
}

static __attribute__((noinline)) int extra_row(u8 *ui,u32 tag,u32 key,u32 row,u32 *out) {
    if (key==RECENT_TITLE && tag==0x53747220) {
        row=recent_native_row(ui,row);
        if (!row) { *out=(u32)""; return 1; }
        key=0x6421;
    }
    if (key==NEXT_TITLE && tag==0x53747220) {
        *out=(u32)next_title(ui,row);
        return 1;
    }
    if (key==NEXT_ICON && tag==0x424d6170) {
        /* Same bitmap provider and key as 1ea324 / 1eba54. */
        *out=queue_item(ui,row) && row==W((u8 *)shown.playing,0x14) && W(ui,0x10)
            ? F(0x21f254,u32 (*)(u32,u32,u32))(W(ui,0x10),tag,0x63e0):0;
        return 1;
    }
    return F(0x1ec614,int (*)(u8 *,u32,u32,u32,u32 *))(ui,tag,key,row,out);
}

/* No UTF-16 title buffer or queue inspection on stock list paints. */
int actions_row(u8 *ui,u32 tag,u32 key,u32 row,u32 *out) {
    if ((key>>8)==0x71) return extra_row(ui,tag,key,row,out);
    return F(0x1ec614,int (*)(u8 *,u32,u32,u32,u32 *))(ui,tag,key,row,out);
}
