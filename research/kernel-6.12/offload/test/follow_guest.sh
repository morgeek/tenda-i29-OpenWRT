# SPDX-License-Identifier: GPL-2.0-only
# Typed in the virtual machine by follow.sh: real commands on the real bridge. follow_test.c explains "run".
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
mount -t devtmpfs dev /dev; mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t debugfs debugfs /sys/kernel/debug
part=$1
p=/sys/module/follow_test/parameters
insmod /follow_test.ko
f=$(ls /sys/bus/platform/drivers/grx500-dsa/*/right_auto)

ok() { echo "TEST ok   $*"; }
bad() { echo "TEST FAIL $* | $(tr '\n' ' ' < $f)| $(cat $p/result)"; }
run() { echo "$*" > $p/run || bad "run $*"; }
want() { # want <pattern> <what>: right_auto shows it within 12 s, or <wait>/5. Meanwhile devices <talk> say hello each second
	w=0
	while ! grep -qE "$1" $f; do
		w=$((w + 1)); if [ $w -gt ${wait:-60} ]; then bad "$2: no \"$1\""; return; fi
		if [ -n "$talk" ] && [ $((w % 5)) = 1 ]; then run hello $talk; fi
		sleep 0.2
	done
	ok "$2"
}
talk=
now() { # now <pattern> <what>: right_auto shows it already
	if grep -qE "$1" $f; then ok "$2"; else bad "$2: not \"$1\""; fi
}
got() { # got <pattern> <what>: how the last frames arrived
	if grep -qE "$1" $p/result; then ok "$2"; else bad "$2: not \"$1\""; fi
}
lost() { # lost <what>: every frame has arrived
	set -- "$1" $(sed 's/[a-z]*=//g' $p/result)
	if [ $2 -gt 0 ] && [ $2 = $(($3 + $4)) ]; then ok "$1: $2 frames, $3 without the CPU"; else bad "$1: $(($2 - $3 - $4)) lost"; fi
}

through() { # through <what>: the loud flow never had to leave the direct way for long
	t=$(sed 's/.*through=//' $p/result)
	if [ $t -gt 0 ] && [ $t -le 400 ]; then ok "$1: through the bridge for $t ms at most"; else bad "$1: through the bridge for $t ms"; fi
}

# Devices 0 and 1 behind lan0, 2 and 3 behind lan1, 4 and 5 on the Wi-Fi, 6 on the guest Wi-Fi
ip link add br-lan type bridge; ip link add br-guest type bridge
for i in lan0 lan1 phy0-ap0; do ip link set $i master br-lan; ip link set $i up; done
ip link set br-lan up; ip link set br-guest up
run at 0 1 lan0; run at 2 3 lan1; run at 4 5 phy0-ap0; run at 6 6 phy0-ap1
run hello 0 5

rules() {
	if [ "$(cat $f)" = "state=off known=0 written=0 to=" ]; then ok "off when the router starts"; else bad "not off"; fi
	run send 4 0 3 10; got "sent=40 hw=0 sw=40 astray=0 entries=0" "off: all through the bridge"

	echo lan1 > $f; run hello 0 5
	want "^state=on known=4 written=2 to=lan1,$" "lan1: its two devices are written"
	run send 4 2 3 10; got "sent=20 hw=20 sw=0 astray=0 entries=2" "Wi-Fi to lan1 without the CPU"
	run send 0 2 3 10; got "sent=20 hw=20 sw=0 astray=0" "lan0 to lan1 without the CPU"
	run send 2 0 1 10; got "sent=20 hw=0 sw=20 astray=0" "lan1 to lan0 through the CPU"
	run send 2 4 5 10; got "sent=20 hw=0 sw=20 astray=0" "lan1 to Wi-Fi through the CPU"
	run send 2 3 3 10; got "sent=10 hw=0 sw=0 astray=0" "nothing comes back to lan1"

	echo "lan0 lan1" > $f; run hello 0 5
	want "^state=on known=4 written=4 to=lan0,lan1,$" "lan0 and lan1"
	run send 4 0 3 10; got "sent=40 hw=40 sw=0 astray=0" "Wi-Fi to both without the CPU"

	for i in lan9 phy0-ap0 "lan1 lan9" ""; do
		if echo "$i" 2> /dev/null > $f; then bad "accepted: $i"; else ok "refused: \"$i\""; fi
	done
	if echo "02:00:00:00:00:99 lan1" 2> /dev/null > ${f%auto}fdb; then bad "right_fdb"; else ok "right_fdb refused meanwhile"; fi
	want "^state=on known=4 written=4" "nothing has changed"

	blocked "phy0-ap1 is in another bridge" "ip link set phy0-ap1 master br-guest; ip link set phy0-ap1 up" "ip link set phy0-ap1 down"
	blocked "phy0-ap1 is in no bridge" "ip link set phy0-ap1 nomaster; ip link set phy0-ap1 up" "ip link set phy0-ap1 down"
	blocked "lan1 is in no bridge" "ip link set lan1 nomaster" "ip link set lan1 master br-lan"
	blocked "lan0 carries another interface" "ip link add link lan0 name lan0.10 type vlan id 10" "ip link del lan0.10"
	blocked "br-lan filters VLANs" "ip link set br-lan type bridge vlan_filtering 1" "ip link set br-lan type bridge vlan_filtering 0"
	blocked "br-lan forgets addresses too soon" "ip link set br-lan type bridge ageing_time 700" \
		"ip link set br-lan type bridge ageing_time 30000"
	blocked "lan1 is isolated" "bridge link set dev lan1 isolated on" "bridge link set dev lan1 isolated off"
	blocked "phy0-ap0 is locked" "bridge link set dev phy0-ap0 locked on" "bridge link set dev phy0-ap0 locked off"
	blocked "lan1 has a rate limit" "tc qdisc add dev lan1 root tbf rate 50mbit burst 64kb latency 100ms" "tc qdisc del dev lan1 root"
	blocked "phy0-ap0 has tc rules" "tc qdisc add dev phy0-ap0 clsact" "tc qdisc del dev phy0-ap0 clsact"
	blocked "br-lan has nftables rules" "run hook bridge" "run hook off"
	blocked "lan0 has nftables rules" "run hook lan0" "run hook off"
	blocked "lan1 has nftables rules" "run hook egress" "run hook off"
	blocked "lan1 does not forward yet" \
		"ip link set br-lan type bridge stp_state 1 forward_delay 200; ip link set lan1 down; ip link set lan1 up" \
		"ip link set br-lan type bridge stp_state 0"

	# What concerns only the way to the Wi-Fi does not matter: that way always goes through the CPU
	tc qdisc add dev phy0-ap0 root tbf rate 50mbit burst 64kb latency 100ms; bridge link set dev phy0-ap0 isolated on
	sleep 1.5; run count; got "entries=4" "a limit towards the Wi-Fi changes nothing"
	tc qdisc del dev phy0-ap0 root; bridge link set dev phy0-ap0 isolated off
	nft -f - <<-'EOF'
		table netdev t_wifi {
			chain in_w {
				type filter hook ingress device "phy0-ap1" priority 0; policy accept;
			}
		}
	EOF
	sleep 1.5; run count; got "entries=4" "per-Wi-Fi netdev ingress keeps wired offload active"
	nft delete table netdev t_wifi
}

blocked() { # blocked <reason> <what causes it> <what ends it>
	eval "$2" || bad "$2"
	want "^$1$" "$2"
	run count; got "entries=0 breach=0 late=0" "   the table is empty"
	eval "$3" || bad "$3"
	talk="0 5"; want "^state=on known=4 written=4" "   and filled again"; talk=
}

flows() {
	echo "lan0 lan1" > $f; run hello 0 5
	want "^state=on known=4 written=4" "on"
	run at 2 2 phy0-ap0; run hello 2 2; run count; got "entries=0" "a device goes from lan1 to the Wi-Fi: listen"
	now "known=3 written=0" "   it is off the list"
	run send 0 2 2 10; got "sent=10 hw=0 sw=10 astray=0" "   and followed at once"
	run at 3 3 lan0; run hello 3 3
	run send 4 3 3 10; got "sent=10 hw=0 sw=10 astray=0" "a device goes from lan1 to lan0: followed at once"
	want "^state=on known=3 written=3" "written again"
	run send 4 3 3 10; got "sent=10 hw=10 sw=0 astray=0" "and reached without the CPU"
	run stale 3; want "^state=on known=3 written=3" "the list has the wrong socket for it"
	run send 4 3 3 10; got "sent=10 hw=10 sw=0 astray=0" "   the bridge is asked before it is written"
	run link lan0 0; run count; got "entries=0 breach=0 late=0" "cable out of lan0: the table is empty"
	run link lan0 1; run at 2 3 lan1

	run at 16 215 lan1; run hello 16 215; run hello 0 5
	want "^state=on known=128 written=1(19|20) " "200 devices more: 128 are written, but for the eight or nine whose turn it is"
	run send 4 16 215 1; got "astray=0" "all are reached"; lost "200 devices"

	run fault 1; ip link set phy0-ap1 up
	want "^the switch does not answer$" "the switch does not answer"
	run fault 0
	want "^phy0-ap1 is in no bridge$" "it answers again"; run count; got "entries=0" "   the table is empty"
	ip link set phy0-ap1 down

	echo off > $f; want "^state=off known=0 written=0 to=$" "off"
	echo "02:00:00:00:00:99 lan1" > ${f%auto}fdb || bad "right_fdb"
	run count; got "entries=1" "right_fdb serves again"
	echo "lan0 lan1" > $f; run hello 0 5; run count; got "entries=0" "the hand-written address is gone"
	want "^state=on known=4 written=4" "and the bridge is followed again"
}

look() { # look <seconds>: what right_auto shows meanwhile, in /seen
	n=$(($1 * 10)); : > /seen
	while [ $n -gt 0 ]; do cat $f >> /seen; sleep 0.1; n=$((n - 1)); done
}

turns() { # each address is out for 1 s of 15
	echo "lan0 lan1" > $f; run hello 0 5
	want "^state=on known=4 written=4" "on"
	run flow 0 2 0 20; run flow 1 3 0
	look 17; run stop; got "astray=0 .*breach=0 late=0" "17 s, a loud flow to device 2 and a quiet one"; lost "17 s"
	through "   the loud one"
	if grep -q "written=3 " /seen; then ok "   the addresses leave in turns"; else bad "no turn: $(sort /seen | uniq -c | tr '\n' ' ')"; fi
	if grep -qE "state=[^o]|written=[0-2] " /seen; then bad "too many at a time: $(sort /seen | uniq -c | tr '\n' ' ')"; else ok "   one at a time"; fi

	ip link set br-lan type bridge ageing_time 800; run hello 0 5
	run flow 0 2 0 20; run flow 0 3 0
	look 20; run stop; got "astray=0 .*breach=0 late=0" "20 s with a bridge that forgets after 8 s"; lost "20 s"
	through "   the loud flow"
	if grep -q "known=[0-2] " /seen; then bad "the bridge forgets a device that sends"; else ok "   it has forgotten nobody who sends"; fi
	want "^state=on known=3 written=[23] " "   and device 1, silent, is forgotten"
}

moves() { # nobody says hello: the bridge has to notice it by itself, in 15 s, while a loud flow goes to device 2
	wait=80
	echo "lan0 lan1" > $f; run hello 0 5
	want "^state=on known=4 written=4" "on"
	run flow 0 2 0 20; run flow 3 1 0; sleep 1
	run at 3 3 phy0-ap0; want "known=3 " "device 3 goes from lan1 to the Wi-Fi without a word: found"
	sleep 1; run stop; through "   the loud flow"
	run send 0 3 3 10; got "sent=10 hw=0 sw=10 astray=0" "   and reached there"

	want "^state=on known=3 written=3" "written again"
	run flow 0 2 0 20; run flow 1 2 0; sleep 1
	run at 1 1 phy0-ap0; want "known=2 " "device 1, that only sends to the busy one, goes from lan0 to the Wi-Fi: found"
	sleep 1; run stop; through "   the loud flow"
	run send 2 1 1 10; got "sent=10 hw=0 sw=10 astray=0" "   and reached there"

	want "^state=on known=2 written=2" "written again"
	run flow 0 2 0 20; sleep 1
	bridge fdb del 02:00:00:00:01:02 dev lan1 master || bad "bridge fdb del"
	run count; now "^state=listening" "the bridge has forgotten device 2: listen"
	sleep 2; run stop; got "breach=0 late=0" "   it is there"; lost "   the loud flow"; through "   the loud flow"
}

changes() {
	ip link set br-lan type bridge ageing_time 800
	echo "lan0 lan1" > $f; run hello 0 5
	run flow 2 4 0; run flow 0 3 0; run flow 1 5 0; run flow 6 2 0
	(while :; do cat $f; sleep 0.1; done > /seen) & see=$!
	filled() { grep -c 'state=on .*written=[1-9]' /seen; }
	begin=$(date +%s); n=0	# 30 s, or longer on a busy computer
	while t=$(($(date +%s) - begin)); [ $t -lt 30 ] || { [ $t -lt 150 ] && [ "$(filled)" -le 20 ]; }; do
		n=$((n + 1)); sleep 0.$((n % 3 + 1))
		case $((n % 9)) in
		0) ip link set phy0-ap1 master br-guest; ip link set phy0-ap1 up; sleep 0.1; ip link set phy0-ap1 down;;
		1) ip link set phy0-ap1 nomaster; ip link set phy0-ap1 up; sleep 0.1; ip link set phy0-ap1 down;;
		2) run at 2 2 lan0; run hello 2 2;;
		3) run link lan1 0; run link lan1 1;;
		4) run at 2 2 lan1; run hello 2 2;;
		5) ip link set lan1 nomaster; ip link set lan1 master br-lan;;
		6) echo off > $f; echo "lan0 lan1" > $f; run hello 0 5;;
		7) bridge link set dev lan1 isolated on; bridge link set dev lan1 isolated off;;
		8) ip link set lan0 down; ip link set lan0 up;;
		esac
	done
	kill $see
	run count; got "hw=[1-9][0-9]* .*breach=0 late=0" "$n changes, no frame where the bridge forbids it: $(cat $p/result)"
	on=$(filled)
	if [ $on -gt 20 ]; then ok "filled $on times of $(grep -c state= /seen)"; else bad "filled $on times only: nothing tested"; fi
}

doc() { # the commands of the documentation, while a PC behind lan0 and one behind lan1 talk
	run flow 0 2 0
	sh -x /doc.sh > /doc.out 2>&1; sed 's/^/DOC /' /doc.out
	if grep -qiE "error|invalid|not found|can't|nonexistent|no such" /doc.out; then bad "a command failed"; else ok "typed"; fi
	if grep -q "^state=on known=[1-9][0-9]* written=[1-9]" /doc.out; then ok "it goes on"; else bad "it does not go on"; fi
	if [ "$(tail -n 1 /doc.out)" = "state=off known=0 written=0 to=" ]; then ok "and off"; else bad "it does not go off"; fi
}

$part
rmmod follow_test || bad "rmmod"
ip link del br-lan; ip link del br-guest
sleep 6; echo scan > /sys/kernel/debug/kmemleak; sleep 1; echo scan > /sys/kernel/debug/kmemleak
dmesg | grep -E "TEST |BUG|KASAN|WARNING|INFO:|Call Trace|refcount|kmemleak:|right_auto:"
echo "TEST END $part"
poweroff -f
