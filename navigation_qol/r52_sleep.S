.syntax unified
.arm
.text
.p2align 2

.macro entry name
.global \name
.type \name,%function
\name:
.endm

/* Retain gapless_monitor_request's nonlocal early dispatch and the
 * original saved caller frames used by gapless_stage_successor. */
entry sleep_watch
    ldr ip, =sleep_state
    ldr ip, [ip]
    cmp ip, #0
    beq gapless_monitor
    push {r0-r3, ip, lr}
    mov r0, r5
    mov r1, r4
    bl sleep_monitor
    cmp r0, #0
    pop {r0-r3, ip, lr}
    beq gapless_monitor
    mov r0, r6
    bx lr

entry sleep_estimate
    mov r2, #0
    b .Ladvance
entry sleep_terminal
    mov r2, #1
.Ladvance:
    ldr ip, =sleep_state
    ldr ip, [ip]
    cmp ip, #0
    beq auto_advance
    push {r0,lr}
    mov r1, r4
    bl sleep_advance
    cmp r0, #0
    pop {r0,lr}
    beq auto_advance
    bx lr

/* This is the only decoder-side hook. Capture selected cookie before
 * the normal trim/drain and publish only when no handoff is held. */
entry sleep_drain
    ldr ip, =sleep_state
    ldr ip, [ip]
    cmp ip, #0
    beq gapless_drain
    ldr ip, =0x1452f030
    ldr r1, [ip, #8]
    cmp r1, #1
    ldreq r1, [ip, #0x70]
    movne r1, #0
    push {r1, lr}
    bl gapless_drain
    pop {r1, lr}
    ldr ip, =0x1452f030
    ldr ip, [ip, #32]
    cmp ip, #0
    movne r1, #0
    ldr ip, =sleep_state
    str r1, [ip, #4]
    bx lr

entry sleep_unlock
    strb r0, [r5, #0x9b1]
    ldr ip, =sleep_state
    ldr ip, [ip]
    cmp ip, #0
    movne r0, r4
    blne sleep_finish
    mov r0, #0
    b iterator_exit

entry sleep_choice
    ldr ip, =sleep_state
    mov r2, #0
    str r2, [ip]
    b set_timer

entry sleep_stop
#ifdef R61
    ldr ip, =sleep_state
    ldr ip, [ip]
    cmp ip, #0
    beq normal_stop
    push {r0-r2, lr}
    bl sleep_cancel
    pop {r0-r2, lr}
#endif
    ldr ip, =sleep_state
    mov r3, #0
    str r3, [ip]
    str r3, [ip, #20]  /* native expiry handled the pending stop */
    b normal_stop
