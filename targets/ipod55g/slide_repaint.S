/* 25.1.3. At 202f80 the active slide holds the drawing lock and has
 * finished its snapshots. A window update can arrive before an overdue
 * timer event. Refresh only the horizontal destination coordinates.
 * Always run 202d0c exactly once, even if the position did not change. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4

.global ipod55g_slide_repaint
.type ipod55g_slide_repaint,%function
ipod55g_slide_repaint:
    push    {r4-r8, lr}
    mov     r4, r0
    ldr     r1, [r4, #0xe4]
    cmp     r1, #0
    ldrne   r1, [r4, #0x108]
    cmpne   r1, #0
    beq     .Ldraw
    ldrb    r1, [r4, #0x178]
    cmp     r1, #0
    ldrbeq  r1, [r4, #0x132]
    cmpeq   r1, #0
    bne     .Ldraw

    /* Only ordinary 320px, 300ms horizontal pushes, no pinned layer.
     * 2027bc and 2027f0 set r5's multiplier to +1 and -1 respectively. */
    ldrh    r1, [r4, #0xa4]
    cmp     r1, #1
    bhi     .Ldraw
    ldr     r5, [r4, #0xa8]
    rsb     r1, r1, #0
    orr     r1, r1, #1
    cmp     r5, r1
    ldreq   r1, [r4, #0xac]
    cmpeq   r1, #320
    ldreq   r1, [r4, #0xb8]
    cmpeq   r1, #300
    bne     .Ldraw

    /* The output clip at 134+34 must cover the full slide. Require
     * the standard origins and a still contiguous pair of live frames. */
    ldr     r1, [r4, #0x168]
    ldr     r2, [r4, #0x58]
    cmp     r1, r2
    bgt     .Ldraw
    ldr     r1, [r4, #0x170]
    ldr     r2, [r4, #0x60]
    cmp     r1, r2
    blt     .Ldraw
    ldr     r1, [r4, #0x16c]
    cmp     r1, #0
    ldreq   r1, [r4, #0x174]
    cmpeq   r1, #320
    ldreq   r1, [r4, #0xfc]
    cmpeq   r1, #0
    ldreq   r1, [r4, #0x104]
    cmpeq   r1, #320
    ldreq   r1, [r4, #0x110]
    cmpeq   r1, #0
    ldreq   r1, [r4, #0x118]
    cmpeq   r1, #320
    bne     .Ldraw
    mov     r6, #320
    mul     r7, r5, r6
    rsb     r7, r7, #0
    ldr     r1, [r4, #0x120]
    cmp     r1, r7
    add     r2, r7, #320
    ldreq   r1, [r4, #0x128]
    cmpeq   r1, r2
    bne     .Ldraw
    ldr     r8, [r4, #0x1c8]
    add     r1, r8, #320
    ldr     r2, [r4, #0x1d0]
    cmp     r1, r2
    add     r1, r8, r7
    ldreq   r2, [r4, #0x21c]
    cmpeq   r1, r2
    add     r1, r1, #320
    ldreq   r2, [r4, #0x224]
    cmpeq   r1, r2
    bne     .Ldraw

    /* Match 202ae0: subtract in microseconds with wrapping, truncate
     * to milliseconds, then index the native 257-entry easing table. */
    ldr     ip, =0xa0b10
    mov     lr, pc
    bx      ip
    ldr     r1, [r4, #0xb4]
    sub     r0, r0, r1
    ldr     r1, =300000
    cmp     r0, r1
    bhs     .Ldraw
    mov     r1, #1000
    ldr     ip, =0x82694
    mov     lr, pc
    bx      ip
    lsl     r0, r0, #8
    mov     r1, #300
    ldr     ip, =0x82694
    mov     lr, pc
    bx      ip
    ldr     r1, =0x500d34
    add     r1, r1, r0, lsl #1
    ldrh    r0, [r1]
    /* floor(320 * ease / 256), rounded out to an even pixel at 202a10. */
    add     r0, r0, r0, lsl #2
    lsr     r0, r0, #2
    add     r0, r0, #1
    bic     r0, r0, #1
    cmp     r0, #320
    bhs     .Ldraw
    mul     r1, r8, r5
    cmp     r0, r1
    bls     .Ldraw
    mul     r1, r0, r5
    add     r2, r1, #320
    str     r1, [r4, #0x1c8]
    str     r2, [r4, #0x1d0]
    add     r1, r1, r7
    add     r2, r2, r7
    str     r1, [r4, #0x21c]
    str     r2, [r4, #0x224]
.Ldraw:
    mov     r0, r4
    pop     {r4-r8, lr}
    ldr     pc, =0x202d0c
.ltorg
.size ipod55g_slide_repaint, .-ipod55g_slide_repaint
.global ipod55g_slide_repaint_end
ipod55g_slide_repaint_end:
