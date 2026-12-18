/* 25.1.3 only. All entry points are branches from a single native caller.
 * No per-queue state. Keep the slow paths and the original callback frame. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* 938d8: r0 = r9 = source playlist, r1 sort, r2 reverse, r3 row.
 * 0xeae38 leaves 1..48 alone. A missing order must still go through
 * 0x1120bc. Re-read the count and the order on every iteration. */
.global ipod55g_queue_entry
.type ipod55g_queue_entry,%function
ipod55g_queue_entry:
    sub     ip, r1, #1
    cmp     ip, #47
    bhi     .Llookup
    cmp     r0, #0
    beq     .Llookup
    ldr     ip, [r0, #4]
    ldr     r0, =0x706c7374
    cmp     ip, r0
    bne     .Lrestore
    ldr     ip, [r9, #0x28]
    ldrh    ip, [ip, #0x32]
    cmp     r3, ip
    bhs     .Lrestore
    add     r0, r9, r1, lsl #2
    ldr     r0, [r0, #0x2fc]
    cmp     r0, #0
    beq     .Lrestore
    tst     r2, #255
    subne   r3, ip, r3
    subne   r3, r3, #1
    add     r0, r0, r3, lsl #2
    ldr     r0, [r0, #16]
    bx      lr
.Lrestore:
    mov     r0, r9
.Llookup:
    ldr     pc, =0x9c838
.ltorg
.size ipod55g_queue_entry, .-ipod55g_queue_entry

/* 939d8: r0 is a non-null accepted entry. The optional insertion
 * position r2 is always zero, so 10f49c returns true. Keep the
 * source-owner and destination checks, then run Apple's full clone. */
.global ipod55g_queue_append
.type ipod55g_queue_append,%function
ipod55g_queue_append:
    ldr     ip, [r0]
    cmp     ip, #0
    cmpne   r1, #0
    ldrne   pc, =0x104edc
    mov     r0, #0
    bx      lr
.ltorg
.size ipod55g_queue_append, .-ipod55g_queue_append

/* 105054: the clone's 'apli' notification, with r3 and [sp] zero.
 * Use exactly b2bc4's frame, including callback context at [sp]. Leave
 * nested dispatch, generation changes and removal cleanup to Apple. */
.global ipod55g_queue_notify
.type ipod55g_queue_notify,%function
ipod55g_queue_notify:
    cmp     r0, #0
    beq     .Lnotify
    ldr     ip, [r0]
    ldr     r3, =0x4d536e64
    cmp     ip, r3
    mov     r3, #0
    ldreq   ip, [r0, #4]
    cmpeq   ip, #0
    bne     .Lnotify
    ldr     ip, [r0, #0x18]
    cmp     ip, #1
    beq     .Lstart
    cmp     ip, #2
    bne     .Lnotify
.Lstart:
    push    {r3-r11, lr}
    mov     r4, r0
    mov     r6, ip
    mov     r8, r1
    mov     r9, r2
    mov     r10, #0
    mov     r11, #0
    add     r1, r4, #8
    ldmia   r1, {r0, r7}
    add     r0, r0, #1
    str     r0, [r1]
.Lnext:
    /* A callback can change the array. Check it anew on every step. */
    ldr     r0, [r4, #0x10]
    ldr     ip, =0x61726179
    cmp     r0, ip
    ldreq   r0, [r4, #0x14]
    cmpeq   r0, #8
    bne     .Lslow
    ldr     r0, [r4, #0x18]
    cmp     r0, r6
    blo     .Lslow
    ldr     r0, [r4, #0x28]
    ldr     r0, [r0]
    add     r5, r0, r6, lsl #3
    subs    r5, r5, #8
    beq     .Lslow
    ldrb    r0, [r5, #4]
    cmp     r0, #0
    bne     .Lslow
    ldr     r0, [r5]
    cmp     r0, #0
    beq     .Lslow
    ldr     r2, [r0]
    ldr     ip, =0x4d526376
    cmp     r2, ip
    ldreq   r2, [r0, #4]
    cmpeq   r2, #0
    bne     .Lslow
    ldr     ip, [r0, #0x30]
    cmp     ip, #0
    beq     .Lslow
    /* The final delivery always goes through Apple's return path. */
    cmp     r6, #1
    ldreq   pc, =0xb2c54
    ldr     r3, [r0, #0x34]
    str     r3, [sp]
    mov     r0, r8
    mov     r1, r9
    mov     r2, #0
    mov     r3, #0
    mov     lr, pc
    bx      ip
    sub     r6, r6, #1
    b       .Lnext
.Lslow:
    ldr     pc, =0xb2c14
.Lnotify:
    ldr     pc, =0xb2bc4
.ltorg
.size ipod55g_queue_notify, .-ipod55g_queue_notify
.global ipod55g_queue_end
ipod55g_queue_end:
