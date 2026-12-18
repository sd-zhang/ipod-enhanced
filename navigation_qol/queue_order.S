/* 4.3.1.1 d1f44, under the existing DB lock. Check selector 4 and
 * the exact one-key descriptor (40ca4 compares unsigned entry IDs).
 * Keep the call arguments untouched for Apple's general sort. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4
.global queue_order
.type queue_order,%function
queue_order:
    cmp r7, #4
    bne .Lsort
    ldr ip, [r3, #4]
    push {r4-r6,lr}
    ldr r4, =0x10391f94
    cmp ip, r4
    bne .Lrestore
    ldr r5, [r4]
    cmp r5, #0x8000
    bne .Lrestore
    ldr r5, [r4, #8]
    ldr r6, [r4, #12]
    orrs r5, r5, r6
    bne .Lrestore
    cmp r1, #2
    blo .Lrestore
    cmp r1, #0x10000
    bhs .Lrestore
    mov r4, r0
    add r5, r0, r1, lsl #2
    ldr r6, [r4], #4
    ldr r6, [r6, #16]
.Lnext:
    ldr ip, [r4], #4
    ldr ip, [ip, #16]
    cmp ip, r6
    bls .Lrestore
    mov r6, ip
    cmp r4, r5
    blo .Lnext
    pop {r4-r6,pc}
.Lrestore:
    pop {r4-r6,lr}
.Lsort:
    ldr pc, =0xb2054
.ltorg
.size queue_order, .-queue_order

/* 0x9bd9c always passes mtri and a pointer to its two stack words.
 * For mask (0,0x1000), aa818..aa93c can only set playlist+fe bit 1
 * (masks aaa34..aaa48). No special handling for other receivers.
 * Use c77d4's frame, depth and generation. At the first other slot
 * resume the native loop at that slot. No observer is visited twice. */
.global queue_track_notify
.type queue_track_notify,%function
queue_track_notify:
    push {r1-r11,lr}
    ldr ip, =0x6d747269
    cmp r1, ip
    bne .Lsend
    ldm r3, {r4,r5}
    cmp r4, #0
    cmpeq r5, #0x1000
    bne .Lsend
    ldr r4, [r2,#32]
    cmp r4, #0
    beq .Lsend
    ldr r4, [r0]
    ldr r5, =0x4d536e64
    cmp r4, r5
    ldreq r4, [r0,#4]
    cmpeq r4, #0
    ldreq r4, [r0,#8]
    cmpeq r4, #0
    bne .Lsend
    add r7, r0, #16
    ldm r7, {r4-r6}
    ldr ip, =0x61726179
    cmp r4, ip
    cmpeq r5, #8
    bne .Lsend
    cmp r6, #1
    blt .Lsend
    ldr r5, [r7,#24]
    cmp r5, #0
    ldrne r5, [r5]
    cmpne r5, #0
    beq .Lsend
    mov r4, r0
    ldr r8, [sp,#48]
    mov r9, r1
    mov r10, r2
    mov r11, r3
    ldr r1, [r4,#12]
    str r1, [sp,#8]
    mov r1, #1
    str r1, [r4,#8]
    ldr r2, =0x4d526376
    ldr r3, =0xaa818
    add r5, r5, r6, lsl #3
.Lreceiver:
    ldmdb r5!, {r0,r1}
    cmp r0, #0
    beq .Lresume
    tst r1, #255
    ldreq r1, [r0]
    cmpeq r1, r2
    ldreq r1, [r0,#4]
    cmpeq r1, #0
    ldreq r1, [r0,#48]
    cmpeq r1, r3
    ldreq r1, [r0,#52]
    subeq r0, r0, #0x60
    cmpeq r1, r0
    bne .Lresume
    ldr r1, [r0,#0x120]
    tst r1, #0x1000
    ldrbne r1, [r0,#0xfe]
    orrne r1, r1, #2
    strbne r1, [r0,#0xfe]
    subs r6, r6, #1
    bne .Lreceiver
.Lresume:
    ldr pc, =0xc7894
.Lsend:
    pop {r1-r11,lr}
    ldr pc, =0xc77d4
.ltorg
.size queue_track_notify, .-queue_track_notify
