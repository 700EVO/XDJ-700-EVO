/* stacked.ld - PHASE METER STACKED, linked at ST_BASE (build_stacked.py).  .bss goes into the image as
 * zeros (the app image is loaded whole at boot; nothing else clears it). */
ENTRY(_st_ui)
SECTIONS
{
    . = ST_BASE;
    .text : { *(.text .text.*) }
    . = ALIGN(4);
    .rodata : { *(.rodata .rodata.*) }
    . = ALIGN(4);
    .data : { *(.data .data.*) *(.bss .bss.*) *(COMMON) }
    . = ALIGN(32);
    _st_end = .;
    /DISCARD/ : { *(.comment) *(.eh_frame) *(.note*) *(.debug*) }
}
