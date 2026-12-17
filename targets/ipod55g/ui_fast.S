/* 25.1.3, 0x14a378. The dispatcher passes its linked iterator in
 * r0 and a separate output word in r1. It compares r0 on return.
 * Reload the vector on every step. Callbacks may move its cells, detach
 * this iterator, or change the next index through the stock edit hooks. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4
.global ipod55g_listener_next
.type ipod55g_listener_next, %function
ipod55g_listener_next:
    ldr r2, [r0, #12]
    cmp r2, #0
    blt .Lsentinel
    ldr r3, [r0]
    ldr ip, [r3]
    ldr r3, =0x67677c
    cmp ip, r3
    bne .Lnative
    ldr r3, [r0]
    ldr ip, [r3, #4]
    cmp r2, ip
    bge .Lnative

    /* Mirror 17cc98 and 17cb24..40, including both end sentinels. */
    str r2, [r0, #8]
    add r3, r2, #1
    cmp r3, ip
    mvnge r3, #2
    str r3, [r0, #12]
    subs r3, r2, #1
    mvnmi r3, #1
    str r3, [r0, #4]

    /* 67677c has the four-byte getter. Do not retain the cell address. */
    ldr r3, [r0]
    ldr ip, [r3, #8]
    ldr ip, [ip, r2, lsl #2]
    str ip, [r1]
    mov r0, #1
    bx lr
.Lsentinel:
    /* 17cb0c and 17cb54. At -3, the getter returns false without
     * touching the output word. The last callback may have emptied
     * the vector, so read the current count again. */
    cmn r2, #3
    bne .Lnative
    ldr r3, [r0]
    str r2, [r0, #8]
    ldr ip, [r3, #4]
    cmp ip, #0
    subgt r2, ip, #1
    str r2, [r0, #4]
    mov r0, #0
    bx lr
.Lnative:
    ldr pc, =0x17cc8c
.ltorg
.size ipod55g_listener_next, .-ipod55g_listener_next

/* 25.1.3, opaque mode 0 only. 1210a0 has already clipped the rectangle,
 * converted r0, reversed both masks and saved r3-r11 and lr. The first
 * and last words keep their native read-modify-write even on full rows.
 * Pitch = r10 + 4*r8, where r8 indexes the final word. */
.global ipod55g_fill
.type ipod55g_fill, %function
ipod55g_fill:
    sub     r3, r8, #17
    cmp     r3, #142             /* 16..158 interior words */
    bhi     .Loriginal_fill
    sub     r3, r5, #1
    cmp     r3, #239
    bhi     .Loriginal_fill
    add     r3, r10, r8, lsl #2
    cmp     r3, #640
    bne     .Loriginal_fill
    mov     r3, r4, lsr #27
    cmp     r3, #2               /* RAM, one 32 MiB bank */
    bne     .Loriginal_fill
    bic     r3, r4, #0xfe000000
    add     r3, r3, #0x25800     /* conservative full-screen span */
    cmp     r3, #0x2000000
    bhi     .Loriginal_fill

    mov     r9, r0
    mov     r11, r0
.Lrow:
    ldr     r1, [r4]
    and     r2, r0, r6
    bic     r1, r1, r6
    orr     r1, r1, r2
    str     r1, [r4]
    add     r1, r4, #4
    mov     r3, r0
    sub     r2, r8, #17
.Lsixteen:
    stmia   r1!, {r0, r3, r9, r11}
    stmia   r1!, {r0, r3, r9, r11}
    stmia   r1!, {r0, r3, r9, r11}
    stmia   r1!, {r0, r3, r9, r11}
    subs    r2, r2, #16
    bhs     .Lsixteen
    /* The low four bits are the exact interior remainder. */
    tst     r2, #8
    stmiane r1!, {r0, r3, r9, r11}
    stmiane r1!, {r0, r3, r9, r11}
    tst     r2, #4
    stmiane r1!, {r0, r3, r9, r11}
    tst     r2, #2
    stmiane r1!, {r0, r3}
    tst     r2, #1
    strne   r0, [r1], #4
    ldr     r2, [r1]
    and     r3, r0, r7
    bic     r2, r2, r7
    orr     r2, r2, r3
    add     r4, r1, r10
    str     r2, [r1]
    subs    r5, r5, #1
    bne     .Lrow
    ldr     pc, =0x121270
.Loriginal_fill:
    ldr     pc, =0x121268
.ltorg
.size ipod55g_fill, .-ipod55g_fill

/* Only the broadcast's first iterator at 14a2f8. The call site passes
 * -2 in r2. Mirror 17cda4, 21e750 and 17cacc for that starting position.
 * Link before the first callback so removal and nested dispatch see
 * this iterator. Apple's unlink and cross-task delivery stay in place. */
.global ipod55g_listener_start
.type ipod55g_listener_start, %function
ipod55g_listener_start:
    str r1, [r0]
    ldr r3, [r1, #12]
    str r3, [r0, #16]
    str r0, [r1, #12]
    ldr ip, [r1, #4]
    str r2, [r0, #8]
    str r2, [r0, #4]
    cmp ip, #0
    movgt r2, #0
    str r2, [r0, #12]
    bx lr
.size ipod55g_listener_start, .-ipod55g_listener_start
.global ipod55g_ui_end
ipod55g_ui_end:
