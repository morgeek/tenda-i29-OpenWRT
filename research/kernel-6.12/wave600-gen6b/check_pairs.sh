#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Refuses a Wi-Fi driver in which patches that need each other were separated. Called by ../port/apply.sh at each build.
#   sh check_pairs.sh <folder of the patches> <drivers/net/wireless/intel/wave600 of the patched port>
#
#   0019 needs 0020   alone, the firmware would stop each time a band goes down (trial image 10)
#   0018 needs 0026   alone, a recovery that fails leaves the Wi-Fi off until a restart
#   0015 is withdrawn the first client would stop the firmware (trial images 8 and 9)
#
# Looks at the driver itself, by a word that each patch brings, and at the files: a word that a later patch renames must
# be corrected here, not pass unseen.
set -eu
patches=$1 driver=$2
[ -f "$driver/wave600.h" ] || { echo "::error::check_pairs.sh: no wave600 driver in $driver" >&2; exit 1; }
rc=0
bad() { echo "::error::Wi-Fi patches: $*" >&2; rc=1; }
word() {
	case $1 in
		0015) echo 'WAVE600_GEN6B_MASTER_VAP_RADIO0' ;;
		0018) echo 'bool wave600_recovery_refuses(' ;;
		0019) echo 'bool master_vap_added;' ;;
		0020) echo 'bool traffic_on;' ;;
		0026) echo '#define WAVE600_RECOVERY_PAUSE_MS' ;;
	esac
}
applied() { grep -rqF -- "$(word "$1")" "$driver"; }
file() { for f in "$patches/$1"-*.patch; do [ -f "$f" ] && return 0; done; return 1; }

for n in 0018 0019 0020 0026; do
	if file $n; then applied $n || bad "$n is in the folder, but its mark \"$(word $n)\" is not in the driver: not applied, or renamed (then correct check_pairs.sh)"
	elif applied $n; then bad "$n is in the driver, but not in the folder"; fi
done
if applied 0019 && ! applied 0020; then bad "0019 without 0020. Never install such an image: the firmware stops each time a band goes down"; fi
if applied 0018 && ! applied 0026; then bad "0018 without 0026. Never install such an image: after a recovery that fails, the Wi-Fi stays off"; fi
if file 0015 || applied 0015; then bad "0015 is withdrawn. Never install such an image: the first client stops the firmware"; fi
[ $rc = 0 ] && echo "Wi-Fi patches: 0019 with 0020, 0018 with 0026, no 0015"
exit $rc
