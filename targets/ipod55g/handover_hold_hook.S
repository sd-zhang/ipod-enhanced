/* r22: replaces "bl 0x91054" at 0xd1b40. r0 = player, r1 = position, as the
 * native call receives them. Runs native 0x91054 unchanged, then the hold
 * check with the same arguments. The native code after the call uses only
 * r4-r8, as it does after the original call. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4
.global ipod55g_handover_hold_hook
.type ipod55g_handover_hold_hook, %function
ipod55g_handover_hold_hook:
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    mov lr, pc
    ldr pc, =0x91054
    mov r0, r4
    mov r1, r5
    bl ipod55g_handover_hold
    pop {r4, r5, r6, pc}
.ltorg
.size ipod55g_handover_hold_hook, . - ipod55g_handover_hold_hook

/* r25: replaces "bl 0x99c54" at 0x87bd0 in the start gate 0x87b94, where
 * r0 = entry and r1 = r2 = 0. The result returns to the native "cmp r0, #0". */
.global ipod55g_reuse_gate_hook
.type ipod55g_reuse_gate_hook, %function
ipod55g_reuse_gate_hook:
    b ipod55g_reuse_gate
.size ipod55g_reuse_gate_hook, . - ipod55g_reuse_gate_hook
