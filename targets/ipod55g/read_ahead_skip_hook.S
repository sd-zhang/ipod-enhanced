/* r23/r25 call-site glue for read_ahead_skip.c. */
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* Replaces "bl 0xfc4fc" at 0x1154fc in 0x1153d4, where r0 = entry, r1 = file
 * offset, r2 = length, r3 = 0, and that routine holds settings in r9. Its r5
 * is nonzero there only when the slide is reloading a range: see
 * read_ahead_skip.c. The result returns to the native "mov sl, r0". */
.global ipod55g_read_ahead_request_hook
.type ipod55g_read_ahead_request_hook, %function
ipod55g_read_ahead_request_hook:
    push {r5, lr}                       /* fifth argument, and the return address */
    mov r3, r9
    bl ipod55g_read_ahead_request
    pop {r1, pc}
.size ipod55g_read_ahead_request_hook, . - ipod55g_read_ahead_request_hook

/* Replaces "bl 0x99c54" at 0xb08fc in 0xb08d4, where r0 = entry and
 * r1 = r2 = 0. The routine returns the range in r0 and, in r1, whether
 * 0xb08d4's r8 is to start as the range's offset: see read_ahead_skip.c.
 * 0xb08d4 saved its caller's r8 on entry and restores it on return. */
.global ipod55g_read_ahead_window_hook
.type ipod55g_read_ahead_window_hook, %function
ipod55g_read_ahead_window_hook:
    push {r4, lr}
    bl ipod55g_read_ahead_window
    cmp r1, #0
    ldrne r8, [r0, #0xc]
    pop {r4, pc}
.size ipod55g_read_ahead_window_hook, . - ipod55g_read_ahead_window_hook
