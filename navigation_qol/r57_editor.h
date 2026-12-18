/* 4G implementation of the framed query and character ribbon from
 * Rosselman/ipod-mini-pixo-plus, patches/enhanced_141/search/search.c
 * (6dec32063b4da0b7f4874812974d3836e8b04975). Local 4G drawing services,
 * clipping, index validation, key handling and native result list.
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

/* Draw in widget-local coordinates. The clip, damage and viewport are
 * absolute, including while the native slide is moving the widget. */
struct editor {
    u32 ctx[17];
    u8 align;
};

static void ink(struct editor *e,u32 color) {
    FN(0xcac3c,void (*)(void *,const u32 *))(e->ctx,&color);
}

static void fill_box(struct editor *e,int t,int l,int b,int r) {
    int box[4]={t,l,b,r};
    FN(0xa4a38,void (*)(void *,const int *))(e->ctx,box);
}

static int width_of(struct editor *e,const char *s) {
    return FN(0x9b440,int (*)(void *,const char *))(e->ctx,s);
}

static void print_at(struct editor *e,int x,int y,int width,const char *s) {
    FN(0x9cc0c,void (*)(void *,int,int))(e->ctx,x,y);
    FN(0x5aed8,void (*)(void *,const char *,int,u32))(e->ctx,s,width,e->align);
}

static char lower(char c) {
    return c>='A' && c<='Z' ? c+32 : c;
}

static void field(struct editor *e,int y,int w) {
    ink(e,0);
    fill_box(e,y,3,y+18,w-3);
    ink(e,0xffffff);
    fill_box(e,y+1,4,y+17,w-4);
    ink(e,0);
    char text[sizeof(find.prefix)];
    for (u32 i=0;i<=find.length;i++) text[i]=lower(find.prefix[i]);
    /* Fit the longest suffix with a pixel to spare before the caret.
     * Use actual glyph advances, including any space just entered. */
    u32 lo=0,hi=find.length;
    int n=width_of(e,text);
    if (n>w-16) {
        while (lo<hi) {
            u32 mid=(lo+hi)>>1;
            if (width_of(e,text+mid)>w-16) lo=mid+1;
            else hi=mid;
        }
        n=width_of(e,text+lo);
    }
    if (n) print_at(e,7,y+12,w-14,text+lo);
    int x=n ? 8+n : 7;
    fill_box(e,y+3,x,y+15,x+1);
}

static int cell(int k) {
#ifdef R58
    if (k==KEY_BACK) return 19;
#endif
    return k==KEY_CLEAR ? 25 : k==KEY_DONE ? 36 : 12;
}

static void ribbon(struct editor *e,int y,int w) {
    int key=find.key, first=key, end=key+1, space=w-10-cell(key);
    /* Whole cells, with the selected key moving across the first/last
     * half screen. Keep the commands visible at the numeric end. */
#ifdef R58
    if (key>=KEY_BACK)
        while (end<KEY_COUNT && space>=cell(end)) space-=cell(end++);
#endif
    while (first && space>=cell(first-1) && space>(w-10-cell(key))/2)
        space-=cell(--first);
    while (end<KEY_COUNT && space>=cell(end)) space-=cell(end++);
    while (first && space>=cell(first-1)) space-=cell(--first);
    ink(e,0);
    fill_box(e,y,3,y+19,w-3);
    ink(e,0xffffff);
    fill_box(e,y+1,4,y+18,w-4);
    int x=5+space/2;
    for (int k=first;k<end;k++) {
        int width=cell(k);
        char ch[2]={k<36 ? lower(keys[k]) : 0,0};
        const char *label=k==KEY_CLEAR ? "clr" : k==KEY_DONE ? "Done" : ch;
        ink(e,0);
        if (k==key) {
            fill_box(e,y+1,x,y+18,x+width);
            ink(e,0xffffff);
            ((u8 *)e->ctx)[0x10]=3;
        } else if (k>=36) {
            fill_box(e,y+2,x+1,y+17,x+width);
            ink(e,0xffffff);
            fill_box(e,y+3,x+2,y+16,x+width-1);
            ink(e,0);
        }
#ifdef R58
        if (k==KEY_BACK) {
            /* Mode 3 reverses text glyphs. Use the current ink for boxes. */
            ((u8 *)e->ctx)[0x10]=0;
            fill_box(e,y+9,x+4,y+11,x+15);
            for (int i=1;i<=4;i++) {
                fill_box(e,y+9-i,x+4+i,y+10-i,x+6+i);
                fill_box(e,y+10+i,x+4+i,y+11+i,x+6+i);
            }
        } else {
#endif
            int n=width_of(e,label);
            print_at(e,x+(width-n)/2,y+13,width,label);
#ifdef R58
        }
#endif
        ((u8 *)e->ctx)[0x10]=0;
        x+=width;
    }
}

static void preview(struct editor *e,u8 *l,int w,int height,int top,int bottom) {
    u8 *model=P(l,0x8c);
    u8 *ui=model && W(model,0)==0x22fd4 ? P(model,0x18) : 0;
    if (!ui || W(ui,0)!=0x26294) return;
    u8 *q=P(ui,0x1c);
    int ready=valid_index(q);
    ink(e,0);
    if (!ready || !find.count) {
        if (!ready || find.length) {
            const char *s=result(ui,1);
            int x=(w-width_of(e,s))/2;
            print_at(e,x<4 ? 4 : x,height/2+3,w-8,s);
        }
        return;
    }
    for (u32 k=0;k<PREVIEW && k<find.count;k++) {
        int y=k*13;
        if (y>=bottom || y+13>height) break;
        if (y+13<=top) continue;
#ifdef R58
        if (catalog.kind[k]==TRACK) {
            print_at(e,3,y+10,w-6,result(ui,k+1));
            continue;
        }
        const struct badge *icon=&badges[catalog.kind[k]];
        for (int r=0;r<11;r++) {
            u32 bits=icon->row[r];
            bits=((bits&255)<<8)|(bits>>8);
            for (int x=0;x<12;) {
                if (!(bits & (0x8000u>>x))) { ++x; continue; }
                int first=x++;
                while (x<12 && (bits & (0x8000u>>x))) ++x;
                fill_box(e,y+r+1,2+first,y+r+2,2+x);
            }
        }
#else
        /* Single musical note, then the same title and artist as Done. */
        fill_box(e,y+2,8,y+10,9);
        fill_box(e,y+2,9,y+4,11);
        fill_box(e,y+4,10,y+6,12);
        fill_box(e,y+8,5,y+11,9);
        fill_box(e,y+9,4,y+11,6);
#endif
        print_at(e,16,y+10,w-19,result(ui,k+1));
    }
}

void search_draw(u8 *l,void *model,const int *clip) {
    if (H(l,0x1c)!=FIND || find.browsing) {
        FN(0x38f714,void (*)(u8 *,void *,const int *))(l,model,clip);
        return;
    }
    if (!clip || !FN(0xe3ddc,u32 (*)(void *))(l)) return;
    const int *frame=(const int *)(l+0x58), *visible=(const int *)(l+0x78);
    int w=frame[3]-frame[1], h=frame[2]-frame[0], damage[4];
    if (w<80 || w>160 || h<60 || h>128) return;
    for (int i=0;i<4;i++) {
        int v=frame[i];
        if (i<2) {
            if (v<visible[i]) v=visible[i];
            if (v<clip[i]) v=clip[i];
        } else {
            if (v>visible[i]) v=visible[i];
            if (v>clip[i]) v=clip[i];
        }
        damage[i]=v;
    }
    if (damage[0]>=damage[2] || damage[1]>=damage[3]) return;
    struct editor e;
    const u32 style[4]={0x252f,9,0,1};
    FN(0xf745c,void *(*)(void *))(e.ctx);
    FN(0x66efc,void (*)(void *,void *))(l,e.ctx);
    FN(0xca9d8,void (*)(void *,void *,const int *))(e.ctx,P(0x103cdcc8,0),damage);
    FN(0xcac44,void (*)(void *,const void *,void *,void *))(l,style,e.ctx,&e.align);
    ink(&e,0xffffff);
    fill_box(&e,0,0,h,w);
    int top=damage[0]-frame[0], bottom=damage[2]-frame[0];
    if (top<h-43) preview(&e,l,w,h-43,top,bottom);
    if (top<h-23 && bottom>h-41) field(&e,h-41,w);
    if (bottom>h-21) ribbon(&e,h-21,w);
    FN(0x102318,void (*)(void *,u32))(e.ctx,0);
}
