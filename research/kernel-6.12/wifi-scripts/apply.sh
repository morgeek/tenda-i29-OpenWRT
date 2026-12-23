#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Puts i29.uc into a wifi-scripts tree (its files-ucode/, or the root of a system) and calls it from the netifd handler.
#   sh apply.sh <tree>
set -eu
here=$(cd "$(dirname "$0")" && pwd)
h=$1/lib/netifd/wireless/mac80211.sh
cp "$here/i29.uc" "$1/usr/share/ucode/wifi/i29.uc"
grep -q "wifi.i29" "$h" && exit 0
sed -i "s/^import { find_phy } from 'wifi.utils';\$/&\nimport * as i29 from 'wifi.i29';/; s/^\tvalidate('device', config);\$/&\n\ti29.prepare(data);/" "$h"
[ "$(grep -c "wifi\.i29\|i29\.prepare" "$h")" = 2 ] || { echo "wifi-scripts has changed: i29.uc is not called" >&2; exit 1; }
