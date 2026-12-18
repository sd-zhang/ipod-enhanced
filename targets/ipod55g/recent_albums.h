/* 5.5G 1.3. Keep Apple's alphabetic index (including its All row)
 * intact. Our screen owns only a bounded projection and scalar IDs. */
#define RECENT_ROWS 0x7132
#define RECENT_TITLE 0x7133
#define RECENT_LIMIT 60
struct recent_album { u32 date, row, id; };
static struct recent_album recent[RECENT_LIMIT];
static u32 recent_count, recent_total;

static void recent_insert(u32 date, u32 row, u32 id) {
    if (!date) return;
    u32 i=recent_count;
    if (i==RECENT_LIMIT) {
        if (date<=recent[i-1].date) return;
        --i;
    } else ++recent_count;
    /* Strict comparison keeps Apple's album order for batch imports. */
    while (i && date>recent[i-1].date) {
        recent[i]=recent[i-1];
        --i;
    }
    recent[i]=(struct recent_album){date,row,id};
}

static u32 recent_native_row(u8 *ui, u32 row) {
    u8 *q=(u8 *)W(ui,0x1c);
    if (row>=recent_count || !q || !W(q,0xc60) || W(q,0xc6c)!=recent_total) return 0;
    u32 i=recent[row].row;
    return i && i<=recent_total && W(W(q,0xc60),4*(i-1))==recent[row].id ? i : 0;
}

/* Called once on entry after the Music source reset, never on a row paint
 * or when opening ordinary Albums. Walk the same filtered selector 6 as
 * d0af4. The first entry of each native group supplies its published ID.
 * Equal names can use different string IDs in subsequent entries. */
static __attribute__((noinline)) int recent_build(u8 *ui) {
    recent_count=recent_total=0;
    u8 *q=(u8 *)W(ui,0x1c);
    if (!q || !W(q,0xcf8)) return 0;
    u32 n=F(0x9de88,u32 (*)(u8 *))(q);
    if (!n || n>65535) return 0;
    u8 *list=F(0x9bb98,u8 *(*)(u8 *))(q);
    if (!list || !W(list,0x28)) return 0;
    u8 *db=(u8 *)W(q,0xcf8);
    F(0xa7200,void (*)(u8 *))(db);
    u32 *ids=(u32 *)W(q,0xc60);
    u8 *header=(u8 *)W(list,0x28);
    u32 total=H(header,0x30)+H(header,0x32), group=0, newest=0;
    /* Same materialized, forward, folder-free vector as albums_lookup.
     * Borrow it only inside the database lock. */
    u8 **order=W(list,4)==0x706c7374 && !H(header,0x30) && W(list,0x314)
        ? (u8 **)((u8 *)W(list,0x314)+0x10) : 0;
    if (ids && W(q,0xc6c)==n) {
        for (u32 i=0;i<total;++i) {
            u8 *item=order ? order[i] : F(0x9c8e4,u8 *(*)(u8 *,u32,u32,u32))(list,6,0,i);
            if (!item || (item[0x1d]&1) || !W(item,0x20)) continue;
            /* 1142b0 and 1145cc reuse the filter decision for this query. */
            if (item[0x1c] ? item[0x1c]!=1 : !F(0x1142a8,int (*)(u8 *,u8 *,u32))(q,item,0)) continue;
            u8 *track=(u8 *)W(item,0x20);
            u32 id=W(track,0x34);
            if (!id) continue;
            if (group<n && id==ids[group]) {
                if (group) recent_insert(newest,group,ids[group-1]);
                ++group;
                newest=0;
            } else if (!group || W(track,0x54)<=newest) continue;
            else if (id!=ids[group-1]) {
                u16 *name;
                u32 bytes;
                if (F(0x9efe0,int (*)(u8 *,u32,u16 **,u32 *))(db+0x138,id,&name,&bytes)
                    || !name || !bytes) continue;
            }
            if (W(track,0x54)>newest) newest=W(track,0x54);
        }
        if (group==n) {
            recent_insert(newest,n,ids[n-1]);
            recent_total=n;
        } else recent_count=0;
    }
    F(0xb9f20,void (*)(u8 *))(db);
    return recent_count;
}

static int recent_selected(u8 *ui) {
    u8 *renderer=list_renderer(RECENT_ROWS);
    if (!renderer || W(W(renderer,0x28),0xb8)!=recent_count) return -1;
    u32 row=F(0x19ec7c,u32 (*)(u8 *))(renderer);
    u32 mapped=recent_native_row(ui,row);
    return mapped?(int)mapped:-1;
}
