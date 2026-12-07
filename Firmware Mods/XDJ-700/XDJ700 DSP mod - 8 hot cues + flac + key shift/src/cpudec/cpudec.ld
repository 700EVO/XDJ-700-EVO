/* cpudec.ld - the CPU FLAC decoder, linked at CD_BASE (build_cpudec.py: after the app image).  .bss goes into the
 * image as zeros (nothing clears that RAM at boot). */
ENTRY(_e_fopen)
SECTIONS
{
    . = CD_BASE;
    .text : { *(.text .text.*) }
    . = ALIGN(4);
    .rodata : { *(.rodata .rodata.*) }
    . = ALIGN(4);
    .data : { *(.data .data.*) *(.bss .bss.*) *(COMMON) }
    . = ALIGN(16);
    _cd_end = .;
    /DISCARD/ : { *(.comment) *(.eh_frame) *(.note*) *(.debug*) }
}
