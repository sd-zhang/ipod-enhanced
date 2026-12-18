/* Apple 4.3.1.1, UI-side queue construction at 0xa71dc. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4
.global queue_copy_hook
.type queue_copy_hook, %function
queue_copy_hook:
    /* The native destination is at sp+0 and sp+8. Pass that and r6 (the
     * requested row, -1 for automatic selection) as the two stack arguments. */
    ldr r5, [sp]
    push {r5, r6}
    bl queue_copy
    add sp, sp, #8
    mov r5, #0
    cmn r0, #1
    mvneq r0, #107                    /* -108, stock allocation failure */
    ldreq pc, =0xa7248
    cmp r0, #0
    ldreq pc, =0xa71e0                /* normal automatic entry */
    ldr r1, [sp, #8]
    str r1, [r4, #0x44]              /* original publication at 0xa71f0 */
    ldr r8, =0xffff0000
    ldr pc, =0xa721c                  /* use the exact validated wrapper */
.size queue_copy_hook, . - queue_copy_hook
