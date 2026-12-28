// SPDX-License-Identifier: GPL-2.0-only
/*
 * What the PHY of an Ethernet socket knows about its line. Written for D12: lan0 loses its link for
 * 10 to 14 s, several times a day, and nothing in the log says why.
 *
 *   phy_line IFACE...            one reading
 *   phy_line -w SECONDS IFACE    watches: one line per change, one per drop, a summary at the end (or on Ctrl-C)
 *   phy_line -p ADDRESS IFACE    one reading of another PHY on the same management bus as IFACE
 *
 * For a night, from /tmp (RAM), it goes on when the SSH session ends:
 *   /tmp/phy_line -w 36000 lan0 >/tmp/phy_line.log 2>&1 &
 *
 * How to read it:
 *   idle errors while the link is up   the line is poor: cable, plugs, injector, or the i29's own socket.
 *                                      A good line at 1 Gb/s shows 0 for hours. Compare with lan1.
 *   signal lost first by us            what arrives is bad: the switch, the cable, the injector, our receiver
 *   signal lost first by the other     what we send is bad, or the switch's receiver
 *   both at once, no idle error        a cut, or one side that started its port again: look at the switch
 *   "master/slave conflict"            the negotiation itself fails: look at soc/997-i29-xway-phy-multi-port.patch
 *   "speed lowered"                    the PHY gave up 1 Gb/s for a moment
 *   after a drop, "other side heard"   late (6 s or more): it was silent, its port stopped or started again.
 *                                      At once: it was there, and the negotiation was tried several times
 *   after a drop, "marks CHANGED"      our PHY started again: it lost what the driver wrote when the port opened
 *                                      (registers 4, 9, 27). "marks in place" proves the contrary only if a PHY
 *                                      fresh from its start has other values: on the i29, -p 2 lan1 reads one
 *                                      that no driver has set
 *
 * It only reads: the PHY through the kernel (SIOCGMIIREG, five times a second at most) and /sys. It changes no
 * setting and sends no frame. Three registers start again when they are read, the idle errors, the events and "page
 * received" (register 6): nothing else in Linux 6.12 looks at them while the link is up. Register 1 is left alone, because
 * reading it would hide a short loss of the link from the kernel.
 *
 * Sources: IEEE 802.3 for registers 6, 9 and 10 (names of linux/mii.h); drivers/net/phy/intel-xway.c of Linux for
 * the events, register 26 of the Lantiq/Intel PHYs.
 *
 * Build, with the toolchain of an image (staging_dir/toolchain-* of the port, once built) or any OpenWrt SDK for mips_mips32:
 *   mips-openwrt-linux-musl-gcc -Os -static -march=mips32 -mno-mips16 -msoft-float -o phy_line phy_line.c
 */
#include <errno.h>
#include <net/if.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include <linux/mii.h>
#include <linux/sockios.h>

#define ISTAT 26
#define STEP_MS 200
#define PAGE_RECEIVED 0x0002	/* register 6: the other side sent its offer; cleared by the reading */
#define NMARKS 3

static volatile sig_atomic_t stop;
static void on_signal(int s) { (void)s; stop = 1; }

#ifndef PHY_FAKE
static int sock;

/* reg < 0: the address of the PHY */
static int mii(const char *ifn, int phy, int reg)
{
	struct mii_ioctl_data d = { .phy_id = (unsigned short)phy, .reg_num = (unsigned short)(reg < 0 ? 0 : reg) };
	struct ifreq r;

	memset(&r, 0, sizeof r);
	snprintf(r.ifr_name, sizeof r.ifr_name, "%s", ifn);
	memcpy(&r.ifr_ifru, &d, sizeof d);
	if (ioctl(sock, reg < 0 ? SIOCGMIIPHY : SIOCGMIIREG, &r) < 0)
		return -1;
	memcpy(&d, &r.ifr_ifru, sizeof d);
	return reg < 0 ? d.phy_id : d.val_out;
}

static long sysfs(const char *ifn, const char *what)
{
	char p[96], b[32] = "";
	FILE *f;

	snprintf(p, sizeof p, "/sys/class/net/%s/%s", ifn, what);
	f = fopen(p, "r");
	if (!f)
		return -1;
	if (!fgets(b, sizeof b, f))	/* "carrier" of an interface that is down cannot be read */
		b[0] = 0;
	fclose(f);
	return b[0] ? strtol(b, NULL, 10) : -1;
}

static void step(void) { usleep(STEP_MS * 1000); }

static void stamp(char *b, size_t n)
{
	struct timespec u, w;
	struct tm t;

	clock_gettime(CLOCK_BOOTTIME, &u);
	clock_gettime(CLOCK_REALTIME, &w);
	localtime_r(&w.tv_sec, &t);
	snprintf(b, n, "%02d:%02d:%02d.%ld up=%ld.%ld", t.tm_hour, t.tm_min, t.tm_sec, w.tv_nsec / 100000000,
		 (long)u.tv_sec, u.tv_nsec / 100000000);
}
#else
#include "phy_line_fake.h"	/* the test: the same three functions, with values from a file */
#endif

static const char *ok(int v) { return v ? "ok" : "LOST"; }

static void events(char *b, size_t n, int v)
{
	static const struct { int bit; const char *name; } e[] = {
		{ 14, "master/slave conflict" }, { 11, "negotiation error" }, { 10, "negotiation complete" },
		{ 5, "speed lowered" }, { 4, "polarity changed" }, { 3, "pairs swapped" }, { 2, "duplex changed" },
		{ 1, "speed changed" }, { 0, "link changed" },
	};
	size_t used = 0;

	snprintf(b, n, "none");
	for (unsigned i = 0; i < sizeof e / sizeof e[0]; i++)
		if ((v >> e[i].bit & 1) && used < n)
			used += (size_t)snprintf(b + used, n - used, "%s%s", used ? ", " : "", e[i].name);
}

static int lantiq(const char *ifn, int phy)
{
	return mii(ifn, phy, MII_PHYSID1) == 0xd565 && (mii(ifn, phy, MII_PHYSID2) & 0xff00) == 0xa400;
}

/* what the driver writes when the port opens, and nobody after: a PHY that starts again loses it */
static const int mark_reg[NMARKS] = { MII_ADVERTISE, MII_CTRL1000, 27 };

static void read_marks(const char *ifn, int phy, int *m)
{
	for (int i = 0; i < NMARKS; i++)
		m[i] = mii(ifn, phy, mark_reg[i]);
}

/* returns 1 if a mark changed */
static int compare_marks(char *b, size_t n, const int *was, const int *now)
{
	size_t used = 0;

	snprintf(b, n, "marks in place");
	for (int i = 0; i < NMARKS; i++)
		if (was[i] >= 0 && now[i] >= 0 && now[i] != was[i] && used < n)
			used += (size_t)snprintf(b + used, n - used, "%s %d=%04x->%04x", used ? "" : "marks CHANGED",
						 mark_reg[i], (unsigned)was[i] & 0xffff, (unsigned)now[i] & 0xffff);
	return used > 0;
}

/* other: the address of another PHY of the same bus, or -1 for the one of the socket */
static int report(const char *ifn, int other)
{
	int phy = other < 0 ? mii(ifn, 0, -1) : other, c, s;
	char b[200];

	if (phy < 0) {
		fprintf(stderr, "%s: %s\n", ifn, strerror(errno));
		return 1;
	}
	c = mii(ifn, phy, MII_CTRL1000);
	s = mii(ifn, phy, MII_STAT1000);
	printf("%s: PHY %d, ID %04x%04x, ", ifn, phy,
	       (unsigned)mii(ifn, phy, MII_PHYSID1) & 0xffff, (unsigned)mii(ifn, phy, MII_PHYSID2) & 0xffff);
	if (other < 0)
		printf("carrier %ld, %ld changes since the start\n", sysfs(ifn, "carrier"), sysfs(ifn, "carrier_changes"));
	else
		printf("another PHY of the same bus\n");
	if (c < 0 || s < 0 || s == 0xffff) {
		fprintf(stderr, "%s: the PHY does not answer\n", ifn);
		return 1;
	}
	printf("  1 Gb/s: offered by us %s, by the other side %s; we are the %s%s; conflict %s\n",
	       c & ADVERTISE_1000FULL ? "yes" : "NO", s & LPA_1000FULL ? "yes" : "NO",
	       s & LPA_1000MSRES ? "master" : "slave",
	       c & CTL1000_ENABLE_MASTER ? " (forced)" : c & CTL1000_PREFER_MASTER ? " (we ask for master)" : "",
	       s & LPA_1000MSFAIL ? "YES" : "no");
	printf("  receivers: ours %s, the other side's %s\n", ok(s & LPA_1000LOCALRXOK), ok(s & LPA_1000REMRXOK));
	printf("  idle errors since the last reading: %d%s\n", s & 0xff, (s & 0xff) == 0xff ? " or more" : "");
	if (lantiq(ifn, phy)) {
		events(b, sizeof b, mii(ifn, phy, ISTAT));
		printf("  events since the last reading: %s\n", b);
	}
	printf("  registers:");
	for (int r = 4; r <= 30; r++)
		if (r != MII_CTRL1000 && r != MII_STAT1000 && (r < 7 || (r > 15 && r != ISTAT)))
			printf(" %d=%04x", r, (unsigned)mii(ifn, phy, r) & 0xffff);
	printf(" 9=%04x 10=%04x\n", (unsigned)c, (unsigned)s);
	return 0;
}

static int watch(const char *ifn, long seconds)
{
	int phy = mii(ifn, 0, -1), was = -1, up = -1, xway, first[3] = { 0 };
	int mark[NMARKS], now[NMARKS], silent = 0, tries = 0, restarts = 0;
	long steps = seconds * 1000 / STEP_MS, n, drops = 0, errors = 0, bunch = 0, bad = 0;
	long lost = -1, heard = -1;	/* the steps where a drop began and where the other side spoke again */
	const int both = LPA_1000LOCALRXOK | LPA_1000REMRXOK;
	char b[200], t[64], h[64];

	if (phy < 0) {
		fprintf(stderr, "%s: %s\n", ifn, strerror(errno));
		return 1;
	}
	signal(SIGINT, on_signal);
	signal(SIGTERM, on_signal);
	signal(SIGHUP, SIG_IGN);
	xway = lantiq(ifn, phy);
	read_marks(ifn, phy, mark);
	mii(ifn, phy, MII_EXPANSION);	/* forgets the page of the last negotiation */
	for (n = 0; n < steps && !stop; n++, step()) {
		int s = mii(ifn, phy, MII_STAT1000), c = (int)sysfs(ifn, "carrier"), ev = 0, rx;

		if (s < 0 || s == 0xffff) {	/* the interface is down, or the PHY does not answer */
			bad++;
			silent += lost >= 0;
			continue;
		}
		rx = s & both;
		/* a count only means something while both receivers are locked */
		if (rx == both && was == rx) {
			errors += s & 0xff;
			bunch += s & 0xff;
		}
		if (xway && (n % 5 == 0 || rx != was || c != up || lost >= 0))
			ev = mii(ifn, phy, ISTAT);
		if (rx != was || c != up || ev > 0 || (bunch && n % 50 == 49)) {
			stamp(t, sizeof t);
			events(b, sizeof b, ev < 0 ? 0 : ev);
			printf("%s %s link=%s ours=%s theirs=%s %s idle_errors=%ld events=%s%s\n", t, ifn,
			       c == 1 ? "up" : c ? "off" : "down", ok(rx & LPA_1000LOCALRXOK), ok(rx & LPA_1000REMRXOK),
			       s & LPA_1000MSFAIL ? "CONFLICT" : s & LPA_1000MSRES ? "master" : "slave", bunch, b,
			       n ? "" : " (first reading: all since the start of the PHY)");
			bunch = 0;
		}
		if (lost < 0 && was == both && up == 1 && (rx != both || c != 1)) {
			lost = n;
			heard = -1;
			silent = tries = 0;
		}
		if (lost >= 0) {
			int page = heard < 0 ? mii(ifn, phy, MII_EXPANSION) : -1;

			if (page >= 0 && page != 0xffff && (page & PAGE_RECEIVED))
				heard = n;
			tries += ev > 0 && (ev >> 10 & 1);
		}
		if (was == both && rx != was)
			first[rx == LPA_1000REMRXOK ? 0 : rx == LPA_1000LOCALRXOK ? 1 : 2]++;
		if (up == 1 && c != 1)
			drops++;
		if (lost >= 0 && rx == both && c == 1) {
			read_marks(ifn, phy, now);
			restarts += compare_marks(b, sizeof b, mark, now);
			memcpy(mark, now, sizeof mark);
			mii(ifn, phy, MII_EXPANSION);
			if (heard < 0)
				snprintf(h, sizeof h, "not heard");
			else
				snprintf(h, sizeof h, "heard after %ld.%ld s", (heard - lost) * STEP_MS / 1000,
					 (heard - lost) * STEP_MS % 1000 / 100);
			stamp(t, sizeof t);
			printf("%s %s back after %ld.%ld s: other side %s, negotiation completed in %d readings, "
			       "%d readings without an answer, %s\n", t, ifn, (n - lost) * STEP_MS / 1000,
			       (n - lost) * STEP_MS % 1000 / 100, h, tries, silent, b);
			lost = -1;
		}
		was = rx;
		up = c;
	}
	printf("summary: %s watched for %ld s, %ld drops of the link, %ld idle errors while it was up\n", ifn,
	       n * STEP_MS / 1000, drops, errors);
	printf("signal lost first: by us %d, by the other side %d, both within 0.2 s %d\n", first[0], first[1], first[2]);
	if (restarts)
		printf("marks of the driver lost %d times: our PHY started again\n", restarts);
	if (bad)
		printf("%ld readings failed\n", bad);
	return 0;
}

int main(int argc, char **argv)
{
	int i = 1, rc = 0, other = -1;
	long w = 0;
	char *end;

	setvbuf(stdout, NULL, _IOLBF, 0);
	if (argc == 4 && !strcmp(argv[1], "-w")) {
		w = strtol(argv[2], NULL, 10);
		i = 3;
	}
	if (argc == 4 && !strcmp(argv[1], "-p")) {
		other = (int)strtol(argv[2], &end, 10);
		if (*end || end == argv[2] || other < 0 || other > 31)
			argc = 0;
		i = 3;
	}
	if (argc < 2 || argv[i][0] == '-' || (i == 3 && other < 0 && (w < 1 || w > 1000000))) {
		fprintf(stderr, "usage: phy_line IFACE...  |  phy_line -w SECONDS IFACE  |  phy_line -p ADDRESS IFACE\n");
		return 2;
	}
#ifndef PHY_FAKE
	sock = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
	if (sock < 0) {
		perror("socket");
		return 1;
	}
#endif
	if (w)
		return watch(argv[i], w);
	for (; i < argc; i++)
		rc |= report(argv[i], other);
	return rc;
}
