ENTRY(next_value)
SECTIONS
{
    . = 0x7358c0;
    .text : {
        *(EXCLUDE_FILE (*-sorted_ids.o *-music_refresh.o *-diag.o *-diag_hooks.o) .text*)
        /* Keep the rank helper, following code, data and USB state at their
         * r49 addresses. The copy loop must fit its original slot. */
        . = DEFINED(ipod55g_song_run) ? ipod55g_song_run + 1796 : .;
        *(.queue_rank)
        *(.text*)
    }
    .rodata : { *(.rodata*) }
    . = ALIGN(16);
    . += 0x10000000;
    .data : AT(ADDR(.data) - 0x10000000) { *(.data*) }
    .bss (NOLOAD) : { *(.bss*) *(COMMON) }
    /* Keep the previous text, literal pools and writable aliases in place. */
    . = ALIGN(4) - 0x10000000;
    .usb_code : AT(ADDR(.usb_code)) { *(.usb_code) }
    . += 0x10000000;
    .usb_state (NOLOAD) : AT(ADDR(.usb_state) - 0x10000000) { *(.usb_state) }
    . = ALIGN(4) - 0x10000000;
    .listeners : AT(ADDR(.listeners)) { *(.listeners) }
    .slide_code : AT(ADDR(.slide_code)) { *(.slide_code) }
    . = ALIGN(4) + 0x10000000;
    .slide_state (NOLOAD) : AT(ADDR(.slide_state) - 0x10000000) { *(.slide_state) }
    . = ALIGN(4) - 0x10000000;
    __extension_end = ALIGN(4);
    /DISCARD/ : { *(.comment) *(.ARM.attributes) *(.ARM.exidx*) *(.ARM.extab*) }
}
