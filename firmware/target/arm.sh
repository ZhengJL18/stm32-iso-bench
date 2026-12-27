#!/bin/sh
# Run from the extracted robomini2027/ root. No software downloads or flashing.
set -eu
cd "$(dirname "$0")/../.."
p="${CROSS_COMPILE:-arm-none-eabi-}"
mkdir -p build/arm
"$p"gcc --version
"$p"gcc -mcpu=cortex-m3 -mthumb -mfloat-abi=soft -std=c11 -Os \
    -ffreestanding -fno-builtin -fno-tree-loop-distribute-patterns \
    -Wall -Werror -Wextra -fno-unwind-tables -fno-asynchronous-unwind-tables \
    -fdata-sections -ffunction-sections -I firmware/include \
    firmware/target/boot.S firmware/target/test_main.c firmware/tests/selftest.c \
    firmware/src/rm_safe.c firmware/src/rm_frame.c firmware/src/rm_bridge.c -nostdlib \
    -Wl,--gc-sections,-z,noexecstack,-Map=build/arm/rmcheck.map \
    -T firmware/target/stm32f103rc.ld -lgcc -o build/arm/rmcheck.elf
"$p"size build/arm/rmcheck.elf
"$p"readelf -h -l build/arm/rmcheck.elf
"$p"objdump -s -j .isr_vector build/arm/rmcheck.elf
"$p"nm -n build/arm/rmcheck.elf > build/arm/rmcheck.nm
sha256sum build/arm/rmcheck.elf firmware/include/rm_*.h firmware/src/rm_safe.c firmware/src/rm_frame.c firmware/src/rm_bridge.c firmware/tests/selftest.c
