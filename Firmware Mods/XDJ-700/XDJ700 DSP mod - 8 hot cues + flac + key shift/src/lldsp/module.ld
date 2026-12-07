/* the lossless module: DSP SDRAM 0xc1f40000.. (top 768 KB of the 700's 32 MB; census: never written by the 700
 * program).  The library's constants run from L2 0x11835e00 (frame.c LCONST, copied there per frame; their load image
 * is in the module).  .bss and the module's own stack follow the image. */
OUTPUT_ARCH(tic6x)
ENTRY(lldm_hdr)
SECTIONS
{
  . = 0xc1f40000;
  .header : { KEEP(*(.header)) }
  .text : ALIGN(32) { *(.text .text.*) }
  .rodata : ALIGN(8) { *(EXCLUDE_FILE(*lossless_flac.o *lossless_alac.o) .const EXCLUDE_FILE(*lossless_flac.o *lossless_alac.o) .const.* .rodata .rodata.*) }
  .data : ALIGN(8) { *(.data .data.* .neardata .neardata.* .fardata .fardata.*) }
  . = ALIGN(8);
  __lconst_load = .;
  .lconst 0x11835e00 : AT(__lconst_load) { __lconst_start = .; *lossless_flac.o(.const .const.* .rodata .rodata.*) *lossless_alac.o(.const .const.* .rodata .rodata.*) . = ALIGN(8); __lconst_end = .; }
  . = __lconst_load + SIZEOF(.lconst);
  . = ALIGN(32);
  __image_end = .;
  .bss (NOLOAD) : ALIGN(8) { __bss_start = .; *(.bss .bss.* .nearbss .nearbss.* .farbss .farbss.* .far .far.* COMMON) . = ALIGN(8); __bss_end = .; }
  .stack (NOLOAD) : ALIGN(8) { __stack_lo = .; . += 0x4000; __stack_hi = .; }
  ASSERT(__lconst_end <= 0x11836800, "library constants exceed their L2 slot")
  ASSERT(__stack_hi <= 0xc2000000, "the module exceeds the DSP SDRAM")
  /DISCARD/ : { *(.comment) *(.note*) *(.c6xabi.*) }
}
