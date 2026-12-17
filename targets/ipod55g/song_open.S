/* Apple 25.1.3. These paths retain the native queue, publication order
 * and live listener vector. No persistent state or speculative read-ahead. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* d1dfc: allocate a 64-byte playlist cell from the first non-full
 * FixA block. A full chain resumes the native refill at a8ecc with
 * a8e8c's stack. ID assignment and owner binding follow in d1e00. */
.global ipod55g_song_slot
.type ipod55g_song_slot, %function
ipod55g_song_slot:
    cmp     r0, #0
    beq     .Lalloc
    ldmia   r0, {r1, r2}
    ldr     r3, =0x46697841
    cmp     r1, r3
    cmpeq   r2, #64
    bne     .Lalloc
    ldr     ip, [r0, #12]
.Lblock:
    cmp     ip, #0
    beq     .Lrefill
    ldr     r2, [ip, #16]
    cmp     r2, #0
    ldreq   ip, [ip, #8]
    beq     .Lblock
    ldr     r1, [ip, #28]
    tst     r1, #3
    bne     .Lalloc
    sub     r2, r2, #1
    str     r2, [ip, #16]
    ldr     r3, [r1]
    str     r3, [ip, #28]
    mov     r0, r1
    mov     r1, #0
    mov     r2, #0
    mov     r3, #0
    mov     ip, #0
    .rept   4
    stmia   r0!, {r1-r3, ip}
    .endr
    sub     r0, r0, #64
    bx      lr
.Lrefill:
    push    {r4-r6, lr}
    mov     r4, r0
    ldr     pc, =0xa8ecc
.Lalloc:
    ldr     pc, =0xa8e8c
.ltorg
.size ipod55g_song_slot, .-ipod55g_song_slot

/* 104fcc: the clone always passes r2=1. Only the ordinary leaf append
 * with a live tail has a fixed link sequence. Rejoin d6704 before the
 * database notification and index invalidation, including parent visits. */
.global ipod55g_song_tail
.type ipod55g_song_tail, %function
ipod55g_song_tail:
    cmp     r1, #0
    ldrbeq  ip, [r0, #0x1d]
    tsteq   ip, #1
    bne     .Linsert
    ldr     r3, [r0]
    ldr     ip, [r3, #0x28]
    ldr     r1, [ip, #0x24]
    cmp     r1, #0
    beq     .Linsert
    push    {r4-r10, lr}
    mov     r4, ip
    mov     r5, r0
    mov     r6, r3
    mov     r7, #1
    mov     r8, #0
    mov     r9, r2
    str     r4, [r5, #4]
    str     r1, [r5, #12]
    ldr     r0, [r1, #8]
    str     r0, [r5, #8]
    str     r5, [r1, #8]
    cmp     r0, #0
    strne   r5, [r0, #12]
    streq   r5, [r4, #0x24]
    ldr     r0, [r5, #0x20]
    ldrh    r1, [r0, #0xb6]
    ldr     r0, [r4, #0x2c]
    orr     r0, r0, r1
    str     r0, [r4, #0x2c]
    ldrh    r0, [r4, #0x32]
    add     r0, r0, #1
    strh    r0, [r4, #0x32]
    ldr     pc, =0xd6704
.Linsert:
    ldr     pc, =0xd6614
.ltorg
.size ipod55g_song_tail, .-ipod55g_song_tail

/* 14a370: fuse the common four-byte getter with delivery. Reload the
 * vector on every visit. Commit all three iterator fields and the cell
 * before calling anything. The stock callback returns to 14a32c.
 * Sentinels, nonstandard vectors and edits beyond the new bounds go
 * through the original call site, including r43's end handling. */
.global ipod55g_dispatch_cell
.type ipod55g_dispatch_cell, %function
ipod55g_dispatch_cell:
    ldr     r2, [sp, #20]
    cmp     r2, #0
    blt     .Lnext
    ldr     ip, [sp, #8]
    ldr     r0, [ip]
    ldr     r3, =0x67677c
    cmp     r0, r3
    bne     .Lnext
    ldr     r1, [ip, #4]
    cmp     r2, r1
    bge     .Lnext
    add     r3, r2, #1
    cmp     r3, r1
    mvnge   r3, #2
    subs    r1, r2, #1
    mvnmi   r1, #1
    add     r0, sp, #12
    stmia   r0, {r1-r3}
    ldr     ip, [ip, #8]
    ldr     r0, [ip, r2, lsl #2]
    ldr     r1, [r0, #12]
    add     ip, sp, #28
    stmia   ip, {r0, r1}
    cmp     r8, r1
    movne   r0, r1
    ldrne   pc, =0x14a330
    ldr     pc, =0x14a318       /* native virtual call and return address */
.Lnext:
    add     r1, sp, #28
    ldr     pc, =0x14a374
.ltorg
.size ipod55g_dispatch_cell, .-ipod55g_dispatch_cell

/* 93994: only after a cached rejection, before 93998 tests the result.
 * In a direct sort order, skip consecutive cached rejections.
 * r8 is the source cursor. r4 counts accepted songs and must not move.
 * Never cross a call, an uncached row, an alias, or a possible match.
 * Recheck the live source table on each row. The caller still performs
 * the increment at 939fc for the last rejected entry. */
.global ipod55g_album_miss
.type ipod55g_album_miss, %function
ipod55g_album_miss:
    mov     r0, #0
    ldr     r1, =0x93998
    cmp     lr, r1
    bxne    lr
    ldr     r1, [sp, #0x24]
    sub     r1, r1, #1
    cmp     r1, #47
    bxhi    lr
    ldr     r3, [sp, #0x18]
    ldr     r1, [sp, #0x1c]
    ldrb    r1, [r1, #0xc94]
    cmp     r1, #1
    bxeq    lr
    ldr     r1, [r7, #0xcec]
    cmp     r1, r9
    bxeq    lr
    ldr     r1, [r9, #4]
    ldr     r2, =0x706c7374
    cmp     r1, r2
    bxne    lr
    ldrb    r2, [sp, #0x28]
    sub     r3, r3, #1
.Lreject:
    cmp     r8, r3
    bxhs    lr
    ldr     r1, [r9, #0x28]
    ldrh    r1, [r1, #0x32]
    sub     r1, r1, #1
    cmp     r1, r3
    bxne    lr
    ldr     ip, [sp, #0x24]
    add     ip, r9, ip, lsl #2
    ldr     ip, [ip, #0x2fc]
    cmp     ip, #0
    bxeq    lr
    add     r1, r8, #1
    cmp     r2, #0
    rsbne   r1, r1, r3
    add     ip, ip, r1, lsl #2
    ldr     ip, [ip, #16]
    cmp     ip, #0
    bxeq    lr
    ldrb    r1, [ip, #0x1c]
    cmp     r1, #2
    ldrbeq  r1, [ip, #0x1c]
    cmpeq   r1, #2
    addeq   r8, r8, #1
    beq     .Lreject
    bx      lr
.ltorg
.size ipod55g_album_miss, .-ipod55g_album_miss
.global ipod55g_song_open_end
ipod55g_song_open_end:
