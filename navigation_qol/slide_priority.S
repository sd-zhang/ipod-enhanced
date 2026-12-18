/* 4.3.1.1 entries for slide_priority.c. Registers, flags and stack slots
 * that native code can read afterwards are kept. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* BLNE at e52b8 with the controller in r0. */
.global slide_start_hook
.type slide_start_hook, %function
slide_start_hook:
    push    {r0, lr}
    bl      slide_begin
    pop     {r0, lr}
    ldr     pc, =0xd2c58
.size slide_start_hook, .-slide_start_hook

/* Entry of d3b2c, the only routine that clears an active slide. */
.global slide_stop_hook
.type slide_stop_hook, %function
slide_stop_hook:
    push    {r0, lr}
    bl      slide_end
    pop     {r0, lr}
    push    {r4-r6, lr}
    ldr     pc, =0xd3b30
.size slide_stop_hook, .-slide_stop_hook

/* 7cdec, after a message arrives. The native load sets no flags and 7cdf0
 * compares r4 at once, so the condition flags are free here. */
.global slide_loop_hook
.type slide_loop_hook, %function
slide_loop_hook:
    push    {r0-r3, ip, lr}
    add     r0, sp, #48         /* the message, at the loop's sp+24 */
    bl      slide_idle
    pop     {r0-r3, ip, lr}
    ldr     r4, [r5, #0x20]
    ldr     pc, =0x7cdf0
.size slide_loop_hook, .-slide_loop_hook
.ltorg
