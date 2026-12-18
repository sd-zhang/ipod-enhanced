/* 5.5G 1.3, r20: empty-cache check in front of ipod55g_playlist_invalidate.
 *
 * Native 0x1137c4 invalidates 48 sort indexes after every queue insertion.
 * Index N owns one word in each of five 49-word arrays at queue +0x174,
 * +0x238, +0x2fc, +0x3c0 and +0x494; indexes 6, 7, 9 and 24 also own
 * +0x488, +0x484, +0x48c and +0x490. Index zero is never used or cleared.
 *
 * Read all 244 owned words. When none is set, the r9 helper and its five
 * unconditional native calls release and store nothing and return the final
 * empty slot, zero. Any nonzero word runs that helper unchanged from its
 * beginning, so its ascending volatile reads, destructor order and callbacks
 * that populate later slots are retained. No state is kept between calls.
 */
.syntax unified
.arch armv4t
.arm
.text
.balign 4

.macro scan_array
    add r1, r1, #4                      /* this array's unused index 0 */
    /* r44 reads the same slots in four consecutive groups of twelve. */
    .rept 4
    ldmia r1!, {r0, r3-r12, lr}
    orr r2, r2, r0
    orr r2, r2, r3
    orr r2, r2, r4
    orr r2, r2, r5
    orr r2, r2, r6
    orr r2, r2, r7
    orr r2, r2, r8
    orr r2, r2, r9
    orr r2, r2, r10
    orr r2, r2, r11
    orr r2, r2, r12
    orr r2, r2, lr
    .endr
.endm

.global ipod55g_playlist_scan
.global ipod55g_wide_scan
.type ipod55g_playlist_scan, %function
ipod55g_wide_scan:
ipod55g_playlist_scan:
    push {r0, r4-r11, lr}
    add r1, r0, #0x174
    mov r2, #0
    scan_array                          /* +0x174 */
    scan_array                          /* +0x238 */
    scan_array                          /* +0x2fc */
    scan_array                          /* +0x3c0 */
    ldmia r1!, {r3, r4, r5, r6}         /* +0x484, +0x488, +0x48c, +0x490 */
    orr r2, r2, r3
    orr r2, r2, r4
    orr r2, r2, r5
    orr r2, r2, r6
    scan_array                          /* +0x494 */
    cmp r2, #0
    pop {r0, r4-r11, lr}
    bne ipod55g_playlist_invalidate     /* original queue restored */
    mov r0, #0
    bx lr
.size ipod55g_playlist_scan, . - ipod55g_playlist_scan
