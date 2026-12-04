/* Diagnostic hook trampolines for build.py --diag. Each replaces one native
 * instruction with a branch here, records an event with every register and
 * the condition flags restored, executes the displaced instruction and
 * resumes at the following native instruction. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4

.macro enter
    push {r0-r3, r12, lr}
    mrs r12, cpsr
    push {r11, r12}                     /* flags; r11 keeps the stack 8-byte aligned */
.endm
.macro leave
    pop {r11, r12}
    msr cpsr_f, r12
    pop {r0-r3, r12, lr}
.endm

/* 0xa05c8 "mov r0, r7": r7 is the engine message. */
.global diag_engine_hook
.type diag_engine_hook, %function
diag_engine_hook:
    enter
    ldr r1, [r7, #0x1c]
    ldr r2, [r7, #0x28]
    mov r0, #1
    bl diag_event
    leave
    mov r0, r7
    ldr pc, =0xa05cc

/* 0x1eeb80 "mov r0, r4": Music UI handles engine-state event 0x23. */
.global diag_ui_state_hook
.type diag_ui_state_hook, %function
diag_ui_state_hook:
    enter
    ldrb r1, [r4, #0x6dc]
    ldr r2, [r4, #0x1c]
    ldr r2, [r2, #0xca0]
    ldr r2, [r2, #4]
    ldrb r3, [r2, #0x233]
    orr r1, r1, r3, lsl #8
    ldrb r3, [r2, #0x234]
    orr r1, r1, r3, lsl #16
    mov r2, #0
    mov r0, #2
    bl diag_event
    leave
    mov r0, r4
    ldr pc, =0x1eeb84

/* 0x1eebfc "add r0, r4, #0x490": 500 ms Music UI timer tick. */
.global diag_ui_tick_hook
.type diag_ui_tick_hook, %function
diag_ui_tick_hook:
    enter
    mov r0, #3
    mov r1, #0
    mov r2, #0
    bl diag_event
    ldr r0, [r4, #0x1c]                 /* the chain diag_ui_state_hook follows to the player */
    ldr r0, [r0, #0xca0]
    cmp r0, #0
    ldrne r0, [r0, #4]
    cmpne r0, #0
    ldrne r0, [r0]                      /* its first word is the settings object, as 0x91070 reads it */
    cmpne r0, #0
    ldrbne r0, [r0, #0xb80]
    blne diag_disk
    bl diag_flush
    leave
    add r0, r4, #0x490
    ldr pc, =0x1eec00

/* 0x225594 "mov ip, r3": native file read (descriptor, bytes, buffer, result
 * pointer; no stack arguments). Wrapped so its duration can be measured. */
.global diag_read_hook
.type diag_read_hook, %function
diag_read_hook:
    push {r4, r5, r6, r7, r8, r9, lr}
    mov r4, r0
    mov r5, r1
    mov r8, lr
    mov r9, r3                          /* where the native read stores the count */
    ldr r6, =0x60005010                 /* microsecond timer, as 0xa0b10 reads it */
    ldr r6, [r6]
    bl 1f
    mov r7, r0
    ldr ip, [r9]                        /* the count stored, which a read that returns an error may leave above 0 */
    str ip, [sp, #-4]!                  /* fifth argument: bytes read */
    mov r0, r4
    mov r1, r5
    mov r2, r6
    mov r3, r8
    bl diag_read
    add sp, sp, #4
    mov r0, r7
    pop {r4, r5, r6, r7, r8, r9, pc}
1:  mov ip, r3
    ldr pc, =0x225598

/* 0x120ee0 "push {r1-r9, lr}": native file open (volume, path, mode, flags;
 * no stack arguments). Wrapped to learn the descriptor it returns. */
.global diag_open_hook
.type diag_open_hook, %function
diag_open_hook:
    push {r4, r5, r6, lr}
    mov r4, r1
    bl 1f
    mov r5, r0
    mov r1, r4
    bl diag_open
    mov r0, r5
    pop {r4, r5, r6, pc}
1:  push {r1, r2, r3, r4, r5, r6, r7, r8, r9, lr}
    ldr pc, =0x120ee4

/* 0x94e6c and 0x94d80, both "push {r4, r5, lr}": power-client messages
 * (client, value) and (client, milliseconds). */
.global diag_power_state_hook
.type diag_power_state_hook, %function
diag_power_state_hook:
    enter
    ldr r2, [sp, #28]                   /* caller's return address saved by enter */
    bl diag_power
    leave
    push {r4, r5, lr}
    ldr pc, =0x94e70

.global diag_power_timer_hook
.type diag_power_timer_hook, %function
diag_power_timer_hook:
    enter
    orr r0, r0, #0x80000000
    ldr r2, [sp, #28]
    bl diag_power
    leave
    push {r4, r5, lr}
    ldr pc, =0x94d84

/* 0xfc4fc "push {r3-r11, lr}": cache range request (entry, offset, length, type). */
.global diag_range_hook
.type diag_range_hook, %function
diag_range_hook:
    enter
    bl diag_range
    leave
    push {r3, r4, r5, r6, r7, r8, r9, r10, r11, lr}
    ldr pc, =0xfc500

/* 0x95f50 "push {r4, lr}": cache range removal (entry, range). */
.global diag_range_drop_hook
.type diag_range_drop_hook, %function
diag_range_drop_hook:
    enter
    bl diag_range_drop
    leave
    push {r4, lr}
    ldr pc, =0x95f54

/* 0x121004 "add ip, r0, #0x27": native seek (descriptor, -, 64-bit offset in
 * r2:r3, mode on the stack). */
.global diag_seek_hook
.type diag_seek_hook, %function
diag_seek_hook:
    enter
    mov r1, r2
    ldr r2, [sp, #32]                   /* first stack argument, above the eight saved words */
    bl diag_seek
    leave
    add ip, r0, #0x27
    ldr pc, =0x121008

/* 0xa13e8 "push {r4-r9, lr}": periodic check entry. */
.global diag_check_enter_hook
.type diag_check_enter_hook, %function
diag_check_enter_hook:
    enter
    mov r0, #4
    mov r1, #0
    mov r2, #0
    bl diag_event
    leave
    push {r4, r5, r6, r7, r8, r9, lr}
    ldr pc, =0xa13ec

/* 0xa15e0 "ldr r1, [r6, #0xc]": pre-cache block finished. */
.global diag_check_players_hook
.type diag_check_players_hook, %function
diag_check_players_hook:
    enter
    mov r0, #5
    mov r1, #0
    mov r2, #0
    bl diag_event
    leave
    ldr r1, [r6, #0xc]
    ldr pc, =0xa15e4

/* 0xd1a14 "movs r7, r0": mapped engine state. */
.global diag_check_state_hook
.type diag_check_state_hook, %function
diag_check_state_hook:
    enter
    mov r1, r0
    mov r2, #0
    mov r0, #6
    bl diag_event
    leave
    movs r7, r0
    ldr pc, =0xd1a18

/* 0xd1ac4 "cmp r0, r1": threshold in r0, position in r1. */
.global diag_position_hook
.type diag_position_hook, %function
diag_position_hook:
    enter
    mov r2, r1
    mov r1, r0
    mov r0, #7
    bl diag_event
    leave
    cmp r0, r1
    ldr pc, =0xd1ac8

/* 0xac148 "push {r4, r5, r6, lr}": Next Track requested. */
.global diag_next_track_hook
.type diag_next_track_hook, %function
diag_next_track_hook:
    enter
    mov r0, #8
    mov r1, #0
    mov r2, #0
    bl diag_event
    leave
    push {r4, r5, r6, lr}
    ldr pc, =0xac14c

/* 0xd1b58 "ldrb r0, [r4, #0x2b8]": early-handover gates. r4 = stream (not
 * null here), r6 = player, whose first word is the settings object. */
.global diag_early_hook
.type diag_early_hook, %function
diag_early_hook:
    enter
    ldrb r1, [r4, #0x2b8]
    ldrb r2, [r4, #0x2b9]
    orr r1, r1, r2, lsl #8
    ldrb r2, [r4, #0x2b6]
    orr r1, r1, r2, lsl #16
    ldr r3, [r6]
    ldrb r2, [r3, #0x7e0]
    orr r1, r1, r2, lsl #24
    ldrb r2, [r3, #0x7e1]
    orr r1, r1, r2, lsl #28
    ldr r2, [r4, #0x2a4]
    mov r0, #13
    bl diag_event
    ldr r1, [r4, #0x2a8]
    ldr r2, [r4, #0x2ac]
    mov r0, #14
    bl diag_event
    leave
    ldrb r0, [r4, #0x2b8]
    ldr pc, =0xd1b5c

/* 0xac4c4 "push {r3-r11, lr}": next-track core, r0 = player, r1 = flags. */
.global diag_next_core_hook
.type diag_next_core_hook, %function
diag_next_core_hook:
    enter
    add r2, r0, #0x2000
    ldr r2, [r2, #0x768]
    mov r0, #10
    bl diag_event
    leave
    push {r3, r4, r5, r6, r7, r8, r9, r10, r11, lr}
    ldr pc, =0xac4c8

/* 0xac6f4 "push {r4-r11, lr}": r1 = track, r2 = flags. */
.global diag_start_hook
.type diag_start_hook, %function
diag_start_hook:
    enter
    mov r0, #11
    bl diag_event
    leave
    push {r4, r5, r6, r7, r8, r9, r10, r11, lr}
    ldr pc, =0xac6f8

/* 0xeb610 "push {r4-r11, lr}": r1 = track, r2 = third argument. */
.global diag_select_hook
.type diag_select_hook, %function
diag_select_hook:
    enter
    mov r0, #12
    bl diag_event
    leave
    push {r4, r5, r6, r7, r8, r9, r10, r11, lr}
    ldr pc, =0xeb614
.ltorg

/* Next-track read-ahead block of 0xa13e8: one trampoline per native test.
 * Each notes the stage and the tested value, then repeats the test. */
.global diag_stage1_hook
.type diag_stage1_hook, %function
diag_stage1_hook:
    enter
    mov r1, r0
    mov r0, #1
    bl diag_stage
    leave
    cmp r0, #0
    ldr pc, =0xa1498

.global diag_stage2_hook
.type diag_stage2_hook, %function
diag_stage2_hook:
    enter
    cmp r5, #0
    orrne r1, r1, #0x100
    mov r0, #2
    bl diag_stage
    leave
    cmp r1, #0
    ldr pc, =0xa14bc

.global diag_stage3_hook
.type diag_stage3_hook, %function
diag_stage3_hook:
    enter
    mov r1, r0
    mov r0, #3
    bl diag_stage
    leave
    cmp r0, #0
    ldr pc, =0xa14cc

.global diag_stage4_hook
.type diag_stage4_hook, %function
diag_stage4_hook:
    enter
    mov r1, r0
    mov r0, #4
    bl diag_stage
    leave
    movs r5, r0
    ldr pc, =0xa14f4

.global diag_stage5_hook
.type diag_stage5_hook, %function
diag_stage5_hook:
    enter
    mov r1, r0
    mov r0, #5
    bl diag_stage
    leave
    cmp r0, #0
    ldr pc, =0xa1524

.global diag_stage6_hook
.type diag_stage6_hook, %function
diag_stage6_hook:
    enter
    mov r1, r0
    mov r0, #6
    bl diag_stage
    leave
    cmp r0, #0
    ldr pc, =0xa1538

.global diag_stage7_hook
.type diag_stage7_hook, %function
diag_stage7_hook:
    enter
    mov r1, r0
    mov r0, #7
    bl diag_stage
    leave
    cmp r0, r1
    ldr pc, =0xa154c

.global diag_stage8_hook
.type diag_stage8_hook, %function
diag_stage8_hook:
    enter
    mov r1, r0
    mov r0, #8
    bl diag_stage
    leave
    cmp r0, #0
    ldr pc, =0xa1560

.global diag_stage9_hook
.type diag_stage9_hook, %function
diag_stage9_hook:
    enter
    mov r1, r0
    mov r0, #9
    bl diag_stage
    leave
    cmp r0, #0
    ldr pc, =0xa1584

.global diag_stage10_hook
.type diag_stage10_hook, %function
diag_stage10_hook:
    enter
    mov r1, r0
    mov r0, #10
    bl diag_stage
    leave
    tst r0, #0x10
    ldr pc, =0xa1598

.global diag_stage11_hook
.type diag_stage11_hook, %function
diag_stage11_hook:
    enter
    mov r1, r0
    mov r0, #11
    bl diag_stage
    leave
    cmp r0, #0
    ldr pc, =0xa15a8

.global diag_stage12_hook
.type diag_stage12_hook, %function
diag_stage12_hook:
    enter
    mov r1, r0
    mov r0, #12
    bl diag_stage
    leave
    cmp r0, #0
    ldr pc, =0xa15cc

.ltorg
