/* 25.1.3. Leave allocation, free lists and all cache writes to Apple. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* a8f84: clear one fixed-pool slot. r5 holds the return pointer.
 * The allocator restores r0 from r5 immediately after the call. */
.global ipod55g_clear_slot
.type ipod55g_clear_slot,%function
ipod55g_clear_slot:
    cmp     r1, #64
    bne     .Lclear
    tst     r0, #3
    bne     .Lclear
    mov     r1, #0
    mov     r2, #0
    mov     r3, #0
    mov     ip, #0
    .rept   4
    stmia   r0!, {r1-r3, ip}
    .endr
    bx      lr
.Lclear:
    ldr     pc, =0xa7ed0
.ltorg
.size ipod55g_clear_slot, .-ipod55g_clear_slot

/* 93994: the filtered copy tests the per-entry cache. As at 1142b0
 * and 1145cc, a zero first read needs the full predicate, and a hit
 * only matches if the second read is exactly one. */
.global ipod55g_cached_match
.type ipod55g_cached_match,%function
ipod55g_cached_match:
    ldrb    ip, [r1, #0x1c]
    cmp     ip, #0
    bne     .Lcached
    /* The source in r2 is r9 at 9398c. A null source sets the loop
     * bound to zero at 938a8..938b4, so it cannot reach this call.
     * Recreate 1142a8's frame and enter its non-null predicate body. */
    push    {r1-r9, lr}
    mov     r5, r0
    mov     r7, r2
    mov     r4, r1
    ldr     pc, =0x1142d8
.Lcached:
    ldrb    r0, [r1, #0x1c]
    cmp     r0, #1
    bne     ipod55g_album_miss
    bx      lr
.ltorg
.size ipod55g_cached_match, .-ipod55g_cached_match
.global ipod55g_start_end
ipod55g_start_end:
