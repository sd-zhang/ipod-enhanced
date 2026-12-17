/* Apple 25.1.3, BL at ddffc. For selector 4 the 115a7c comparator
 * uses unsigned entry ID (+0x10), then the same ID as a tie breaker.
 * A strict increase is the only case with a unique, already sorted
 * result. Keep the original sort for any other order or descriptor.
 * No swaps or writes until the decision. Keep the caller's string lock. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4
.global ipod55g_sorted_ids
.type ipod55g_sorted_ids,%function
ipod55g_sorted_ids:
    cmp     r7, #4
    bne     .Lsort
    ldr     ip, [r3, #4]
    push    {r4-r6, lr}
    ldr     r4, =0x2aa3e8
    cmp     ip, r4
    bne     .Lrestore
    cmp     r1, #2
    blo     .Lrestore
    ldr     r5, =65535
    cmp     r1, r5
    bhi     .Lrestore
    mov     r4, r0
    add     r5, r0, r1, lsl #2
    ldr     r6, [r4], #4
    ldr     r6, [r6, #16]
.Lnext:
    ldr     ip, [r4], #4
    ldr     ip, [ip, #16]
    cmp     ip, r6
    bls     .Lrestore
    mov     r6, ip
    cmp     r4, r5
    blo     .Lnext
    pop     {r4-r6, pc}
.Lrestore:
    pop     {r4-r6, lr}
.Lsort:
    ldr     pc, =0xadc20
.ltorg
.size ipod55g_sorted_ids, .-ipod55g_sorted_ids
.global ipod55g_sorted_ids_end
ipod55g_sorted_ids_end:
