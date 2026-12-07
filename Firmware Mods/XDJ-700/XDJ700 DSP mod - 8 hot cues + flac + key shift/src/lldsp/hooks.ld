/* the lossless module's hooks: the 0xff gap of the 700 DSP program after Key Shift's code (0xc005a480..0xc005ad68),
   0xc005ae00..0xc005f000 (uploaded with the program).  Everything, .bss included, is part of the image (the gap is
   written at upload). */
OUTPUT_ARCH(tic6x)
ENTRY(hk_recv)
orig_recv       = 0xc00484d0;
orig_aac_open   = 0xc004ae60;
orig_aac_delete = 0xc0031ff0;
orig_aac_info   = 0xc0032060;
orig_aac_feed   = 0xc0031fa8;
orig_aac_decode = 0xc0032004;
orig_lookup     = 0xc003c8e0;
SECTIONS
{
  . = 0xc005ae00;
  .text : { KEEP(*(.text.hk_*)) *(.text .text.*) }
  .data : ALIGN(8) { *(.rodata .rodata.* .const .const.* .data .data.* .neardata .neardata.* .fardata .fardata.*)
                     *(.bss .bss.* .nearbss .nearbss.* .farbss .farbss.* .far .far.* COMMON) . = ALIGN(8); }
  __hooks_end = .;
  ASSERT(__hooks_end <= 0xc005f000, "the hooks exceed the DSP program gap")
  /DISCARD/ : { *(.comment) *(.note*) *(.c6xabi.*) }
}
