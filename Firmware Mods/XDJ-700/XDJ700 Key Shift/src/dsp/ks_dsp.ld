/* KEY SHIFT DSP hooks: the 0xff gap 0xc005a480..0xc005f000 of the 700's own DSP program (stock engine; the FLAC
   hooks of the route B builds use the same gap, so Key Shift's DSP part is for the stock-engine builds only).
   No .bss: the state lives in L2 (ks_dsp.c). */
OUTPUT_ARCH(tic6x)
ENTRY(ks_pull)
SECTIONS
{
  . = 0xc005a480;
  .text : { KEEP(*(.text.ks_pull)) KEEP(*(.text.ks_speed)) KEEP(*(.text)) *(.text .text.*) }
  .data : ALIGN(8) { *(.rodata .rodata.* .const .const.* .data .data.* .neardata .neardata.* .fardata .fardata.*) }
  .bss : { *(.bss .bss.* .nearbss .nearbss.* .farbss .farbss.* .far .far.* COMMON) }
  ASSERT(SIZEOF(.bss) == 0, "Key Shift DSP code must not use .bss")
  __ks_end = .;
  ASSERT(__ks_end <= 0xc005f000, "Key Shift DSP code exceeds the DSP program gap")
  /DISCARD/ : { *(.comment) *(.note*) *(.c6xabi.*) }
}
