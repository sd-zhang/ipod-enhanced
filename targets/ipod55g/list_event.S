/* Apple 25.1.3 list event handler, after the disc gesture wrapper.
 * A type 13 event can affect the list or base view at id +0x1c,
 * or visibility at +0x9c when flags +0x74 have bit 1 set.
 * Leave every possible match (including wildcard keys) to Apple. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4
.global ipod55g_list_event
.type ipod55g_list_event, %function
ipod55g_list_event:
    ldr     r2, [r1, #4]
    cmp     r2, #13
    bne     .Lnative
    ldrh    r2, [r1, #0xc]
    ldrh    r3, [r0, #0x1c]
    cmp     r2, r3
    beq     .Lnative
    ldr     r3, [r0, #0x74]
    tst     r3, #2
    beq     .Lmiss
    ldrh    r3, [r0, #0x9c]
    cmp     r3, r2
    beq     .Lnative
.Lmiss:
    mov     r0, #0
    bx      lr
.Lnative:
    push    {r4-r6, lr}
    ldr     pc, =0x23b708
.ltorg
.size ipod55g_list_event, .-ipod55g_list_event
.global ipod55g_list_event_end
ipod55g_list_event_end:
