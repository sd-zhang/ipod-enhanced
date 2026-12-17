/* iPod 25.1.3 only. Enter by B from the matching raster loop. No new
 * stack, mutable state, scheduling or invalidation. The native prologues
 * already saved r4-r11 and lr in the copy and glyph loops. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* RAM rows span 2..160 words, embedded bitmaps 8..160 words.
 * Keep the separate bitmap pitch out of the slide loop. */
.macro copy_rows embedded
    add     r10, r10, #1
.if \embedded
1:
    sub     ip, r10, #8
2:
    ldmia   r11!, {r0-r3, r5-r7, lr}
    stmia   r9!, {r0-r3, r5-r7, lr}
    subs    ip, ip, #8
    bhs     2b
.else
    /* Pick a short prefix once per rectangle. r10 starts each
     * row. ip starts the full blocks after the prefix. Each prefix
     * occupies 12 bytes, followed by 20 eight-byte block pairs. */
    adr     ip, .Lram_next
    bic     r3, r10, #7
    sub     ip, ip, r3
    ands    r2, r10, #7
    moveq   r10, ip
    adrne   r3, .Lprefix1
    subne   r2, r2, #1
    addne   r2, r2, r2, lsl #1
    addne   r10, r3, r2, lsl #2
    mov     pc, r10
.Lprefix1:
    ldr     r0, [r11], #4
    str     r0, [r9], #4
    mov     pc, ip
    ldmia   r11!, {r0-r1}
    stmia   r9!, {r0-r1}
    mov     pc, ip
    ldmia   r11!, {r0-r2}
    stmia   r9!, {r0-r2}
    mov     pc, ip
    ldmia   r11!, {r0-r3}
    stmia   r9!, {r0-r3}
    mov     pc, ip
    ldmia   r11!, {r0-r3, r5}
    stmia   r9!, {r0-r3, r5}
    mov     pc, ip
    ldmia   r11!, {r0-r3, r5-r6}
    stmia   r9!, {r0-r3, r5-r6}
    mov     pc, ip
    ldmia   r11!, {r0-r3, r5-r7}
    stmia   r9!, {r0-r3, r5-r7}
    mov     pc, ip
.global ipod55g_row_blocks
ipod55g_row_blocks:
    .rept 20
    ldmia   r11!, {r0-r3, r5-r7, lr}
    stmia   r9!, {r0-r3, r5-r7, lr}
    .endr
.endif
.if \embedded
    tst     r10, #4
    ldmiane r11!, {r0-r3}
    stmiane r9!, {r0-r3}
    tst     r10, #2
    ldmiane r11!, {r0-r1}
    stmiane r9!, {r0-r1}
    tst     r10, #1
    ldrne   r0, [r11], #4
    strne   r0, [r9], #4
.else
.Lram_next:
.endif
    add     r9, r9, r8
.if \embedded
    ldr     ip, [sp, #0x14]
    add     r11, r11, ip
.else
    add     r11, r11, r8
.endif
    subs    r4, r4, #1
.if \embedded
    bne     1b
.else
    movne   pc, r10
.endif
    ldr     r0, [sp, #0x10]
    ldr     pc, =0x11d9d4
.endm

.global ipod55g_copy_rect
.type ipod55g_copy_rect,%function
ipod55g_copy_rect:
    /* 11db34 follows clipping, alignment and the zero-shift test.
     * r4 rows, r10 final word index, r9 destination, r11 source.
     * Full edge masks make both byte reversals cancel on each end. */
    /* A nonpositive height returns the incoming r0 unchanged. */
    sub     ip, r4, #1
    cmp     ip, #239
    bhi     .Lstock
    and     r0, r7, r8
    cmn     r0, #1
    bne     .Lextended_copy
    sub     r0, r10, #7
    cmp     r0, #152             /* 8..160 words */
    bhi     .Lextended_copy
    ldr     r0, [sp, #0x10]     /* dst advances from last word */
    ldr     r1, [sp, #0x14]     /* src advances from past it */
    sub     r2, r0, #4
    cmp     r2, r1
    bne     .Lbitmap
    add     r0, r0, r10, lsl #2
    cmp     r0, #640
    bne     .Lstock

    /* Ordinary RAM only. Compare low 25 bits so cached/uncached
     * aliases and both RAM capacities fail closed on any overlap.
     * Include row gaps and reject a span crossing a 32 MiB boundary. */
    mov     r0, r9, lsr #27
    cmp     r0, #2
    moveq   r1, r11, lsr #27
    cmpeq   r1, #2
    bne     .Lbitmap
    bic     r0, r9, #0xfe000000
    bic     r1, r11, #0xfe000000
    sub     r2, r4, #1
    add     r2, r2, r2, lsl #2
    add     r2, r10, r2, lsl #5
    add     r2, r2, #1
    mov     r2, r2, lsl #2      /* (rows - 1) * 640 + bytes */
    rsb     r3, r2, #0x2000000
    cmp     r0, r3
    cmpls   r1, r3
    bhi     .Lstock
    subs    r0, r0, r1
    rsbmi   r0, r0, #0
    cmp     r0, r2
    blo     .Lstock

.Lsame_pitch:
    ldr     r8, [sp, #0x14]
    copy_rows 0
.Lbitmap:
    /* The same alignment, height, width and edge-mask checks apply.
     * Restrict this source to the pinned embedded BMap region. */
    ldr     r0, =0x3385f4
    cmp     r11, r0
    blo     .Lstock
    ldr     ip, =0x4ac098
    cmp     r11, ip
    bhs     .Lextended_copy
    ldr     r1, [sp, #0x14]
    cmp     r1, #1280
    bhi     .Lstock
    add     r3, r10, #1
    mov     r3, r3, lsl #2
    add     r1, r1, r3
    sub     r0, r4, #1
    mla     r2, r1, r0, r3
    add     r2, r11, r2         /* exclusive end including pitch gaps */
    cmp     r2, ip
    bhi     .Lstock
    ldr     r0, [sp, #0x10]
    add     r0, r0, r10, lsl #2
    cmp     r0, #640
    bne     .Lstock
    mov     r0, r9, lsr #27
    cmp     r0, #2
    bne     .Lstock
    bic     r0, r9, #0xfe000000
    add     r1, r0, #0x25800    /* conservative full screen span */
    cmp     r1, #0x2000000
    bhi     .Lstock
    cmp     r0, r2
    bhs     .Lseparate
    cmp     r1, r11
    bhi     .Lstock
.Lseparate:
    rsb     r8, r3, #640
    copy_rows 1
.Lstock:
    ldr     pc, =0x11dbb4
.size ipod55g_copy_rect, .-ipod55g_copy_rect

.global ipod55g_glyph_pair
.type ipod55g_glyph_pair,%function
ipod55g_glyph_pair:
    /* 109e2c: >=2 pixels left, destination word aligned. Only handle
     * the identity RGB565 converter and the two 4-bit alignments.
     * Keep Apple's converter, edge pixel and next-row code otherwise. */
    ldr     r0, [sp, #0x1c]
    ldr     r1, =0x1213a0
    cmp     r0, r1
    bne     .Lblend
    bics    r0, r7, #4
    bne     .Lblend
    stmib   sp, {r5, r10, r11}  /* native pair temporaries +4,+8,+12 */
    ldrh    r2, [sp, #0x14]     /* ink */
.Lpair:
    /* Consume one byte per pair, even when clipped to start on
     * the low nibble. Leave the same lookahead for an odd tail. */
    mov     r10, r8
    ldrb    r8, [r6], #1
    cmp     r7, #0
    moveq   r10, r10, lsl #4
    orreq   r10, r10, r8, lsr #4
    ands    r10, r10, #255
    beq     .Lskip
    ldr     r5, [r4]
    cmn     r5, #1
    cmneq   r2, #0
    beq     .Lblack
    mov     r0, r10, lsr #4
    mov     r1, r5
    bl      .Lpixel
    and     r0, r10, #15
    mov     r10, r3
    mov     r1, r5, lsr #16
    bl      .Lpixel
    orr     r3, r10, r3, lsl #16
.Lstore:
    str     r3, [r4]
.Lskip:
    add     r4, r4, #4
    sub     r9, r9, #2
    cmp     r9, #1
    bhi     .Lpair
    ldmib   sp, {r5, r10, r11}
    ldr     pc, =0x109e30
.Lblend:
    ldr     pc, =0x109d94

.Lblack:
    /* Black ink and two white destination pixels only. Each entry
     * is the result of the three channel operations below at one
     * of Apple's 16 coverage levels. Preserve the nibble order. */
    adr     r11, .Lshades
    mov     ip, r10, lsr #4
    add     ip, r11, ip, lsl #1
    ldrh    r3, [ip]
    and     ip, r10, #15
    add     ip, r11, ip, lsl #1
    ldrh    ip, [ip]
    orr     r3, r3, ip, lsl #16
    b       .Lstore
.Lshades:
    .hword 0xffff,0xe75d,0xd6db,0xc659,0xb5d7,0xa555,0x94b3,0x8431
    .hword 0x73af,0x632d,0x528b,0x4209,0x3187,0x2105,0x1083,0x0000

    /* Match ca7c8 exactly: scale each still-positioned channel,
     * truncate the signed delta toward zero, THEN apply its mask. */
.macro channel mask
    and     ip, r2, #\mask
    and     r11, r1, #\mask
    subs    ip, ip, r11
    mul     ip, r0, ip
    addmi   ip, ip, #255         /* positive scale, MUL preserves N */
    add     ip, r11, ip, asr #8
    and     ip, ip, #\mask
    orr     r3, r3, ip
.endm
.Lpixel:
    cmp     r0, #0
    moveq   r3, r1, lsl #16
    moveq   r3, r3, lsr #16
    bxeq    lr
    cmp     r0, #15
    moveq   r3, r2
    bxeq    lr
    ldr     ip, =0x4f3eb4
    add     ip, ip, r0, lsl #1
    ldrh    r0, [ip]
    mov     r3, #0
    channel 0xf800
    channel 0x07e0
    channel 0x001f
    bx      lr
.size ipod55g_glyph_pair, .-ipod55g_glyph_pair
.ltorg

.global ipod55g_blend_bitmap
.type ipod55g_blend_bitmap,%function
ipod55g_blend_bitmap:
    /* 116768 follows the native ARGB4444 check and both conversion
     * selections. Only accelerate direct RGB565 output to display RAM.
     * r4/r5 point to dst/src, r8/r9 are clipped height/width, fp and
     * [sp+16] are byte gaps. Leave the native frame intact on fallback. */
    sub     ip, r8, #1
    cmp     ip, #239
    bhi     .Lnative_alpha
    sub     ip, r9, #1
    cmp     ip, #320
    bhs     .Lnative_alpha
    ldr     r1, [sp, #8]
    ldr     r2, =0x565
    cmp     r1, r2
    ldreq   r2, =0x1213a0
    cmpeq   r7, r2
    cmpeq   r10, r2
    bne     .Lnative_alpha
    ldr     r2, [sp, #16]
    cmp     r2, #1280
    cmpls   r11, #640
    bhi     .Lnative_alpha
    orr     r1, r4, r5
    orr     r1, r1, r11
    orr     r1, r1, r2
    tst     r1, #1
    bne     .Lnative_alpha
    /* Check both inclusive starts and exclusive ends before access. */
    mov     r1, r4, lsr #27
    cmp     r1, #2
    bne     .Lnative_alpha
    mov     r3, r9, lsl #1
    sub     r1, r8, #1
    add     ip, r11, r3
    mla     lr, ip, r1, r3
    add     lr, r4, lr
    cmp     lr, #0x18000000
    bhi     .Lnative_alpha
    add     ip, r2, r3
    mla     lr, ip, r1, r3
    adds    lr, r5, lr
    bcs     .Lnative_alpha
    mov     r1, r5, lsr #27
    cmp     r1, #2
    beq     .Lram_source
    ldr     r1, =0x3385f4
    cmp     r5, r1
    blo     .Lnative_alpha
    ldr     r1, =0x4ac098
    cmp     lr, r1
    bhi     .Lnative_alpha
    b       .Lalpha_row
.Lram_source:
    cmp     lr, #0x18000000
    bhi     .Lnative_alpha
.Lalpha_row:
    mov     r6, r9
.Lalpha_pixel:
    /* Preserve the original access order. Zero alpha skips both
     * destination accesses. Full alpha skips the destination read. */
    ldrh    r0, [r5], #2
    movs    r2, r0, lsr #12
    moveq   r0, #0
    beq     .Ltransparent
    cmp     r2, #15
    moveq   r1, #0
    ldrhne  r1, [r4]
    add     r2, r2, r2, lsl #4
    cmp     r2, #127
    addhi   r2, r2, #1
    rsb     r3, r2, #256

    /* Replicate the high bits as in 11dfa8. Red and blue can share
     * one multiply: each weighted sum is at most 255 * 256, so it
     * stays inside its 16-bit lane. Clear red's spill into blue. */
    and     r7, r1, #0xf800
    and     r10, r1, #31
    orr     r10, r10, r7, lsl #5
    mov     ip, r10, lsl #3
    orr     ip, ip, r10, lsr #2
    bic     ip, ip, #0xc000
    mul     lr, ip, r3
    and     ip, r1, #0x7e0
    mov     r7, ip, lsr #3
    orr     r7, r7, ip, lsr #9
    mul     r10, r7, r3

    /* The Quick Scroll backdrop is predominantly translucent black. */
    movs    ip, r0, lsl #20
    beq     .Lpack
    and     r7, r0, #0xf00
    and     ip, r0, #15
    orr     ip, ip, r7, lsl #8
    orr     ip, ip, ip, lsl #4
    mla     lr, ip, r2, lr
    and     r7, r0, #0xf0
    orr     r7, r7, r7, lsr #4
    mla     r10, r7, r2, r10
.Lpack:
    mov     r0, lr, lsr #16
    and     r0, r0, #0xf800
    mov     r7, r10, lsr #5
    and     r7, r7, #0x7e0
    orr     r0, r0, r7
    mov     r7, lr, lsr #11
    and     r7, r7, #31
    orr     r0, r0, r7
    strh    r0, [r4]
.Ltransparent:
    add     r4, r4, #2
    subs    r6, r6, #1
    bne     .Lalpha_pixel
    ldr     r2, [sp, #16]
    add     r4, r4, r11
    add     r5, r5, r2
    subs    r8, r8, #1
    bne     .Lalpha_row
    ldr     pc, =0x116810
.Lnative_alpha:
    ldr     pc, =0x116808
.size ipod55g_blend_bitmap, .-ipod55g_blend_bitmap
.ltorg

/* After the native alignment test, r5 is the bit shift. The unshifted
 * path can also get here with masked edges, fewer than eight words, or
 * a RAM source with a different pitch. Check the entire source span
 * including row gaps and the shifted loop's extra input word. */
.Lextended_copy:
    /* From the unshifted fallback. No input shift register required. */
    mov     r5, #0
.global ipod55g_copy_shifted
.type ipod55g_copy_shifted,%function
ipod55g_copy_shifted:
    /* Quick rejection for nearby pointers. The full alias/span checks
     * below still apply when the pointers are farther apart. */
    sub     ip, r9, r11
    add     ip, ip, #640
    cmp     ip, #1280
    bls     .Lcopy_stock
    sub     ip, r4, #1
    cmp     ip, #239
    bhi     .Lcopy_stock
    sub     ip, r10, #1
    cmp     ip, #158
    bhi     .Lcopy_stock
    cmp     r5, #0
    cmpne   r5, #16
    bne     .Lcopy_stock
    mvns    ip, r7
    cmnne   ip, #0x10000
    bne     .Lcopy_stock
    cmn     r8, #1
    cmnne   r8, #0x10000
    bne     .Lcopy_stock
    ldr     r0, [sp, #16]
    add     r0, r0, r10, lsl #2
    cmp     r0, #640
    bne     .Lcopy_stock
    mov     r0, r9, lsr #27
    cmp     r0, #2
    bne     .Lcopy_stock
    add     r3, r10, #1
    mov     r3, r3, lsl #2
    ldr     r2, [sp, #20]
    add     r2, r2, r3
    sub     r0, r2, #4
    cmp     r0, #1280
    bhs     .Lcopy_stock
    sub     r1, r4, #1
    mla     r0, r2, r1, r3
    cmp     r5, #0
    addne   r0, r0, #4
    bic     r1, r9, #0xfe000000
    add     ip, r1, #0x25800
    cmp     ip, #0x2000000
    bhi     .Lcopy_stock
    mov     lr, r11, lsr #27
    cmp     lr, #2
    bne     .Lcopy_resource
    bic     lr, r11, #0xfe000000
    add     r0, r0, lr
    cmp     r0, #0x2000000
    bhi     .Lcopy_stock
    b       .Lcopy_overlap
.Lcopy_resource:
    ldr     lr, =0x3385f4
    cmp     r11, lr
    blo     .Lcopy_stock
    ldr     lr, =0x4ac098
    cmp     r11, lr
    bhs     .Lcopy_stock
    add     r0, r0, r11
    cmp     r0, lr
    bhi     .Lcopy_stock
    mov     lr, r11
.Lcopy_overlap:
    cmp     r1, r0
    bhs     .Lcopy_allowed
    cmp     ip, lr
    bhi     .Lcopy_stock
.Lcopy_allowed:
    cmp     r5, #0
    bne     .Lcopy_shifted
    and     r1, r7, r8
    cmn     r1, #1
    bne     .Lcopy_partial
    cmp     r10, #7
    bhs     .Lseparate
    /* Extended guard checked masks, bounds and aliases. */
    cmp     r2, #640
    moveq   r0, r11, lsr #27
    cmpeq   r0, #2
    beq     .Lsame_pitch
.Lcopy_partial:
    /* Copy masked 16-bit pixels at the edges separately. */
    add     r10, r10, #1
    cmn     r7, #1
    subne   r10, r10, #1
    cmn     r8, #1
    subne   r10, r10, #1
.Lcopy_regularrow:
    add     r5, r9, #640
    add     r6, r11, r2
    cmn     r7, #1
    ldrhne  r0, [r11, #2]
    strhne  r0, [r9, #2]
    addne   r9, r9, #4
    addne   r11, r11, #4
    subs    ip, r10, #4
    blo     .Lcopy_clean
.Lcopy_regularloop:
    ldmia   r11!, {r0, r1, r3, lr}
    stmia   r9!, {r0, r1, r3, lr}
    subs    ip, ip, #4
    bhs     .Lcopy_regularloop
.Lcopy_clean:
    tst     r10, #2
    ldmiane r11!, {r0, r1}
    stmiane r9!, {r0, r1}
    tst     r10, #1
    ldrne   r0, [r11], #4
    strne   r0, [r9], #4
    cmn     r8, #1
    ldrhne  r0, [r11]
    strhne  r0, [r9]
    mov     r9, r5
    mov     r11, r6
    subs    r4, r4, #1
    bne     .Lcopy_regularrow
    b       .Lcopy_done
.Lcopy_shifted:
    /* The byte reversals on either side of the 16-bit shift cancel. */
    add     r10, r10, #1
    cmn     r7, #1
    subne   r10, r10, #1
    cmn     r8, #1
    subne   r10, r10, #1
.Lcopy_shiftrow:
    add     r5, r9, #640
    add     r6, r11, r2
    cmn     r7, #1
    addne   r11, r11, #4
    ldr     r0, [r11], #4
    strhne  r0, [r9, #2]
    addne   r9, r9, #4
    movs    ip, r10
    beq     .Lcopy_stop
.Lcopy_shiftloop:
    ldr     r1, [r11], #4
    mov     r0, r0, lsr #16
    orr     r0, r0, r1, lsl #16
    str     r0, [r9], #4
    mov     r0, r1
    subs    ip, ip, #1
    bne     .Lcopy_shiftloop
.Lcopy_stop:
    cmn     r8, #1
    movne   r0, r0, lsr #16
    strhne  r0, [r9]
    mov     r9, r5
    mov     r11, r6
    subs    r4, r4, #1
    bne     .Lcopy_shiftrow
.Lcopy_done:
    ldr     r0, [sp, #16]
    ldr     pc, =0x11d9d4
.Lcopy_stock:
    cmp     r5, #0
    ldreq   pc, =0x11dbb4
    ldr     pc, =0x11dca0
.size ipod55g_copy_shifted, .-ipod55g_copy_shifted
.ltorg

/* Native raster operation 2 combines artwork with the existing background.
 * Keep only tightly packed 100- and 200-pixel strips on a 640-byte surface.
 * r4 rows, r7 final word index, r10 destination, r11 source.
 * Compare full ranges under the 32 MiB alias before starting a row. */
.macro cover_bounds fail, shifted
    sub     ip, r4, #1
    cmp     ip, #239
    bhi     \fail
    mov     ip, r11, lsr #27
    cmp     ip, #2
    moveq   ip, r10, lsr #27
    cmpeq   ip, #2
    bne     \fail
    bic     r1, r10, #0xfe000000
    bic     r2, r11, #0xfe000000
    /* Destination includes both edge words and all gaps between rows. */
    sub     lr, r4, #1
    add     lr, lr, lr, lsl #2
    add     ip, r7, #1
    add     lr, ip, lr, lsl #5
    add     lr, r1, lr, lsl #2  /* destination end */
.if \shifted
    /* Native shifted input starts one word before the packed pixels.
     * Reserve that word and the lookahead word after the last row. */
    mul     r3, r7, r4
    add     r3, r3, #2
.else
    mul     r3, ip, r4
.endif
    add     r3, r2, r3, lsl #2  /* source end */
    cmp     lr, #0x2000000
    cmpls   r3, #0x2000000
    bhi     \fail
    cmp     r1, r3
    cmplo   r2, lr
    blo     \fail
.endm
.global ipod55g_cover_and
.type ipod55g_cover_and,%function
ipod55g_cover_and:
    cmp     r5, #4
    bne     .Land_fallback
    cmp     r7, #49
    cmpne   r7, #99
    bne     .Land_fallback
    cmn     r0, #1
    cmneq   r8, #1
    bne     .Land_fallback
    add     ip, r6, r7, lsl #2
    cmp     ip, #640
    bne     .Land_fallback
    cover_bounds .Land_fallback, 0
    sub     lr, r6, #4
    add     r7, r7, #1
.Land_row:
    sub     ip, r7, #4
.Land_body:
    ldmia   r11!, {r0-r3}
    ldmia   r10, {r5, r6, r8, r9}
    and     r0, r0, r5
    and     r1, r1, r6
    and     r2, r2, r8
    and     r3, r3, r9
    stmia   r10!, {r0-r3}
    subs    ip, ip, #4
    bhs     .Land_body
    tst     r7, #2
    ldmiane r11!, {r0, r1}
    ldmiane r10, {r2, r3}
    andne   r0, r0, r2
    andne   r1, r1, r3
    stmiane r10!, {r0, r1}
    add     r10, r10, lr
    subs    r4, r4, #1
    bne     .Land_row
    mvn     r0, #0
    ldr     pc, =0xc5608
.Land_fallback:
    ldr     pc, =0xc59e8
.size ipod55g_cover_and, .-ipod55g_cover_and

.global ipod55g_cover_and_shifted
.type ipod55g_cover_and_shifted,%function
ipod55g_cover_and_shifted:
    cmp     r7, #50
    cmpne   r7, #100
    bne     .Land_back
    ldr     ip, [sp, #20]
    cmn     ip, #4
    cmpeq   r5, #16
    cmpeq   r6, #16
    cmneq   r9, #0x10000
    mvneq   r1, r8
    cmneq   r1, #0x10000
    ldreq   ip, [sp, #16]
    addeq   ip, ip, r7, lsl #2
    cmpeq   ip, #640
    bne     .Land_back
    cover_bounds .Land_back, 1
    add     r11, r11, #4
    /* Each row has a single pixel on both ends. The first source
     * word supplies the left pixel and the initial 16-bit carry. */
.Land_srow:
    ldr     r0, [r11], #4
    ldrh    r5, [r10, #2]
    and     r5, r5, r0
    strh    r5, [r10, #2]
    add     r10, r10, #4
    sub     ip, r7, #5
.Land_sbody:
    ldmia   r11!, {r1-r3, lr}
    ldmia   r10, {r5, r6, r8, r9}
    mov     r0, r0, lsr #16
    orr     r0, r0, r1, lsl #16
    and     r0, r0, r5
    mov     r1, r1, lsr #16
    orr     r1, r1, r2, lsl #16
    and     r1, r1, r6
    mov     r2, r2, lsr #16
    orr     r2, r2, r3, lsl #16
    and     r2, r2, r8
    mov     r3, r3, lsr #16
    orr     r3, r3, lr, lsl #16
    and     r3, r3, r9
    stmia   r10!, {r0-r3}
    mov     r0, lr
    subs    ip, ip, #4
    bhs     .Land_sbody
    adds    ip, ip, #4
    beq     .Land_send
.Land_stail:
    ldr     r1, [r11], #4
    ldr     r2, [r10]
    mov     r0, r0, lsr #16
    orr     r0, r0, r1, lsl #16
    and     r0, r0, r2
    str     r0, [r10], #4
    mov     r0, r1
    subs    ip, ip, #1
    bne     .Land_stail
.Land_send:
    ldrh    r5, [r10]
    and     r5, r5, r0, lsr #16
    strh    r5, [r10]
    ldr     r0, [sp, #16]
    add     r10, r10, r0
    subs    r4, r4, #1
    bne     .Land_srow
    ldr     pc, =0xc5608
.Land_back:
    ldr     pc, =0xc5dcc
.size ipod55g_cover_and_shifted, .-ipod55g_cover_and_shifted
.ltorg

/* 11d990, one aligned unshifted word. Retain native access order.
 * Both reversals cancel for full masks. */
.global ipod55g_single_column
.type ipod55g_single_column,%function
ipod55g_single_column:
    cmn     r7, #1
    cmpeq   r10, #640
    ldreq   r1, [sp, #0x14]
    cmpeq   r1, #640
    moveq   r2, r9, lsr #27
    cmpeq   r2, #2
    moveq   r2, r11, lsr #27
    cmpeq   r2, #2
    bne     .Lcolumn_stock
    sub     r1, r4, #1
    cmp     r1, #239
    bhi     .Lcolumn_stock
    bic     r1, r9, #0xfe000000
    bic     r2, r11, #0xfe000000
    add     r1, r1, #0x25800
    add     r2, r2, #0x25800
    cmp     r1, #0x2000000
    cmpls   r2, #0x2000000
    bhi     .Lcolumn_stock
.Lcolumn:
    ldr     r1, [r11], #640
    ldr     r2, [r9]
    str     r1, [r9], #640
    subs    r4, r4, #1
    bne     .Lcolumn
    mov     r0, #640
    ldr     pc, =0x11d9d4
.Lcolumn_stock:
    ldr     pc, =0x11d9cc
.ltorg
.size ipod55g_single_column, .-ipod55g_single_column

/* 109840 branches here after converting the ink once for mode 0x21.
 * A byte of the packed mask selects two RGB565 pixels. Reuse the
 * conversion only on white RAM pixels. Never reuse screen contents
 * from another frame, or read outside the clipped destination. */
.global ipod55g_black_text
.type ipod55g_black_text, %function
ipod55g_black_text:
    cmp     r0, #0
    ldreq   r1, [sp, #0x1c]
    ldreq   r2, =0x1213a0
    cmpeq   r1, r2
    bne     .Ltext_native
    sub     r1, r5, #1
    cmp     r1, #239
    bhi     .Ltext_native
    sub     r1, r10, #1
    cmp     r1, #320
    bhs     .Ltext_native
    ldr     r1, [sp, #0x20]
    add     r1, r1, r10, lsl #1
    cmp     r1, #640
    ldreq   r2, [sp, #0x18]
    bicseq  r2, r2, #4
    bne     .Ltext_native
    tst     r4, #1
    moveq   r2, r4, lsr #25
    cmpeq   r2, #8
    bne     .Ltext_native
    mla     r2, r5, r1, r4
    cmp     r2, #0x12000000
    bhi     .Ltext_native
    adr     r3, ipod55g_text_pairs
    mvn     lr, #0
    mov     lr, lr, lsr #16
.Ltext_row:
    mov     ip, r6
    ldrb    r8, [ip], #1
    ldr     r7, [sp, #0x18]
    mov     r9, r10
    tst     r4, #2
    beq     .Ltext_words
    ldrh    r1, [r4]
    cmp     r1, lr
    bne     .Ltext_native
    mov     r0, r8, lsr r7
    ands    r0, r0, #15
    ldrne   r1, [r3, r0, lsl #6]
    strhne  r1, [r4], #2
    addeq   r4, r4, #2
    cmp     r7, #0
    ldrbeq  r8, [ip], #1
    eor     r7, r7, #4
    sub     r9, r9, #1
.Ltext_words:
    cmp     r9, #2
    blo     .Ltext_tail
    cmp     r7, #0
    beq     .Ltext_cross
.Ltext_byte:
    ldr     r1, [r4]
    cmn     r1, #1
    bne     .Ltext_resume
    cmp     r8, #0
    ldrne   r1, [r3, r8, lsl #2]
    ldrb    r8, [ip], #1
    strne   r1, [r4], #4
    addeq   r4, r4, #4
    sub     r9, r9, #2
    cmp     r9, #1
    bhi     .Ltext_byte
    b       .Ltext_tail
.Ltext_cross:
    ldr     r1, [r4]
    cmn     r1, #1
    bne     .Ltext_resume
    and     r0, r8, #15
    ldrb    r8, [ip], #1
    mov     r1, r8, lsr #4
    orrs    r0, r1, r0, lsl #4
    ldrne   r1, [r3, r0, lsl #2]
    strne   r1, [r4], #4
    addeq   r4, r4, #4
    sub     r9, r9, #2
    cmp     r9, #1
    bhi     .Ltext_cross
.Ltext_tail:
    cmp     r9, #0
    beq     .Ltext_next
    ldrh    r1, [r4]
    cmp     r1, lr
    bne     .Ltext_resume
    mov     r0, r8, lsr r7
    ands    r0, r0, #15
    ldrne   r1, [r3, r0, lsl #6]
    strhne  r1, [r4], #2
    addeq   r4, r4, #2
.Ltext_next:
    ldr     r1, [sp, #0x20]
    add     r6, r6, r11
    add     r4, r4, r1
    subs    r5, r5, #1
    bne     .Ltext_row
    ldr     pc, =0x109924
.Ltext_resume:
    /* A coloured pair or tail still needs blending. Restore the current
     * row base and native lookahead, then finish this and all later rows
     * through Apple's existing pair test, odd tail and stride handling. */
    str     r6, [sp, #0x10]
    mov     r6, ip
    ldr     pc, =0x109e28
.Ltext_native:
    ldr     pc, =0x109e70
.ltorg
.size ipod55g_black_text, .-ipod55g_black_text

/* Unchanged coverage values from .Lshades. The high nibble comes
 * first on the screen and therefore occupies the lower halfword. */
.global ipod55g_text_pairs
ipod55g_text_pairs:
.irp first,0xffff,0xe75d,0xd6db,0xc659,0xb5d7,0xa555,0x94b3,0x8431,0x73af,0x632d,0x528b,0x4209,0x3187,0x2105,0x1083,0x0000
    .irp second,0xffff,0xe75d,0xd6db,0xc659,0xb5d7,0xa555,0x94b3,0x8431,0x73af,0x632d,0x528b,0x4209,0x3187,0x2105,0x1083,0x0000
        .hword \first, \second
    .endr
.endr

.global ipod55g_render_end
ipod55g_render_end:
