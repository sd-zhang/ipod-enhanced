/* 25.1.3 entries for slide_priority.c. Every register, flag and stack slot
 * the native code can read afterwards is kept. */
.syntax unified
.arch armv4t
.arm
.section .slide_code, "ax", %progbits
.balign 4

/* BLNE at 202cec with the transition in r0. */
.global ipod55g_slide_start
.type ipod55g_slide_start, %function
ipod55g_slide_start:
    push    {r0, lr}
    bl      ipod55g_slide_begin
    pop     {r0, lr}
    ldr     pc, =0x202ea8
.size ipod55g_slide_start, .-ipod55g_slide_start

/* 202100, which every stop enters. */
.global ipod55g_slide_stop
.type ipod55g_slide_stop, %function
ipod55g_slide_stop:
    push    {r0, lr}
    bl      ipod55g_slide_end
    pop     {r0, lr}
    push    {r2-r6, lr}
    ldr     pc, =0x202104
.size ipod55g_slide_stop, .-ipod55g_slide_stop

/* BL in place of the store at 202180 and 203108, with the transition in r4.
 * Both callers have saved lr and reload r0 to r3 before using them. */
.global ipod55g_slide_clear
.type ipod55g_slide_clear, %function
ipod55g_slide_clear:
    mov     r0, r4
    mov     r1, #0
    strb    r1, [r4, #0xb0]
    b       ipod55g_slide_stopped
.size ipod55g_slide_clear, .-ipod55g_slide_clear

/* 15174c, before each message. Continue at the r47 dispatch hook, which
 * replays the displaced load. */
.global ipod55g_slide_dispatch
.type ipod55g_slide_dispatch, %function
ipod55g_slide_dispatch:
    push    {r0-r3, ip, lr}
    mrs     r2, cpsr
    push    {r2, r3}
    add     r0, sp, #52         /* the message, at the loop's sp+20 */
    bl      ipod55g_slide_idle
    pop     {r2, r3}
    msr     cpsr_f, r2
    pop     {r0-r3, ip, lr}
    b       ipod55g_refresh_dispatch
.size ipod55g_slide_dispatch, .-ipod55g_slide_dispatch
.ltorg
/* The bell's only method. */
.global ipod55g_slide_bell
.type ipod55g_slide_bell, %object
ipod55g_slide_bell:
    .word   ipod55g_slide_wake
.size ipod55g_slide_bell, .-ipod55g_slide_bell
.global ipod55g_slide_priority_end
ipod55g_slide_priority_end:
