/* SPDX-License-Identifier: GPL-2.0-only
 * For tests/test_phy_line.py: the registers and /sys of tools/hwtest/phy_line.c come from the file named by
 * $PHY_FAKE. One line per register or file: "NAME value value ...". Each reading takes the next value, the last
 * one stays. Registers are in hexadecimal ("r10 3c00"), "-" is a reading that fails.
 */
static long clock_ms;

static long fake(const char *name, int base)
{
	static struct { char name[32]; int next; } seen[32];
	char line[4096], *w, *v = NULL;
	FILE *f = fopen(getenv("PHY_FAKE"), "r");
	int i = 0, k;

	while (i < 31 && seen[i].name[0] && strcmp(seen[i].name, name))
		i++;
	snprintf(seen[i].name, sizeof seen[i].name, "%s", name);
	while (f && fgets(line, sizeof line, f)) {
		w = strtok(line, " \n");
		if (!w || strcmp(w, name))
			continue;
		for (k = 0; (w = strtok(NULL, " \n")); k++) {
			v = w;
			if (k == seen[i].next)
				break;
		}
		seen[i].next++;
		break;
	}
	k = v && strcmp(v, "-") ? 1 : 0;
	base = k ? (int)strtol(v, NULL, base) : -1;
	if (f)
		fclose(f);
	return base;
}

static int mii(const char *ifn, int phy, int reg)
{
	char n[16];

	(void)ifn;
	(void)phy;
	snprintf(n, sizeof n, "r%d", reg);
	errno = EOPNOTSUPP;
	return (int)fake(reg < 0 ? "phy" : n, reg < 0 ? 10 : 16);
}

static long sysfs(const char *ifn, const char *what) { (void)ifn; return fake(what, 10); }
static void step(void) { clock_ms += STEP_MS; }
static void stamp(char *b, size_t n) { snprintf(b, n, "%ld.%ld", clock_ms / 1000, clock_ms % 1000 / 100); }
