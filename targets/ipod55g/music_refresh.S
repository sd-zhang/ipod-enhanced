/* 25.1.3. Bound repeated Music bitmap invalidations to one opening.
 * Only the main dispatch loop owns this state. Values saved from objects
 * are comparison keys only, never dereferenced on a subsequent dispatch. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4
.global ipod55g_refresh_dispatch
.global ipod55g_refresh_select
.global ipod55g_refresh_same
.global ipod55g_refresh_end

.equ FRAME, 0
.equ KIND, 4
.equ SERIAL, 8
.equ OWNER, 12
.equ START, 16
.equ LAST, 20
.equ KEYS, 24

/* 151714 saves LR at sp+60. Preserve the displaced load and flags.
 * Each intervening message breaks adjacency, including other MsgS
 * targets. A timer breaks the streak but the next MsgS can start a
 * new one. Window updates, input or a changed dispatch frame disarm. */
ipod55g_refresh_dispatch:
    ldr     r1, [sp, #20]
    push    {r0-r3, ip, lr}
    mrs     ip, cpsr
    ldr     r0, [sp, #84]
    ldr     r2, =0x16b0a4
    cmp     r0, r2
    bne     .Lresume
    ldr     r0, =ipod55g_refresh_state
    add     r2, sp, #24
    ldr     r3, [r0, #FRAME]
    cmp     r2, r3
    bne     .Ldisarm
    ldr     r3, =0x4d736753
    cmp     r1, r3
    beq     .Lrecord
    ldr     r3, =0x74696d65
    cmp     r1, r3
    beq     .Lrecord
.Ldisarm:
    mov     r3, #0
    str     r3, [r0, #OWNER]
.Lrecord:
    str     r2, [r0, #FRAME]
    str     r1, [r0, #KIND]
    ldr     r2, [r0, #SERIAL]
    add     r2, r2, #1
    str     r2, [r0, #SERIAL]
.Lresume:
    msr     cpsr_f, ip
    pop     {r0-r3, ip, lr}
    ldr     pc, =0x151750

/* Successful key-up selection. Tail call Apple's entire first refresh. */
ipod55g_refresh_select:
    ldr     r1, =ipod55g_refresh_state
    ldr     r2, [r1, #FRAME]
    sub     r2, r2, sp
    cmp     r2, #0x4000
    bhi     .Lselected
    ldr     r2, [r1, #KIND]
    ldr     r3, =0x6b557020
    cmp     r2, r3
    bne     .Lselected
    ldr     r2, =0x60005010
    ldr     r2, [r2]
    str     r2, [r1, #START]
    mov     r2, #0
    str     r2, [r1, #LAST]
    str     r0, [r1, #OWNER]
.Lselected:
    ldr     pc, =0x1ea6f8

/* BEQ at 1ea760. Apple already compared rank and both ID words.
 * Only the 63800026 call site qualifies. Leave list notifications,
 * display reconciliation and the timer on the common native path. */
ipod55g_refresh_same:
    ldr     ip, =ipod55g_refresh_state
    ldr     r0, [ip, #OWNER]
    cmp     r0, r4
    bne     .Lpaint
    ldr     r0, [ip, #FRAME]
    sub     r0, r0, sp
    cmp     r0, #0x4000
    bhi     .Lpaint
    ldr     r0, [sp, #68]
    ldr     r1, =0x1ecfd0
    cmp     r0, r1
    bne     .Lbreak
    ldr     r0, [ip, #KIND]
    ldr     r1, =0x4d736753
    cmp     r0, r1
    bne     .Lbreak
    ldr     r0, =0x60005010
    ldr     r0, [r0]
    ldr     r1, [ip, #START]
    sub     r1, r0, r1
    ldr     r2, =500000
    cmp     r1, r2
    bhs     .Lexpire
    cmp     r5, #0
    blt     .Lbreak
    ldr     r1, [r4, #0x20]
    ldrb    r2, [r1, #0x18]
    cmp     r2, #0
    bne     .Lbreak
    ldr     r2, [r1, #4]
    cmp     r2, #0
    beq     .Lbreak
    ldr     r3, [r4, #4]
    cmp     r3, #0
    beq     .Lbreak
    push    {r4-r7}
    ldr     r4, [r3]
    ldr     r6, =0x67677c
    cmp     r4, r6
    bne     .Lother
    ldr     r4, [r3, #4]
    ldr     r6, [r3, #8]
    ldr     r7, [ip, #SERIAL]
    /* Snapshot manager, queue, vector, count, rank, cells, serial and ID.
     * The saved serial is the required NEXT serial (wrap is intentional). */
    push    {r1-r9}
    ldr     r1, [ip, #LAST]
    cmp     r1, #0
    beq     .Lremember
    sub     r1, r0, r1
    ldr     r2, =60000
    cmp     r1, r2
    bhi     .Lremember
    add     r1, ip, #KEYS
    mov     r2, sp
    add     r3, sp, #36
.Lcompare:
    ldr     r4, [r1], #4
    ldr     r6, [r2], #4
    cmp     r4, r6
    bne     .Lremember
    cmp     r2, r3
    blo     .Lcompare
    add     sp, sp, #36
    str     r0, [ip, #LAST]
    add     r7, r7, #1
    str     r7, [ip, #(KEYS+24)]
    pop     {r4-r7}
    ldr     pc, =0x1ea9c4
.Lremember:
    pop     {r1-r9}
    str     r0, [ip, #LAST]
    add     r7, r7, #1
    add     r0, ip, #KEYS
    stm     r0, {r1-r9}
.Lother:
    pop     {r4-r7}
.Lpaint:
    ldr     pc, =0x1ea98c
.Lexpire:
    mov     r0, #0
    str     r0, [ip, #OWNER]
.Lbreak:
    mov     r0, #0
    str     r0, [ip, #LAST]
    b       .Lpaint
.ltorg
ipod55g_refresh_end:

.bss
.balign 4
.global ipod55g_refresh_state
ipod55g_refresh_state:
    .space KEYS+36
