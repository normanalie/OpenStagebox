/* Programme et constantes en ROM (chargée avec le bitstream), données et pile en RAM.
 * La RAM démarre à zéro : aucune donnée initialisée n'est permise (pas de copie au démarrage). */
MEMORY {
    rom (rx)  : ORIGIN = 0x00000000, LENGTH = 20K
    ram (rw)  : ORIGIN = 0x00010000, LENGTH = 8K
}
SECTIONS {
    .text : { KEEP(*(.init)) *(.text .text.*) *(.rodata .rodata.* .srodata .srodata.*) } > rom
    .data : { *(.data .data.* .sdata .sdata.*) } > ram
    .bss  : { . = ALIGN(4); _bss_start = .; *(.bss .bss.* .sbss .sbss.* COMMON) . = ALIGN(4); _bss_end = .; } > ram
    _end = .;
    _stack_top = ORIGIN(ram) + LENGTH(ram);
    ASSERT(SIZEOF(.data) == 0, "variable initialisee a autre chose que zero : la RAM demarre vide")
    ASSERT(_stack_top - _end >= 2048, "moins de 2 Ko pour la pile")
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.riscv.attributes) }
}
