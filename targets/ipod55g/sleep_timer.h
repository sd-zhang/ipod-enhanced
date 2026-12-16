/* 1.3 Sleep Timer. The picker and playback poll run on the UI task.
 * Never put a synthetic duration in Settings or in the native RTC timer. */
#define SLEEP_TRACK 0x7118
#define SLEEP_ALBUM 0x7119
#define SLEEP_DISC  0x711a
struct sleep_target {
    struct queue_view view;
    struct occurrence current,neighbor;
    u32 player,request,mode,continues,pending;
};
static struct sleep_target timer;

/* 194600 posts these two events for timed sleep. The stock handlers
 * 4382/4383 lay out the header and show/hide its narrow minute field. */
const char *sleep_indicator(void) {
    return timer.mode==SLEEP_TRACK?"Track":timer.mode==SLEEP_DISC?"Disc":
           timer.mode==SLEEP_ALBUM?"Album":0;
}

static void clear_ending(void) {
    timer.mode=0;
    F(0x1d32e0,void (*)(u32))(0x60000008);
}

static u8 *sleep_object(u32 key) {
    return F(0x1d3050,u8 *(*)(u32))(key);
}

static u8 *sleep_player(u8 *ui) {
    u8 *query=ui?(u8 *)W(ui,0x1c):0;
    u8 *prefs=query?(u8 *)W(query,0xca0):0;
    return prefs?(u8 *)W(prefs,4):0;
}

static u32 active_request(u8 *player) {
    return F(0x10d204,u32 (*)(u8 *))(player);
}

static int live_player(u8 *player) {
    return player && (W(player,0x2768)==1 || W(player,0x2768)==2) &&
        !player[0x29b0] && !player[0x29d5];
}

/* Two records can have equal names but different string IDs. Compare via
 * the native stores only while binding an album, never on every UI poll. */
static int same_name(u8 *store,u32 a,u32 b) {
    if (a==b) return 1;
    if (!a || !b) return 0;
    u16 text[256];
    u8 *other;
    u32 length;
    if (F(0x9f0c4,int (*)(u8 *,u32,u16 *))(store,a,text) ||
        !text[0] || text[0]>=255 ||
        F(0x9efe0,int (*)(u8 *,u32,u8 **,u32 *))(store,b,&other,&length) ||
        !other || (length&1)) return -1;
    if (length!=text[0]*2u) return 0;
    for (u32 i=0;i<length;i++) if (((u8 *)(text+1))[i]!=other[i]) return 0;
    return 1;
}

static int same_album(u8 *a,u8 *b) {
    u8 *db=(u8 *)W(a,0);
    if (!db || (u32)db!=W(b,0)) return 0;
    int equal=same_name(db+0x138,W(a,0x34),W(b,0x34));
    if (equal!=1 || (a[0x15]&b[0x15]&2)) return equal;
    return same_name(db+0xe0,W(a,0x2c),W(b,0x2c));
}

static int sleep_matches(u8 *ui,u8 *player,const struct sleep_target *t) {
    if ((u32)player!=t->player || !live_player(player) ||
        sleep_player(ui)!=player || !same_queue(ui,&t->view) ||
        W(player,0x2a4)!=t->current.item || active_request(player)!=t->request) return 0;
    u32 row=W((u8 *)t->view.playing,0x14);
    if (!matches(&t->current,ordered_item(&t->view,row),row)) return 0;
    return !t->neighbor.item || matches(&t->neighbor,ordered_item(&t->view,row+1),row+1);
}

/* Same field as the 1.3 album headings. Untagged tracks start on disc 1. */
static u32 sleep_disc(u8 *track) {
    u32 disc=H(track,0x84);
    return disc ? disc : 1;
}

static int bind_sleep(struct sleep_target *t,u8 *ui,u8 *player,u32 mode) {
    if (!live_player(player) || !queue_view(ui,&t->view)) return 0;
    u32 row=W((u8 *)t->view.playing,0x14);
    u8 *item=ordered_item(&t->view,row);
    if (!item || W(player,0x2a4)!=(u32)item) return 0;
    t->player=(u32)player;
    t->request=active_request(player);
    if (!t->request) return 0;
    t->current=(struct occurrence){row,(u32)item,W(item,0x10),W(item,0x20)};
    t->neighbor=(struct occurrence){0,0,0,0};
    t->continues=t->pending=0;
    if (mode==SLEEP_TRACK) return 1;
    u8 *track=(u8 *)t->current.track;
    if (t->view.flags || !W(track,0) || !W(track,0x34)) return 0;
    if (row+1==t->view.count) return 1;
    u8 *next=ordered_item(&t->view,row+1);
    if (!next) return 0;
    t->neighbor=(struct occurrence){row+1,(u32)next,W(next,0x10),W(next,0x20)};
    u32 scope[2];
    F(0x17ca6c,void (*)(u32 *))(scope);
    u8 *other=(u8 *)t->neighbor.track;
    int result=mode==SLEEP_DISC && sleep_disc(track)!=sleep_disc(other)
        ? 0 : same_album(track,other);
    F(0x17ca8c,void (*)(u32 *))(scope);
    if (result<0) return 0;
    t->continues=result;
    return sleep_matches(ui,player,t);
}

static int sleep_arm(u8 *ui,u32 mode) {
    u8 *owner=sleep_object(0x3280),*settings=sleep_object(0x6000);
    u8 *player=sleep_player(ui);
    struct sleep_target next;
    if (!owner || !settings || W(owner,0x18)!=(u32)ui ||
        !bind_sleep(&next,ui,player,mode)) return 0;
    timer.mode=0;
    F(0x1d8518,void (*)(u8 *,u32))(owner,65535);
    F(0x156ef4,void (*)(u8 *,u32,u32,u32))(settings,0x6081,0x6000,0x6082);
    if (!sleep_matches(ui,player,&next)) return 0;
    next.mode=mode;
    __builtin_memcpy_inline(&timer,&next,sizeof(timer));
    F(0x1d32e0,void (*)(u32))(0x60000007);
    F(0x21f37c,void (*)(u8 *,u32,u32))(ui,0x53747220,0x641d);
    return 1;
}

static int armed(u8 *ui,u8 *player) {
    if (timer.mode && (!ui || W(ui,0x448)!=65535 || !sleep_matches(ui,player,&timer)))
        clear_ending();
    return timer.mode!=0;
}

int sleep_choice(u8 *settings,u32 key,u32 group) {
    if (key==0x6081 && group==0x6000 && timer.mode) {
        u8 *ui=sleep_object(0x6380);
        if (armed(ui,sleep_player(ui))) return timer.mode;
    }
    return F(0x156ec4,int (*)(u8 *,u32,u32))(settings,key,group);
}

void sleep_setting(u8 *settings,u32 key,u32 group,u32 value) {
    if (key==0x6081 && group==0x6000) timer.mode=0;
    F(0x156ef4,void (*)(u8 *,u32,u32,u32))(settings,key,group,value);
}

/* d19d0 also requests an advance early for gapless playback. Only defer
 * the terminal successor. Intermediate album tracks retain Apple's timing. */
static void sleep_advance(u8 *player,u32 position,int ended) {
    void (*advance)(u8 *)=F(0xac148,void (*)(u8 *));
    u8 *ui=timer.mode?sleep_object(0x6380):0;
    if (!armed(ui,player) || W(player,0x2768)!=1) {
        advance(player);
        return;
    }
    if (timer.pending) return;
    if (!timer.continues) {
        if (ended || (W(player,0x29a0) && position>=W(player,0x29a0))) timer.pending=1;
        return;
    }
    advance(player);
    if (timer.mode!=SLEEP_ALBUM && timer.mode!=SLEEP_DISC) return;
    if (!same_queue(ui,&timer.view) ||
        !matches(&timer.neighbor,ordered_item(&timer.view,timer.neighbor.row),
                 W((u8 *)timer.view.playing,0x14)) ||
        !bind_sleep(&timer,ui,player,timer.mode)) clear_ending();
}

void sleep_at_position(u8 *player,u32 position) { sleep_advance(player,position,0); }
void sleep_at_end(u8 *player) { sleep_advance(player,0,1); }

/* a13e8 walks a linked list of decoder requests. Wait until it releases
 * the iterator before invoking the stock expiry and power vetoes. */
void sleep_tick(u8 *player) {
    F(0xa13e8,void (*)(u8 *))(player);
    if (!timer.mode || player[0x29b1]) return;
    u8 *ui=sleep_object(0x6380);
    if (!armed(ui,player) || !timer.pending) return;
    clear_ending();
    u8 *owner=sleep_object(0x3280);
    if (!owner || W(owner,0x18)!=(u32)ui || W(player,0x2768)!=1) return;
    /* ac4c4 is Apple's Next core. Keep automatic completion (0x10)
     * and select without playing (bit 0, ac590..ac5d4). eb610 resets
     * the position and clears the entry at the end of the queue.
     * Do it before sleep captures the transport, never on wake. */
    F(0xac4c4,void (*)(u8 *,u32))(player,0x11);
    if (!timer.mode && sleep_player(ui)==player && !W(player,0x2768) &&
        W(ui,0x448)==65535) F(0x1d8cd0,void (*)(u8 *))(owner);
}
