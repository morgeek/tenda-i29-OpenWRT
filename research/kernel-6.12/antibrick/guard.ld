/* SPDX-License-Identifier: GPL-2.0-only. .bss is kept in the file: U-Boot does not clear it. */
OUTPUT_ARCH(mips)
ENTRY(_start)
SECTIONS
{
	. = 0x83800000;		/* GUARD_RAM */
	.all : { *(.text.start) *(.text .text.*) *(.rodata .rodata.*) *(.data .data.*) *(.bss .bss.* COMMON) . = ALIGN(16); }
	/DISCARD/ : { *(.MIPS.*) *(.reginfo) *(.gnu.*) *(.comment) *(.pdr) *(.mdebug*) *(.note*) }
}
