/* RetailOS 3.1.1. The clone routine discards the event result.
 * Do not change the shared dispatcher or retain any observer addresses.
 * Apple handles nested sends, pending changes and other callbacks. */
typedef unsigned int u32;
typedef unsigned char u8;
#define W(p,o) (*(volatile u32 *)((p)+(o)))
#define B(p,o) (*(volatile u8 *)((p)+(o)))
#define SEND ((void (*)(u32,u32,u32,u32,u32))0xc77d4)

static u32 slots(u32 s) {
    if (W(s, 0) != 0x4d536e64 || W(s, 4) || W(s, 8) ||
        W(s, 16) != 0x61726179 || W(s, 20) != 8 || W(s, 24) != 2)
        return 0;
    u32 h = W(s, 40);
    return h ? W(h, 0) : 0;
}

static int active(u32 slot, u32 receiver, u32 callback) {
    return receiver && !B(slot, 4) && W(receiver, 0) == 0x4d526376 &&
           !W(receiver, 4) && W(receiver, 48) == callback;
}

/* 0x48090, apli. The DB handler at da880 is a single return. For
 * this event the query handler returns at 4dfb4 with no side effects. */
void queue_append_notify(u32 s, u32 event, u32 e, u32 flags, u32 arg) {
    u32 q = s - 0x2c;
    if (event == 0x61706c69 && W(q, 4) == 0x706c7374 && (B(q, 0xe4) & 0x40)) {
        u32 a = slots(s);
        if (a) {
            u32 d = W(a, 0), r = W(a, 8), db = W(q, 12);
            if (db && d == db + 0x78 && active(a, d, 0xda880) && W(d, 52) == db &&
                active(a+8, r, 0x4df74) && W(r, 52) == r-4)
                return;
        }
    }
    SEND(s, event, e, flags, arg);
}
