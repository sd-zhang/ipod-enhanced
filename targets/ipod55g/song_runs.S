/* Only the filtered-copy BL and first rank lookup in 25.1.3. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4
.global ipod55g_songs_append
.type ipod55g_songs_append,%function
ipod55g_songs_append:
    ldr     ip, [sp, #0x24]
    cmp     ip, #5
    bne     ipod55g_queue_append
    /* Two header cells precede song 1. Try after the first native
     * insert, then after each native refill (songs 24, 49, ...).
     * Unsigned x * inverse(25) <= floor(UINT_MAX/25) iff 25 divides x. */
    add     r2, r4, #1
    ldr     ip, =0xc28f5c29
    mul     r3, ip, r2
    ldr     ip, =0x0a3d70a3
    cmp     r3, ip
    cmphi   r4, #1
    mov     r2, #0
    mov     r3, #0
    bhi     ipod55g_queue_append
    ldr     ip, [sp, #0x4c]
    ldr     r2, =0x1961b4
    cmp     ip, r2
    mov     r2, #0
    bne     ipod55g_queue_append
    /* 9388c calls with r0=r5, r1=destination, r2=r3=0. */
    mov     r0, sp
    push    {r1,lr}
    mov     r1, r5
    mov     r2, r8
    mov     r3, r4
    bl      ipod55g_song_run
    pop     {r1,lr}
    cmp     r0, #0
    beq     .Lordinary
    /* Resume at the loop bound check after exactly n accepted rows. */
    add     r4, r4, r0
    add     r8, r8, r0
    ldr     pc, =0x93a00
.Lordinary:
    mov     r0, r5
    mov     r2, #0
    mov     r3, #0
    b       ipod55g_queue_append
.ltorg
.size ipod55g_songs_append, .-ipod55g_songs_append

/* 196218: fp is the pending shuffle flag. sp+40 holds the requested
 * source rank, which can differ from the final rank. */
.global ipod55g_song_rank
.type ipod55g_song_rank,%function
ipod55g_song_rank:
    cmp     fp, #0
    cmpeq   r1, #1
    ldrne   pc, =0x9e57c
    ldr     r3, [sp, #40]
    b       ipod55g_forward_rank
.ltorg
.size ipod55g_song_rank, .-ipod55g_song_rank
