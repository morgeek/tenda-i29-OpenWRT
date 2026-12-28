#!/bin/bash
# Identification and configuration registers of the i29's chip, read on the running stock-kernel system (4.9 with the
# Pro stack), for the emulator of the 6.12 kernel's first steps (tools/emu_kernel_start.py, docs/reference/KERNEL_START_EMULATION.md):
# it assumes some of these values; with this report it uses the real ones and says where they differ.
# Needs no serial console. Only reads: `/usr/sbin/mem -d` (display mode, never -w), as clock_probe.sh and the read of
# 2026-12-16. These registers describe the chip and what U-Boot set up; none of them changes or clears when read
# (no status, pending or counter register). Nothing is written anywhere: a restart has nothing to undo.
#
#   tools/hwtest/soc_ids.sh list     print the addresses and names, read nothing, connect to nothing
#   tools/hwtest/soc_ids.sh read     read them (a few seconds), keep $I29_OUT/soc/read.txt
#
# Then, on the PC: python3 tools/emu_kernel_start.py IMAGE System.map --ids $I29_OUT/soc/read.txt
set -euo pipefail
. "$(cd "$(dirname "$0")" && pwd)/common.sh"

# address (without 0x), name. Coherence Manager (GCR) at 0x12300000, GIC at 0x12320000, MPS at 0x1f107000. Pin function
# of pins 32/33 (Tenda gives them to the right switch, mdio_r; U-Boot does not set them: N1) and 42/43 (set by U-Boot's
# config_mdio_gpio), pin controller at 0x16c80000, bank 1 at +0x100. CGU gate status (K3), also in clock_probe.sh.
REGS="12300000 GCR_CONFIG
12300008 GCR_BASE
12300030 GCR_REV
12300060 GCR_CUSTOM_BASE
12300080 GCR_GIC_BASE
12300088 GCR_CPC_BASE
12300090 GCR_REG0_BASE
12300098 GCR_REG0_MASK
123000d0 GCR_GIC_STATUS
123000f0 GCR_CPC_STATUS
12302010 GCR_CL_CONFIG
12320000 GIC_SH_CONFIG
12320020 GIC_SH_REVISION
12328000 GIC_VL_CTL
1f107344 MPS_CHIPID
16c80100 PINMUX_32_MDIO_R
16c80104 PINMUX_33_MDIO_R
16c80128 PINMUX_42_MDIO_UBOOT
16c8012c PINMUX_43_MDIO_UBOOT
16200120 CGU_GATES_1
16200130 CGU_GATES_2"

# On the router (BusyBox ash). I29_MEM exists for the offline test only.
remote_read() {
	echo "REGS='$REGS'"
	cat <<'EOF'
MEM=${I29_MEM:-/usr/sbin/mem}
word() { # $1 = address without 0x -> the word, as 0x........, whatever the layout of mem's output
  v=$("$MEM" -d -s "0x$1" -r 1 -u 2>/dev/null | tr '\nA-F' ' a-f' | sed "s/$1//g" | grep -oE '[0-9a-f]{8}' | tail -1)
  echo "0x${v:--}"
}
echo "== date $(date)"
echo "$REGS" | while read -r a n; do echo "0x$a $(word "$a") $n"; done
echo "== end"
EOF
}

case "${1:-}" in
	list)
		echo "$REGS" | while read -r a n; do echo "/usr/sbin/mem -d -s 0x$a -r 1 -u    # $n"; done ;;
	read)
		OUT=$(i29_outdir soc)
		i29_connect
		remote_read | i29 'sh -s' | tee "$OUT/read.txt"
		i29_close ;;
	*) sed -n '2,13s/^# \{0,1\}//p' "$0"; exit 2 ;;
esac
