.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* EQ branch at 4a498. Only the Albums path reaches this point. The native
 * lock has been released and 35cab0 already compacted the letter bytes. */
.global chrono_albums_hook
.type chrono_albums_hook,%function
chrono_albums_hook:
#ifndef R54
    ldr ip,=chrono_mode
    ldr ip,[ip]
    cmp ip,#0
    beq 1f
#endif
    mov r0,r5
    mov r1,r7
    mov r2,r4
    mov r3,r8
    bl chrono_albums
    cmp r0,#0
    beq 2f
1:  str r7,[r5,#0xa9c]!
    str r4,[r5,#4]
    ldr pc,=0x4a4d4
2:  mov r0,r7
    bl chrono_free
    mvn r0,#107
    ldr pc,=0x4a4d8
.size chrono_albums_hook,.-chrono_albums_hook

/* Return through the existing disc footer and publication hook. On error
 * free only the not-yet-published allocation and return native -108. */
.global chrono_songs_hook
.type chrono_songs_hook,%function
chrono_songs_hook:
#ifndef R54
    ldr ip,=chrono_mode
    ldr ip,[ip]
    cmp ip,#0
    beq 1f
#endif
    mov r0,r4
    mov r1,r9
    mov r2,r8
    bl chrono_songs
    cmp r0,#0
    beq 2f
1:  ldr pc,=0x38fea4
2:  mov r0,r9
    bl chrono_free
    mvn r0,#107
    ldr pc,=0x4bc7c
.size chrono_songs_hook,.-chrono_songs_hook
.ltorg

#ifdef R64
/* 4a390 compares equal-length names. Exact UTF-16 matches need no
 * collation. On any difference resume 413d0's normal leading-space
 * handling at 4141c with the original lengths and flags (0x1d).
 * 41460 pops the two words saved here. Only r0 is live on return. */
.global index_equal_name
.type index_equal_name,%function
index_equal_name:
    push {r3,lr}
    /* No duplicates yet. Unique lists benefit from going straight
     * to collation until Apple has collapsed at least one row. */
    cmp r4,r9
    beq 3f
    movs ip,r2,lsl #1
    beq 2f
    /* Test the ends before walking a shared suffix. */
    sub ip,ip,#2
    ldrh r0,[r1,ip]
    ldrh lr,[r3,ip]
    cmp r0,lr
    bne 3f
    cmp ip,#0
    beq 2f
    ldrh r0,[r1]
    ldrh lr,[r3]
    cmp r0,lr
    bne 3f
1:  subs ip,ip,#2
    beq 2f
    ldrh r0,[r1,ip]
    ldrh lr,[r3,ip]
    cmp r0,lr
    beq 1b
    b 3f
2:  mov r0,#0
    pop {r3,pc}
3:  mov r0,r1
    mov r1,r2
    mov ip,r2
    mov r2,r3
    mov r3,#0x1d
    ldr pc,=0x4141c
.size index_equal_name,.-index_equal_name

/* 4bc64 has one locked loop, one exit and a single stack local (the
 * selector). Keep one album comparison for that scan only. Carry its
 * selector at [sp] and discard the entire frame before unlock. */
.global album_scan_start
.type album_scan_start,%function
album_scan_start:
    mov r5,#0
    ldr ip,[sp]
    sub sp,sp,#96
    str ip,[sp]
    str r5,[sp,#4]
    ldr pc,=0x4bcd8
.size album_scan_start,.-album_scan_start
.global album_scan_finish
.type album_scan_finish,%function
album_scan_finish:
    add sp,sp,#96
    ldr r0,[r4,#0xa70]
    ldr pc,=0x4bd24
.size album_scan_finish,.-album_scan_finish

/* 4e028 saves r1-r7,lr. Only the call from 4bd00 owns this scratch
 * space. Every other predicate user takes the original comparator. */
.global album_filter_compare
.type album_filter_compare,%function
album_filter_compare:
    ldr ip,=0x4bd04
    ldr r0,[sp,#28]
    cmp r0,ip
    bne 1f
    /* fp is the song count saved at 4bcc8. For a library almost
     * entirely made of singles the copy costs more than it saves. */
    ldr ip,[r5,#0xaa0]
    sub r0,fp,fp,lsr #2
    cmp ip,r0
    bhs 1f
    add r0,sp,#36
    b album_scan_compare
    /* Same 413d0 setup as above, but these lengths can differ. */
1:  ldr ip,[sp]
    mov r0,r1
    mov r1,r2
    mov r2,r3
    mov r3,#0x1d
    push {r3,lr}
    ldr pc,=0x4141c
.size album_filter_compare,.-album_filter_compare
.ltorg
#endif
