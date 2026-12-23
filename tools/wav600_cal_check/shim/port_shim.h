/* SPDX-License-Identifier: GPL-2.0-only
 * Just enough of the kernel to compile the calibration parser of wave600_wifi (Linux 6.12 port) on a PC. */
#ifndef PORT_SHIM_H
#define PORT_SHIM_H
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int8_t s8;
#define BIT(n) (1u << (n))
#define hweight8(x) ((u32)__builtin_popcount((x) & 0xff))
#define dev_err(dev, fmt, ...) ((void)(dev), fprintf(stderr, "6.12 driver error: " fmt, ##__VA_ARGS__))
#define dev_warn(dev, fmt, ...) ((void)(dev), fprintf(stderr, "6.12 driver warning: " fmt, ##__VA_ARGS__))
#define dev_info(dev, fmt, ...) ((void)(dev), (void)sizeof(printf(fmt, ##__VA_ARGS__)))
struct firmware { size_t size; const u8 *data; };
#endif
