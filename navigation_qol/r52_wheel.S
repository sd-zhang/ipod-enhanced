/* 4G r51 ARMv4T hooks. Each halfword has one writer. No retained widget,
 * timer or event pointers. A new contact cannot erase an unobserved lift. */
.syntax unified
.arm
.equ DECODED, 0                  /* wheel IRQ, actual touched -> up edges */
.equ PRODUCED, 2                 /* input task */
.equ CONSUMED, 4                 /* UI task */
.equ ARMED, 6                    /* UI task, only while Quick Scroll is live */

.bss
.balign 4
.type contact, %object
contact:
    .space 8
.size contact, . - contact
.text

.macro entry name
    .global \name
    .type \name, %function
\name:
.endm

/* EQ branch replaces the no-contact store. r0 is replaced at 149680 and
 * LR was saved at 14963c. Keep r1 (registers), r2 (zero), r3 (state) and
 * ip (motion threshold) intact. The remaining EQ instructions need Z set.
 * No calls, UI memory, notification or stack access in the interrupt. */
entry wheel_lift_irq
    ldr     lr, [r3, #0x24]
    str     r2, [r3, #0x24]
    tst     lr, #0x40000000
    ldrne   r0, =contact
    ldrhne  lr, [r0, #DECODED]
    addne   lr, lr, #1
    strhne  lr, [r0, #DECODED]
    cmp     r2, #0
    b       decode_continue

/* Sample the edge before the two positions. After a lift the newest
 * position (possibly a fresh contact) becomes the baseline, never a delta.
 * While active, discard only unconsumed primary-wheel travel from the old
 * stroke. Keep notification ownership. Request the usual lazy Weel event
 * if none is pending. Its rejection paths still drain the native flag. */
entry wheel_produce
    ldr     ip, =contact
    ldrh    r0, [ip, #DECODED]
    ldrh    r1, [ip, #PRODUCED]
    cmp     r0, r1
    ldmia   r4, {r1, r4}
    beq     motion_continue
    ldrh    r2, [ip, #ARMED]
    cmp     r2, #0
    ldrne   r1, [r5, #8]
    strne   r1, [r5, #12]
    strh    r0, [ip, #PRODUCED]
    beq     motion_finish
    ldr     r1, [r5, #16]
    cmp     r1, #0
    bleq    wheel_notify
    b       motion_finish

/* At 866d4 the native lazy reader has captured the event once. Cancel
 * before acceleration, so coalesced movement from the new touch starts
 * with clean displacement and remainder. A release by itself has raw 0. */
entry wheel_accelerate
    ldr     ip, =contact
    ldrh    r3, [ip, #PRODUCED]
    ldrh    ip, [ip, #CONSUMED]
    cmp     r3, ip
    beq     accelerate
    push    {r0, r1, r2, lr}
    mov     r0, r4
    bl      consume_lift
    pop     {r0, r1, r2, lr}
    b       accelerate

/* Both r51 handlers return handled iff mode is live. Publish this after
 * the decision, then check for a lift racing first entry. In that case
 * no notification was necessary and we are already on the UI task. */
entry wheel_dispatch
    push    {r4, lr}
    mov     r4, r0
    bl      fast_wheel
    cmp     r0, #0
    popeq   {r4, pc}
    ldr     ip, =contact
    strh    r0, [ip, #ARMED]
    ldrh    r3, [ip, #PRODUCED]
    ldrh    ip, [ip, #CONSUMED]
    cmp     r3, ip
    popeq   {r4, pc}
    mov     r0, r4
    bl      consume_lift
    mov     r0, #1
    pop     {r4, pc}

/* r0 = list, r3 = producer snapshot. close_letters also resets a partial
 * stroke when the marker is inactive. Never retain the accelerator. */
consume_lift:
    ldr     ip, =contact
    strh    r3, [ip, #CONSUMED]
    ldr     r1, [r0, #0xe4]
    cmp     r1, #0
    bxeq    lr
    ldr     r2, [r1, #0x2c]
    ldr     ip, =0x4c545234
    cmp     r2, ip
    bxne    lr
    mov     r2, #1
    b       close_letters

/* Existing timeout, key, hide, paint recovery and teardown paths. */
entry wheel_disarm
    str     r7, [r6, #0x5c]
    ldr     ip, =contact
    strh    r7, [ip, #ARMED]
    b       close_continue

entry wheel_destroy
    str     r0, [r5, #0x2c]
    ldr     ip, [r5, #0x5c]
    cmp     ip, #0
    ldrne   ip, =contact
    strhne  r0, [ip, #ARMED]
    b       destroy_continue
