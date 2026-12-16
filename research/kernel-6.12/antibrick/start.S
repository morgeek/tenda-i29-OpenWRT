/* SPDX-License-Identifier: GPL-2.0-only */
	.set	noreorder
	.section .text.start, "ax"
	.globl	_start
_start:				/* U-Boot calls this like a C function; k0 = gd, its stack is used */
	la	$t0, guard_main
	jr	$t0
	nop

	.text
	.globl	ucall
	.ent	ucall
ucall:				/* ucall(fn, a0, a1, a2, a3) */
	addiu	$sp, $sp, -40
	sw	$ra, 36($sp)
	sw	$gp, 32($sp)
	move	$t9, $a0
	move	$a0, $a1
	move	$a1, $a2
	move	$a2, $a3
	lw	$a3, 56($sp)
	jalr	$t9
	nop
	lw	$ra, 36($sp)
	lw	$gp, 32($sp)
	jr	$ra
	addiu	$sp, $sp, 40
	.end	ucall
