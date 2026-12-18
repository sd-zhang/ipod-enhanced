/* Music UI in 4.3.1.1, after CMP kind, #0 at e0e80. Keep Apple's
 * panel literals, virtual show for other renderers and return at e0eb0. */
.syntax unified
.arch armv4t
.arm
.section .song_dispatch,"ax",%progbits
.balign 4
    ldr r3, [r0]
    ldrne r1, [pc, #0x1c4]      /* e1054 = 3313 */
    ldreq r1, [pc, #0x1c4]      /* e1058 = 3312 */
    ldr ip, .Lrenderer
    cmp r3, ip
    add lr, pc, #0x10
    ldrne r2, [r3, #0xac]
    addne pc, r3, r2
    push {r4-r6,lr}
    b song_slide
.Lrenderer:
    .word 0x23d7c

.section .song_slide,"ax",%progbits
.balign 4
.global song_slide
.type song_slide,%function
song_slide:
    /* Stock d0810 -> d074c. Lookup may construct the panel, so read
     * the controller once, after lookup. Use Apple's existing stack. */
    mov r5, r0
    mov r2, r1
    ldr r1, [r0, #0x18]
    bl slide_lookup
    movs r4, r0
    popeq {r4-r6,pc}
    ldr r6, [r4, #0x10]
    ldr r0, [r5, #0xdc]
    cmp r0, #0
    beq slide_show
    ldrb r1, [r0, #0x98]
    cmp r1, #0
    ldrne r1, [r0, #0xf0]
    cmpne r1, #0
    /* Inactive or missing destination leaves r1 zero. A hidden panel
     * (bit 12) always needs Apple's normal switch, with just one scan. */
    ldrhne r1, [r1, #0x1c]
    subne r1, r1, #0x2600
    cmp r1, #0x26
    ldreq r1, [r4, #0x20]
    tsteq r1, #0x1000
    bne slide_normal

    /* As at d0788, ask the parent for its first visible child. Both
     * children can have visible flags on the first reveal. On a match
     * continue at d07f4 to deliver show once. Otherwise let Apple cancel
     * and query again since cancellation can change the visible child. */
    ldr r1, [r6]
    mov r0, r6
    ldr r2, [r1, #0xe4]
    add ip, r2, r1
    mov r2, #0x800
    mov r1, #0x1800
    mov lr, pc
    mov pc, ip
    cmp r0, r4
    beq slide_apply
    b slide_normal
.size song_slide, .-song_slide
