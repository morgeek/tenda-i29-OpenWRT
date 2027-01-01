# Test kernel and userland for the fake WAV600 (see README.md). Nothing here is shipped.
# hostapd: the commit the OpenWrt port packages (older versions want a monitor interface)
FROM alpine:3.20 AS hostapd
ARG HOSTAP=ca266cc24d8705eb1a2a0857ad326e48b1408b20
RUN apk add --no-cache git gcc make musl-dev pkgconf linux-headers openssl-dev libnl3-dev
# Five tries: the site does not always answer (2026-12-31), and the commit is checked by its number anyway
RUN for i in 1 2 3 4 5; do git clone -q https://w1.fi/hostap.git /hostap && break; rm -rf /hostap; sleep $((i * 10)); done; cd /hostap && git checkout -q "$HOSTAP" && cd hostapd \
	&& grep -v '^CONFIG_VLAN_NETLINK' defconfig > .config && printf 'CONFIG_IEEE80211AC=y\nCONFIG_IEEE80211AX=y\nCONFIG_SAE=y\nCONFIG_NO_VLAN=y\nCONFIG_DEBUG_FILE=y\n' >> .config \
	&& make -s -j"$(nproc)" hostapd hostapd_cli
# The other side, for the network that joins another access point: same source (the image has both in one program, wpad)
RUN cd /hostap/wpa_supplicant && grep -vE '^CONFIG_(CTRL_IFACE_DBUS|DRIVER_WEXT|DRIVER_WIRED|SMARTCARD|PCSC|EAP)' defconfig > .config \
	&& printf 'CONFIG_SAE=y\nCONFIG_IEEE80211W=y\nCONFIG_DEBUG_FILE=y\n' >> .config && make -s -j"$(nproc)" wpa_supplicant wpa_cli

FROM alpine:3.20 AS rootfs
RUN apk add --no-cache libnl3 openssl iw iproute2 python3 wireless-regdb
COPY --from=hostapd /hostap/hostapd/hostapd /hostap/hostapd/hostapd_cli /hostap/wpa_supplicant/wpa_supplicant /hostap/wpa_supplicant/wpa_cli /usr/sbin/

FROM ubuntu:24.04
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
	build-essential flex bison bc libelf-dev libssl-dev python3 cpio curl xz-utils ca-certificates qemu-system-x86 patch
ARG LINUX=6.12.122
RUN curl -fsSL "https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-$LINUX.tar.xz" | tar -xJ && mv "linux-$LINUX" /linux
COPY kernel.config /linux/mock.config
WORKDIR /linux
RUN make -s tinyconfig && ./scripts/kconfig/merge_config.sh -m .config mock.config >/dev/null && make -s olddefconfig \
	&& make -s -j"$(nproc)" bzImage modules
COPY --from=rootfs / /rootfs
