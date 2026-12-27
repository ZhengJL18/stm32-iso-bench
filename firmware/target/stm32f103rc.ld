/* For the STM32F103RCT6 self-test only. First 64 SRAM bytes reserved for test result. */
ENTRY(Reset_Handler)
MEMORY {
   FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 256K
   RAM (rwx) : ORIGIN = 0x20000040, LENGTH = 48K - 64
}
_estack = ORIGIN(RAM) + LENGTH(RAM);
SECTIONS {
   .isr_vector : { KEEP(*(.isr_vector)) } > FLASH
   .text : {
        *(.text .text.*) *(.rodata .rodata.*)
        . = ALIGN(4);
   } > FLASH
   .ARM.extab : { *(.ARM.extab* .gnu.linkonce.armextab.*) } > FLASH
   .ARM.exidx : { *(.ARM.exidx* .gnu.linkonce.armexidx.*) } > FLASH
   .data : {
        . = ALIGN(4);
        _sdata = .;
        *(.data .data.*)
        . = ALIGN(4);
        _edata = .;
   } > RAM AT> FLASH
   _data_load = LOADADDR(.data);
   .bss (NOLOAD) : {
        . = ALIGN(4);
        _sbss = .;
        *(.bss .bss.*) *(COMMON)
        . = ALIGN(4);
        _ebss = .;
   } > RAM
   ASSERT(_estack - _ebss >= 4096, "selftest stack overflow risk")
   ASSERT(SIZEOF(.isr_vector) == 384, "vector count mismatch")
   /DISCARD/ : { *(.comment) }
}
