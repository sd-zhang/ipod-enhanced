.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* The Albums builder calls 9c8e4, which calls 9c838 when there are no
 * folders. Reuse its materialized forward vector only for that case.
 * An absent vector must still go through native lazy construction. */
.global albums_lookup
.type albums_lookup,%function
albums_lookup:
    cmp r1, #6
    cmpeq r2, #0
    bne .Llookup_native
    ldr ip, [r0, #4]
    ldr r2, 1f
    cmp ip, r2
    mov r2, #0
    bne .Llookup_native
    ldr ip, [r0, #0x28]
    ldrh r2, [ip, #0x30]
    cmp r2, #0
    mov r2, #0
    bne .Llookup_native
    ldrh ip, [ip, #0x32]
    cmp r3, ip
    bhs .Llookup_native
    ldr ip, [r0, #0x314]
    cmp ip, #0
    addne ip, ip, r3, lsl #2
    ldrne r0, [ip, #0x10]
    bxne lr
.Llookup_native:
    ldr pc, 2f
1:  .word 0x706c7374
2:  .word 0x9c8e4
.size albums_lookup, .-albums_lookup

/* d0b94 compares two equal-length UTF-16 names for equality only. Keep
 * the initial collation setup, all other indexes, and every nonidentical
 * pair on the native path. Preserve all five arguments on fallback. */
.global albums_compare
.type albums_compare,%function
albums_compare:
    ldr ip, [sp, #0x3c]
    cmp ip, #6
    bne .Lcompare_native
    ldr ip, 1f
    ldr ip, [ip]
    cmp ip, #0
    cmpne r2, #0
    beq .Lcompare_native
    push {r4, r5}
    lsl ip, r2, #1
.Lcompare_unit:
    sub ip, ip, #2
    ldrh r4, [r1, ip]
    ldrh r5, [r3, ip]
    cmp r4, r5
    bne .Lcompare_different
    cmp ip, #0
    bne .Lcompare_unit
    pop {r4, r5}
    mov r0, #0
    bx lr
.Lcompare_different:
    pop {r4, r5}
.Lcompare_native:
    ldr pc, 2f
1:  .word 0x1081e078
2:  .word 0x91c7c
.size albums_compare, .-albums_compare

/* cc894 runs with the database locked and the output allocated. Only
 * forward selector 6 can borrow the album vector. Keep both original
 * publication and the shared disc footer on the way out. */
.global album_scan_hook
.type album_scan_hook,%function
album_scan_hook:
    ldr r0, [sp, #16]
    cmp r0, #6
    ldreq r0, [sp, #12]
    cmpeq r0, #0
    cmpeq r5, #0
    bne .Lstock_scan
    ldr r0, [sp, #24]
    ldr r1, [sp, #20]
    mov r2, fp
    ldr r3, [sp, #8]
    bl album_scan
    cmp r0, #0
    blt .Lstock_scan
    mov r8, r0
    ldr pc, 1f
.Lstock_scan:
    mov r7, #0
    ldr pc, 2f
1:  .word 0xcc958
2:  .word 0xcc898
.size album_scan_hook, .-album_scan_hook

/* Recreate 1142a8's saved frame and live registers for the part after
 * the text filters. Apple still decides compilation, folder, media type,
 * source and other per-entry conditions. Its epilogue restores this frame. */
.global album_entry_tail
.type album_entry_tail,%function
album_entry_tail:
    push {r1-r9, lr}
    mov r5, r0
    mov r4, r1
    mov r7, r2
    mov r6, #2
    ldr pc, 1f
1:  .word 0x11443c
.size album_entry_tail, .-album_entry_tail

/* r0 is the database, r8 the filtered count, and fp the unpublished index. */
.global discs_finish_index_hook
.type discs_finish_index_hook,%function
discs_finish_index_hook:
    push {r0-r3, ip, lr}
    ldr r0, [sp, #48]
    mov r1, fp
    mov r2, r8
    bl discs_index_finish
    pop {r0-r3, ip, lr}
    ldr pc, 1f
1:  .word 0xb9f20
.size discs_finish_index_hook, .-discs_finish_index_hook

/* Both wheel directions keep r0 as the old selection. The previous path
 * also consumes the first selectable row in r2. */
.global discs_previous_hook
.type discs_previous_hook,%function
discs_previous_hook:
    push {r0-r3, ip, lr}
    mov r1, r0
    mov r0, r4
    rsb r2, r5, #0
    add r3, sp, #8
    bl discs_step
    str r0, [sp, #4]
    pop {r0-r3, ip, lr}
    ldr pc, 2f
2:  .word 0x23a16c
.size discs_previous_hook, .-discs_previous_hook

.global discs_next_hook
.type discs_next_hook,%function
discs_next_hook:
    push {r0-r3, ip, lr}
    mov r1, r0
    mov r0, r4
    mov r2, r6
    mov r3, #0
    bl discs_step
    str r0, [sp, #4]
    pop {r0-r3, ip, lr}
    ldr pc, 3f
3:  .word 0x23a368
.size discs_next_hook, .-discs_next_hook

/* Replaces ldreq in the wrap arm. The following movne/subne use Z. */
.global discs_forward_wrap_hook
.type discs_forward_wrap_hook,%function
discs_forward_wrap_hook:
    push {r0-r3, ip, lr}
    mov r0, r4
    bl discs_first_selectable
    str r0, [sp, #4]
    pop {r0-r3, ip, lr}
    cmp r0, r0
    ldr pc, 4f
4:  .word 0x23a380
.size discs_forward_wrap_hook, .-discs_forward_wrap_hook

/* The base row rectangle is on the native stack. Replay mul before the
 * standard translation, even when there was no heading above the song. */
.global discs_reveal_hook
.type discs_reveal_hook,%function
discs_reveal_hook:
    push {r0-r3, ip, lr}
    mov r3, r0
    mov r2, r1
    add r1, sp, #24
    mov r0, r4
    bl discs_reveal_heading
    pop {r0-r3, ip, lr}
    mul r2, r0, r1
    ldr pc, 5f
5:  .word 0x23a664
.size discs_reveal_hook, .-discs_reveal_hook
