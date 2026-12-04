/* Monochrome 4G 4.3.1.1, r51: two stateless shortcuts in front of existing
 * overlays. When the short path does not apply, the queue check runs r36's
 * ipod4g_playlist_invalidate and the index check runs the r32 complete
 * helper, each with its original arguments. r33's album_index_accept at
 * 0x38e140 stays in the image but is no longer reached.
 */
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* 0x53478 replacement entry: r0 = queue. Native 0x53d7c owns four 39-word
 * sort-cache arrays at +0x12c/+0x1c8/+0x264/+0x300 (index 0 is never used or
 * cleared) and four special slots at +0x39c..+0x3a8. Queue construction
 * invalidates once per inserted song, normally with every owned slot empty.
 *
 * Read all 156 owned words. When none is set, the pinned routine and its five
 * unconditional native calls perform no release and no store and return the
 * final empty slot, zero. Any nonzero word, including one written by another
 * owner during this scan, runs that routine unchanged from its beginning, so
 * its ascending volatile reads and release callbacks keep their order.
 * Index-zero words are skipped exactly as native 0x53d7c rejects index zero.
 */
.macro scan_array
    add r1, r1, #4                      /* this array's unused index 0 */
    .rept 6
    ldmia r1!, {r3, r4, r5, r6, r12, lr}
    orr r2, r2, r3
    orr r2, r2, r4
    orr r2, r2, r5
    orr r2, r2, r6
    orr r2, r2, r12
    orr r2, r2, lr
    .endr
    ldmia r1!, {r3, r4}                 /* indexes 37 and 38 */
    orr r2, r2, r3
    orr r2, r2, r4
.endm

.global tuning_playlist_invalidate
.type tuning_playlist_invalidate, %function
tuning_playlist_invalidate:
    push {r4, r5, r6, lr}
    add r1, r0, #0x12c
    mov r2, #0
    scan_array
    scan_array
    scan_array
    scan_array
    ldmia r1, {r3, r4, r5, r6}          /* +0x39c, +0x3a0, +0x3a4, +0x3a8 */
    orr r2, r2, r3
    orr r2, r2, r4
    orr r2, r2, r5
    orrs r2, r2, r6
    pop {r4, r5, r6, lr}
    ldrne pc, 1f                        /* r0 still holds the queue */
    mov r0, #0
    bx lr
1:  .word 0x38e328                      /* pinned ipod4g_playlist_invalidate */
.size tuning_playlist_invalidate, . - tuning_playlist_invalidate

/* 0x4a450 replacement entry, same frame as the pinned album_index_accept:
 * r11 = native selector, r6+0x20 = accepted track, original sp+8 = name
 * length in UTF-16 units and original sp+0x214 = name.
 *
 * letters_track_group gives a host sort initial priority for Albums (6),
 * Artists (7) and Composers (24); Genres (9) and playlist-entry names (5)
 * have none. Without a hint, a name whose first unit is ASCII A-Z/a-z groups
 * under that capital letter. Extend the r33 Albums shortcut to all five
 * selectors the native builder passes here. The builder has already copied
 * the name to its own buffer at sp+0x16; the unit is read as two bytes. Other
 * names, empty names and non-letters use the complete helper.
 */
.global tuning_index_accept
.type tuning_index_accept, %function
tuning_index_accept:
    push {r0-r3, r12, lr}
    ldr r0, [r6, #0x20]
    cmp r11, #6
    ldrbeq r0, [r0, #0xfd]
    beq 4f
    cmp r11, #7
    ldrbeq r0, [r0, #0xfc]
    beq 4f
    cmp r11, #24
    movne r0, #0
    ldrbeq r0, [r0, #0xfe]
4:
    cmp r0, #0
    ldrne pc, 3f                        /* host initial */
    ldr r1, [sp, #32]
    cmp r1, #0
    beq 1f
    ldr r1, [sp, #0x22c]
    ldrb r0, [r1]
    ldrb r1, [r1, #1]
    orr r0, r0, r1, lsl #8
    orr r1, r0, #32
    sub r1, r1, #97
    cmp r1, #25
    bicls r0, r0, #32
    ldrls pc, 3f                        /* ASCII letter */
1:
    pop {r0-r3, r12, lr}
    ldr pc, 2f
2:  .word 0x35ca48                      /* pinned letters_index_accept */
3:  .word 0x35ca64                      /* its cache write, restore and return */
.size tuning_index_accept, . - tuning_index_accept
