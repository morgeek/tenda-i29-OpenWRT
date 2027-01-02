#!/usr/bin/env lua5.1
-- Automated unit tests for real helper functions in luci-app-i29-pro/usr/libexec/rpcd/i29pro.

local function u32(x)
	return x % 4294967296
end

local function bit_band2(a, b)
	a, b = u32(a), u32(b)
	local res, p = 0, 1
	for _ = 0, 31 do
		local ra = a % 2
		local rb = b % 2
		if ra == 1 and rb == 1 then res = res + p end
		a = (a - ra) / 2
		b = (b - rb) / 2
		p = p * 2
	end
	return res
end

local function bit_band(...)
	local n = select("#", ...)
	local r = select(1, ...)
	for i = 2, n do r = bit_band2(r, select(i, ...)) end
	return u32(r)
end

local function bit_bor2(a, b)
	a, b = u32(a), u32(b)
	local res, p = 0, 1
	for _ = 0, 31 do
		local ra = a % 2
		local rb = b % 2
		if ra == 1 or rb == 1 then res = res + p end
		a = (a - ra) / 2
		b = (b - rb) / 2
		p = p * 2
	end
	return res
end

local function bit_bor(...)
	local n = select("#", ...)
	local r = select(1, ...)
	for i = 2, n do r = bit_bor2(r, select(i, ...)) end
	return u32(r)
end

local function bit_bxor2(x, y)
	x, y = u32(x), u32(y)
	local res, p = 0, 1
	for _ = 0, 31 do
		local rx = x % 2
		local ry = y % 2
		if rx ~= ry then res = res + p end
		x = (x - rx) / 2
		y = (y - ry) / 2
		p = p * 2
	end
	return res
end

local function bit_bxor(...)
	local n = select("#", ...)
	local r = select(1, ...)
	for i = 2, n do r = bit_bxor2(r, select(i, ...)) end
	return u32(r)
end

package.preload["nixio"] = function()
	return {
		getpid = function() return 123 end,
		bit = {
			band = bit_band,
			bor  = bit_bor,
			bxor = bit_bxor
		}
	}
end

package.preload["nixio.fs"] = function()
	return {
		readfile = function() return nil end,
		stat = function() return nil end,
		lstat = function() return nil end,
		dir = function() return nil end,
		chmod = function() return true end,
		remove = function() return true end,
		statvfs = function() return nil end,
		access = function() return false end
	}
end

package.preload["luci.jsonc"] = function()
	return {
		parse = function() return {} end,
		stringify = function() return "{}" end
	}
end

arg = { "--export-test" }
local mod = assert(dofile("luci-app-i29-pro/usr/libexec/rpcd/i29pro"))

-- 1. RFC 6238 SHA-1 TOTP & Base32 tests
local b32_rfc = mod.base32_encode("12345678901234567890")
assert(b32_rfc == "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", "Unexpected Base32 RFC vector: " .. tostring(b32_rfc))
assert(mod.base32_decode(b32_rfc) == "12345678901234567890", "Base32 decode mismatch")
assert(mod.totp_code_for_step("12345678901234567890", 1) == "287082", "RFC 6238 t=59 mismatch")
assert(mod.totp_verify(b32_rfc, "287082", 59), "totp_verify t=59 failed")
assert(mod.totp_verify(b32_rfc, "287082", 59 + 30), "totp_verify +/-1 step window failed")
assert(not mod.totp_verify(b32_rfc, "287082", 59 + 90), "totp_verify expired code accepted")
assert(mod.totp_verify(b32_rfc, "081804", 1111111109), "RFC 6238 t=1111111109 failed")
assert(mod.totp_verify(b32_rfc, "050471", 1111111111), "RFC 6238 t=1111111111 failed")
assert(mod.totp_match_step(b32_rfc, "287082", 59) == 1, "totp_match_step must return the matched step")
assert(mod.totp_match_step(b32_rfc, "287082", 89) == 1, "totp_match_step -1 window must return original step")
assert(mod.totp_match_step(b32_rfc, "28708", 59) == nil, "5-digit code accepted")
assert(mod.totp_match_step(b32_rfc, "000000", 59) == nil, "Wrong code accepted")
assert(mod.totp_match_step("", "287082", 59) == nil, "Empty secret accepted")

-- 1b. Server-side 2FA gate & brute-force throttle
local SID = "0123456789abcdef0123456789abcdef"
assert(mod.valid_ubus_sid(SID))
assert(not mod.valid_ubus_sid("0123") and not mod.valid_ubus_sid(SID .. "0") and not mod.valid_ubus_sid("../../etc/shadow00000000000000000"))
assert(not mod.totp_gate_blocks("rebootSystem", SID, false, false), "Gate must be open when 2FA is disabled")
assert(mod.totp_gate_blocks("rebootSystem", SID, true, false), "Unverified session must be blocked on write methods")
assert(mod.totp_gate_blocks("restoreBackup", SID, true, false))
assert(mod.totp_gate_blocks("someFutureMethod", SID, true, false), "Unknown/new methods must be gated by default")
assert(not mod.totp_gate_blocks("rebootSystem", SID, true, true), "Verified session must pass")
assert(not mod.totp_gate_blocks("manageTotp", SID, true, false), "manageTotp (verify) must stay reachable")
assert(not mod.totp_gate_blocks("getTotpStatus", SID, true, false))
assert(not mod.totp_gate_blocks("getStatus", SID, true, false), "Read-only telemetry stays reachable")
assert(not mod.totp_gate_blocks("rebootSystem", nil, true, false), "Local ubus callers (no sid) are not gated")
for name, m in pairs(mod.methods) do
	assert(type(m.call) == "function", "method without call: " .. name)
end
-- Every 2FA-exempt method must be a read-ACL method (or manageTotp itself): a write
-- method must never be added to TOTP_UNGATED by mistake.
do
	local f = assert(io.open("luci-app-i29-pro/usr/share/rpcd/acl.d/luci-app-i29-pro.json"))
	local acl = f:read("*a"); f:close()
	local read_blk = assert(acl:match('"read"%s*:%s*(%b{})'), "ACL read block not found")
	local i29_read = assert(read_blk:match('"i29pro"%s*:%s*(%b[])'), "ACL i29pro read list not found")
	local readset = {}
	for m in i29_read:gmatch('"([%w_]+)"') do readset[m] = true end
	for m in pairs(mod.TOTP_UNGATED) do
		assert(m == "manageTotp" or readset[m], "2FA-exempt method is not read-only in the ACL: " .. m)
	end
	assert(not readset.scanRf and not readset.pollFleetPeers, "scanRf/pollFleetPeers must require write ACL")
end
assert(mod.totp_fail_count(nil, 1000) == 0)
assert(mod.totp_fail_count("4 1000", 1100) == 4)
assert(mod.totp_fail_count("5 1000", 1300) == 5, "Lockout must hold for 300 s")
assert(mod.totp_fail_count("5 1000", 1301) == 0, "Lockout must expire after 300 s")
assert(mod.totp_fail_count("garbage", 1000) == 0)
assert(mod.totp_fail_count("5 9000", 1000) == 0, "The clock went back: no lock until it is there again")

-- 2. Config Diff secret redaction tests
local secrets = {
	"\toption key 'SuperSecretWifiPass'",
	"\toption password 'MyPassword123'",
	"\toption secret 'TopSecret'",
	"\toption metrics_token 'tok123456'",
	"\toption auth_secret 'acme_key_123'",
	"\toption passphrase 'backup_pass'"
}
for _, ln in ipairs(secrets) do
	local red = mod.redact_cfg_line(ln)
	assert(red:find("'***REDACTED***'", 1, true), "Secret NOT redacted: " .. ln .. " -> " .. tostring(red))
	assert(not red:find("SuperSecret", 1, true) and not red:find("MyPassword", 1, true) and not red:find("acme_key", 1, true))
end
assert(mod.redact_cfg_line("\toption community 'house-word'") == "\toption community '***REDACTED***'", "SNMP community not redacted")
assert(mod.redact_cfg_line("\toption channel '36'") == "\toption channel '36'", "Non-secret modified")
assert(mod.redact_cfg_line("\toption key_type 'ec'") == "\toption key_type 'ec'", "key_type modified")

-- 3. Input validation tests
assert(mod.valid_host_ipv4("192.168.1.7") and mod.valid_rfc1918_ip("192.168.1.7"))
assert(mod.valid_peer_host("192.168.1.7") and not mod.valid_peer_host("192.168.001.7"))
assert(mod.valid_rfc1918_ip("10.0.0.1") and mod.valid_rfc1918_ip("172.16.5.2"))
assert(not mod.valid_rfc1918_ip("8.8.8.8") and not mod.valid_host_ipv4("127.0.0.1"))
assert(not mod.valid_host_ipv4("256.1.1.1") and not mod.valid_host_ipv4("0.0.0.0"))
assert(not mod.valid_ipv4("010.1.1.1") and not mod.valid_ipv4("192.168.1.0000000007"), "One address, one spelling: 010 is 8 for some programs")
assert(mod.valid_ipv6_cidr("fd00::1/64") and not mod.valid_ipv6_cidr("fd00::1 /64") and not mod.valid_ipv6_cidr("fd00::1\nx/64"))
-- traceroute ends before rpcd stops the call, 30 s, and loses the whole answer: hops x questions x seconds
do
	local f = assert(io.open("luci-app-i29-pro/usr/libexec/i29pro/system_methods.lua"))
	local hops, asked, wait = f:read("*a"):match('"traceroute %-m (%d+) %-q (%d+) %-w (%d+) %-n'); f:close()
	assert(hops and hops * asked * wait <= 25, "traceroute may last too long for rpcd")
end

-- Network masks: no holes, and a home network has room for two devices
assert(mod.mask_len("255.255.255.0") == 24 and mod.mask_len("255.255.255.255") == 32 and mod.mask_len("0.0.0.0") == 0
	and mod.mask_len("128.0.0.0") == 1 and mod.mask_len("255.255.254.0") == 23)
for _, m in ipairs({ "255.0.255.0", "0.255.255.255", "255.255.255.1", "255.255.255.253", "1.2.3.4", "256.0.0.0", "24", "", "255.255.255" }) do
	assert(mod.mask_len(m) == nil, m)
end
assert(mod.lan_mask_ok("255.255.255.0") and mod.lan_mask_ok("255.0.0.0") and mod.lan_mask_ok("255.255.255.252"))
assert(not mod.lan_mask_ok("255.255.255.254") and not mod.lan_mask_ok("255.255.255.255") and not mod.lan_mask_ok("254.0.0.0")
	and not mod.lan_mask_ok("255.0.255.0") and not mod.lan_mask_ok("0.0.0.0"))
local test_pin = "sha256//AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
assert(mod.valid_spki_pin(test_pin), "Canonical sha256 SPKI pin rejected")
assert(not mod.valid_spki_pin("sha256//AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB="), "Non-canonical Base64 pad bits accepted")
assert(not mod.valid_spki_pin("sha256//AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=="), "Padded SPKI pin accepted")
assert(not mod.valid_spki_pin("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="), "SPKI pin without algorithm prefix accepted")
assert(mod.valid_peer_token("fleetSecret_123") and not mod.valid_peer_token("bad token 123"))
assert(mod.valid_mac("02:00:00:00:00:aa") and not mod.valid_mac("zz:00:00:00:00:01") and not mod.valid_mac("02-00-00-00-00-01"))
assert(mod.valid_txlimit(0) and mod.valid_txlimit(20) and mod.valid_txlimit(23) and mod.valid_txlimit(30))
assert(not mod.valid_txlimit(7) and not mod.valid_txlimit(31) and not mod.valid_txlimit(20.5) and not mod.valid_txlimit("bad"))
assert(mod.valid_cpu_profile("performance") and mod.valid_cpu_profile("balanced") and mod.valid_cpu_profile("eco"))
do	-- a value that the kernel takes a moment later is waited for, a value that never comes is not waited for long
	local reads, waits = 0, 0
	local late = function() reads = reads + 1; return reads >= 4 and 800 or 150 end
	local is800, wait = function(v) return v == 800 end, function() waits = waits + 1 end
	assert(mod.settle(late, is800, wait) == 800 and reads == 4 and waits == 3)
	waits = 0
	assert(mod.settle(function() return 150 end, is800, wait) == 150 and waits == 10)
end
do	-- channel, width: what the radio cannot start on is refused, the radar check is counted
	local function plan(ch, ht, w, cac)
		local a, b = mod.radio_plan("5g", ch, ht)
		assert(a == w and (w == nil or b == cac), ch .. " " .. ht .. ": " .. tostring(a) .. " " .. tostring(b))
	end
	plan("auto", "VHT80"); plan("132", "VHT80"); plan("140", "VHT40"); plan("132", "VHT160")
	plan("36", "VHT80", 80, 0); plan("48", "VHT160", 160, 60); plan("52", "VHT20", 20, 60); plan("64", "VHT80", 80, 60)
	plan("112", "VHT80", 80, 60); plan("100", "VHT160", 160, 600); plan("116", "VHT20", 20, 60); plan("116", "VHT40", 40, 600)
	plan("136", "auto", 40, 60); plan("140", "auto", 20, 60); plan("44", "auto", 80, 0)
	assert(mod.radio_plan("24g", "auto", "VHT20") == nil and mod.radio_plan("24g", "6", "auto") == 20)
end
assert(not mod.valid_cpu_profile("powersave") and not mod.valid_cpu_profile(""))

-- 4. restoreBackup archive path allowlist / traversal tests
assert(mod.restore_allowed_rel("etc/config/wireless"))
assert(mod.restore_allowed_rel("etc/i29pro_txlimit"))
assert(mod.restore_allowed_rel("etc/i29pro_cpu.profile"))
assert(not mod.restore_allowed_rel("/etc/config/wireless"), "Absolute path must be rejected")
assert(not mod.restore_allowed_rel("../etc/shadow"), "Traversal must be rejected")
assert(not mod.restore_allowed_rel("etc/config/../../etc/shadow"), "Nested traversal must be rejected")
assert(not mod.restore_allowed_rel("etc/shadow"), "etc/shadow must be rejected")
assert(not mod.restore_allowed_rel("usr/bin/malicious"), "Non-config path must be rejected")
assert(mod.restore_allowed_rel("etc/hostapd.psk.radio1_0") and mod.restore_allowed_rel("etc/i29acme/account.key"))
assert(mod.restore_allowed_rel("etc/hotplug.d/net/99-i29-rps"))
assert(mod.restore_allowed_rel("etc/uhttpd.crt") and mod.restore_allowed_rel("etc/uhttpd.key"))
-- Shell metacharacters in allowlisted prefixes (previously reached `mkdir -p '%s'` / `chmod 600 %s`)
for _, evil in ipairs({
	"etc/config/a';reboot;'/f", "etc/hostapd.psk.x;reboot", "etc/config/$(reboot)",
	"etc/config/`id`", "etc/config/a b", "etc/config/a\nb", "etc/config/a|b", "etc/config/a&b",
	"etc/config/a\\b", "etc/config/a\"b", "etc/config//wireless", ""
}) do
	assert(not mod.restore_allowed_rel(evil), "Unsafe archive name accepted: " .. evil)
end

-- 4a. Secret redaction in API output
assert(mod.redact_url("") == "")
assert(mod.redact_url("https://hooks.example.com/dns/SECRET?token=abc") == "https://hooks.example.com/...")
assert(mod.redact_url("https://hooks.example.com?key=abc") == "https://hooks.example.com/...")
assert(mod.redact_url("garbage") == "configured")
local rc = mod.redact_cmdline("uclient-fetch -qO- --header=Authorization: Bearer s3cr3tTok_9 https://10.0.0.2:443/x")
assert(not rc:find("s3cr3tTok_9", 1, true) and rc:find("Bearer ***", 1, true), rc)

-- 4b. restoreBackup file modes: secrets 0600 even if previously looser, exec hooks kept executable
assert(mod.restore_file_mode("etc/i29pro_totp.secret", 644) == 600)
assert(mod.restore_file_mode("etc/i29pro_fleet.json", nil) == 600)
assert(mod.restore_file_mode("etc/hostapd.psk.radio1_0", 644) == 600)
assert(mod.restore_file_mode("etc/i29acme/account.key", nil) == 600)
assert(mod.restore_file_mode("etc/dropbear/authorized_keys", nil) == 600)
assert(mod.restore_file_mode("etc/config/i29mqtt", 644) == 600, "broker password readable")
assert(mod.restore_file_mode("etc/dropbear/dropbear_ed25519_host_key", nil) == 600)
assert(mod.restore_file_mode("etc/uhttpd.key", 644) == 600 and mod.restore_file_mode("etc/uhttpd.crt", nil) == 644)
assert(mod.restore_file_mode("etc/rc.button/reset", 755) == 755, "reset button lost its exec bit")
assert(mod.restore_file_mode("etc/rc.button/reset", nil) == 755)
assert(mod.restore_file_mode("etc/hotplug.d/net/99-i29-rps", nil) == 755)
assert(mod.restore_file_mode("etc/config/wireless", 600) == 600, "existing mode must be kept")
assert(mod.restore_file_mode("etc/config/network", nil) == 644)
assert(mod.restore_file_mode("etc/config/network", 4755) == 644, "setuid modes must not be restored")

-- 5. Fleet TLS pinning: the Bearer token goes through a FIFO stdin, never the command line.
do
	local fs_stub, nixio_stub = require "nixio.fs", require "nixio"
	local old_stat, old_chmod, old_remove = fs_stub.stat, fs_stub.chmod, fs_stub.remove
	local old_pid, old_execute = nixio_stub.getpid, os.execute
	local old_open, old_popen = io.open, io.popen
	local token = "fleetSecret_123"
	local fifo_contents, command, launches, reader = nil, nil, 0, false
	fs_stub.stat = function() return { type = "reg" } end
	fs_stub.chmod = function() return true end
	fs_stub.remove = function() return true end
	nixio_stub.getpid = function() return 321 end
	os.execute = function(cmd) assert(cmd:find("mkfifo", 1, true)); return 0 end
	io.open = function(path, mode)
		assert(path:match("^/var/run/i29peer%-token%-321%-%d+$"), "Unexpected fleet FIFO path")
		if mode == "r" then -- its own reader, so that a helper that is gone already does not kill the plugin
			reader = true
			return { close = function() reader = false; return true end }
		end
		assert(mode == "w")
		return {
			write = function(_, value) assert(reader, "no reader of its own before the token is written"); fifo_contents = value; return true end,
			close = function() assert(reader, "its own reader went first"); return true end
		}
	end
	io.popen = function(cmd, mode)
		launches = launches + 1
		command = cmd
		assert(mode == "r")
		return {
			read = function() return "{}" end,
			close = function() return true end
		}
	end
	local status, err = mod.peer_status({ host = "192.168.1.8", port = 443, pin = test_pin, token = token })
	assert(type(status) == "table" and not err)
	assert(fifo_contents == token, "Bearer token was not sent on stdin")
	assert(not reader, "the pipe stays open")
	assert(command and not command:find(token, 1, true), "Bearer token appeared on the command line")
	assert(command:find(test_pin, 1, true) and command:find("https://192.168.1.8:443/cgi-bin/status.json", 1, true))
	local missing, missing_err = mod.peer_status({ host = "192.168.1.8", port = 443, token = token })
	assert(missing == nil and missing_err == "pin_required" and launches == 1, "Unpinned peer was polled")
	fs_stub.stat, fs_stub.chmod, fs_stub.remove = old_stat, old_chmod, old_remove
	nixio_stub.getpid, os.execute = old_pid, old_execute
	io.open, io.popen = old_open, old_popen
end

-- 802.11r/k: the real state comes from hostapd, not from steerd (real i29 captures of 2026-12-16)
do
	local dir = "tests/fixtures/stock-2026-12-16/"
	local function slurp(path)
		local f = assert(io.open(path, "r"), "missing fixture " .. path)
		local s = f:read("*a")
		f:close()
		return s
	end
	assert(slurp(dir .. "1-fixtures/getSteering__uci_steerd.txt"):find("dot11r_enable='1'", 1, true), "fixture: steerd wants 802.11r")
	for _, phy in ipairs({ "phy0", "phy1" }) do
		local conf = slurp(dir .. "3-wifi/hostapd-" .. phy .. ".conf.redacted.txt")
		assert(conf:find("wpa_key_mgmt=", 1, true), "fixture: no key management in " .. phy)
		local r = mod.parse_hostapd_roaming(conf)
		assert(r.dot11r == false and r.dot11k == false, "802.11r/k reported active on the stock config of " .. phy)
	end
	local on = mod.parse_hostapd_roaming("bss=wlan2.1\nwpa_key_mgmt=WPA-PSK FT-PSK SAE FT-SAE\nrrm_neighbor_report=1\n")
	assert(on.dot11r == true and on.dot11k == true, "802.11r/k not detected when enabled")
	assert(mod.parse_hostapd_roaming("wpa_key_mgmt=FT-PSK").dot11r == true, "FT-PSK alone not detected")
	assert(mod.parse_hostapd_roaming("#wpa_key_mgmt=FT-PSK\nrrm_neighbor_report=0\nssid=FT-x").dot11r == false)
	assert(mod.parse_hostapd_roaming(nil).dot11r == false)
end

-- NAS backup: the key line is restricted to the exporter, and turning it off leaves every other key
do
	local k = "ssh-ed25519 " .. string.rep("A", 68) .. " admin@nas"
	local pub = assert(mod.nas_valid_pubkey(k))
	assert(pub == "ssh-ed25519 " .. string.rep("A", 68), "comment not dropped: " .. pub)
	local line = mod.nas_key_line(pub)
	assert(line == 'command="/usr/libexec/i29-cfgexport",restrict ' .. pub .. " i29-nas-backup", line)
	assert(mod.nas_valid_pubkey("ssh-dss " .. string.rep("A", 68)) == nil, "DSA accepted")
	assert(mod.nas_valid_pubkey('command="sh" ssh-ed25519 ' .. string.rep("A", 68)) == nil, "options accepted")
	assert(mod.nas_valid_pubkey("ssh-ed25519 " .. string.rep("A", 68) .. "\nssh-rsa B") == nil, "newline accepted")
	assert(mod.nas_valid_pubkey("ssh-ed25519 AAAA") == nil, "short key accepted")
	local other = "ssh-ed25519 BBBB me@mac\n# note\n"
	local ak = other .. line .. "\n"
	assert(mod.nas_enabled(ak) and not mod.nas_enabled(other), "nas_enabled")
	assert(mod.nas_strip(ak) == other, "strip changed other lines: " .. mod.nas_strip(ak))
	assert(mod.nas_strip(line .. "\n") == "", "strip of a lone NAS line")
	-- a normal key whose comment merely says i29-nas-backup is not the restricted line
	assert(not mod.nas_enabled("ssh-ed25519 CCCC i29-nas-backup /usr/libexec/i29-cfgexport\n"))
	local look = "ssh-ed25519 CCCC i29-nas-backup /usr/libexec/i29-cfgexport\n"
	assert(mod.nas_strip(look) == look, "a normal key was removed")
end

-- NAS backup: setNasBackup on an in-memory /etc (turn on, other key kept, turn off, turn on again without the key)
do
	local fs_stub = require "nixio.fs"
	local saved = { fs_stub.readfile, fs_stub.access, fs_stub.remove, fs_stub.chmod, io.open, os.rename, os.execute }
	local files = { ["/etc/dropbear/authorized_keys"] = "ssh-ed25519 BBBB me@mac\n" }
	local exporter = true
	fs_stub.readfile = function(p) return files[p] end
	fs_stub.access = function(p) return (p == "/usr/libexec/i29-cfgexport" and exporter) or files[p] ~= nil end
	fs_stub.remove = function(p) files[p] = nil return true end
	fs_stub.chmod = function() return true end
	os.execute = function() return 0 end
	io.open = function(p, m)
		assert(m == "w", "unexpected open " .. p)
		return { write = function(_, v) files[p] = v end, close = function() end }
	end
	os.rename = function(a, b) files[b] = files[a] files[a] = nil return true end
	local set = mod.methods.setNasBackup.call
	local key = "ssh-ed25519 " .. string.rep("K", 68)
	local r = set({ enabled = true })
	assert(r.ok == false and r.error:find("public key"), "turned on without a key")
	exporter = false
	r = set({ enabled = true, key = key })
	assert(r.ok == false and r.error:find("i29%-cfgexport"), "turned on without the exporter")
	exporter = true
	r = set({ enabled = true, key = key .. " admin@ds923" })
	local ak = files["/etc/dropbear/authorized_keys"]
	assert(r.ok and r.enabled and r.key_type == "ssh-ed25519", "not enabled")
	assert(ak == 'ssh-ed25519 BBBB me@mac\ncommand="/usr/libexec/i29-cfgexport",restrict ' .. key .. " i29-nas-backup\n", ak)
	assert(files["/etc/i29pro_nasbackup.pub"] == key .. "\n")
	r = set({ enabled = true, key = key })
	assert(files["/etc/dropbear/authorized_keys"] == ak, "second turn-on added a line")
	r = set({ enabled = false })
	assert(r.ok and not r.enabled and files["/etc/dropbear/authorized_keys"] == "ssh-ed25519 BBBB me@mac\n", "not removed")
	r = set({ enabled = true })
	assert(r.ok and r.enabled and files["/etc/dropbear/authorized_keys"] == ak, "stored key not reused")
	r = set({ enabled = true, key = "ssh-ed25519 " .. string.rep("K", 68) .. "\nssh-rsa X" })
	assert(r.ok == false and files["/etc/dropbear/authorized_keys"] == ak, "bad key changed the file")
	fs_stub.readfile, fs_stub.access, fs_stub.remove, fs_stub.chmod, io.open, os.rename, os.execute = unpack(saved)
end

-- Firmware from /pro/ (audit 2026-12-21): only on the 6.12 image with the boot guard, only an image sysupgrade accepts by
-- its exit code, and only the very image that was checked (SHA-256, set aside first). Port forward delete: redirects only.
do
	local fs_stub = require "nixio.fs"
	local saved = { fs_stub.readfile, fs_stub.stat, fs_stub.remove, io.popen, io.open, os.rename, os.execute }
	local UP, AP = "/tmp/i29_fw_upload.bin", "/tmp/i29_fw_apply.bin"
	local board, files, test_rc, ran, uci_type = "tenda,i29-guard", {}, 0, {}, {}
	local test_msg, test_cmd = "Image check failed.", nil
	local SHA_A, SHA_B = string.rep("a", 64), string.rep("b", 64)
	local upgrade_log
	fs_stub.readfile = function(p)
		if p == "/tmp/sysinfo/board_name" then return board .. "\n" end
		return p == "/tmp/i29_upgrade.log" and upgrade_log or nil
	end
	fs_stub.stat = function(p) local f = files[p] return f and { type = "reg", size = f.size } or nil end
	fs_stub.remove = function(p) files[p] = nil return true end
	os.rename = function(a, b) if not files[a] then return nil end files[b] = files[a] files[a] = nil return true end
	os.execute = function(c) ran[#ran + 1] = c return 0 end
	io.open = function() return { write = function() end, read = function() return "" end, close = function() end } end
	io.popen = function(cmd)
		local out = ""
		local sp = cmd:match("sha256sum (%S+)")
		local tp = cmd:match("sysupgrade [-n ]*%-T (%S+)")
		local sec = cmd:match("uci %-q get firewall%.([%w_]+)")
		if sp then out = files[sp] and (files[sp].sha .. "  " .. sp .. "\n") or ""
		elseif tp then test_cmd = cmd out = test_msg .. "\n" .. "i29rc=" .. test_rc .. "\n"
		elseif sec then out = uci_type[sec] and (uci_type[sec] .. "\n") or ""
		elseif cmd:find("uci -q delete", 1, true) then ran[#ran + 1] = cmd end
		return { read = function() return out end, close = function() end }
	end
	local check, apply = mod.methods.checkFirmwareImage.call, mod.methods.applyFirmwareUpgrade.call
	local function flashed() for _, c in ipairs(ran) do if c:find("sysupgrade ", 1, true) and not c:find("-T", 1, true) and not c:find("^logger ") then return c end end end

	files[UP] = { size = 8 * 1048576, sha = SHA_A }
	board = "tenda,i29"
	assert(check({}).ok == false and apply({ confirm = "FLASH_FIRMWARE", sha256 = SHA_A }).ok == false and not flashed(),
		"firmware accepted on a board without the boot guard (Tenda's system)")
	board = "tenda,i29-guard"
	test_rc = 1
	local r = check({})
	assert(r.ok == false and r.sha256 == SHA_A, "an image sysupgrade refuses was called ok")
	r = apply({ confirm = "FLASH_FIRMWARE", sha256 = SHA_A })
	assert(r.ok == false and not flashed() and files[AP] == nil, "an image sysupgrade refuses was flashed")
	files[UP] = { size = 8 * 1048576, sha = SHA_A }
	test_rc = 0
	assert(check({}).ok == true, "a good image was refused")
	assert(apply({ confirm = "FLASH_FIRMWARE" }).ok == false and not flashed(), "flashed without the checked SHA-256")
	assert(apply({ confirm = "FLASH_FIRMWARE", sha256 = SHA_A, path = "/tmp/x.bin" }).ok == false and not flashed(), "other path flashed")
	r = apply({ confirm = "FLASH_FIRMWARE", sha256 = SHA_B })
	assert(r.ok == false and r.error:find("changed") and not flashed(), "an image other than the checked one was flashed")
	files[UP] = { size = 8 * 1048576, sha = SHA_A }
	r = apply({ confirm = "FLASH_FIRMWARE", sha256 = SHA_A })
	assert(r.ok == true and files[UP] == nil and files[AP] ~= nil, "the checked image was not set aside")
	assert(flashed():find("sysupgrade " .. AP, 1, true), "sysupgrade did not get the image set aside: " .. tostring(flashed()))
	assert(not flashed():find("-n", 1, true), "settings dropped without being asked")
	assert(not test_cmd:find("-n", 1, true), "checked as if the settings were dropped")

	-- What the page asks afterwards: it runs, it has stopped (and why), or there was none since the start
	local state = mod.methods.getFirmwareUpgrade.call
	files["/tmp/i29_fw_upgrading"], upgrade_log = { size = 0 }, "an older one\ni29rc=1\n"
	r = state({})
	assert(r.running == true and r.failed == false, "an upgrade that runs was called stopped")
	files["/tmp/i29_fw_upgrading"] = nil
	r = state({})
	assert(r.running == false and r.failed == true and r.code == 1 and r.sysupgrade_msg == "an older one", "an upgrade that stopped is not told")
	for _, text in ipairs({ "", "Commencing upgrade.\n" }) do
		upgrade_log = text
		r = state({})
		assert(r.running == false and r.failed == false and r.sysupgrade_msg == nil, "a failure without one")
	end
	upgrade_log = nil
	assert(state({}).failed == false, "a failure without an upgrade")

	-- An image without the i29's Wi-Fi firmware (U6): platform.sh refuses it, the page gets a reason that it can translate
	ran, files[UP], test_rc = {}, { size = 8 * 1048576, sha = SHA_A }, 1
	assert(check({}).reason == nil, "another refusal was called a lack of Wi-Fi firmware")
	test_msg = "i29: no Wi-Fi firmware in this image, nor in the settings that are kept"
	r = check({})
	assert(r.ok == false and r.reason == "no_wifi", "no reason for an image without Wi-Fi firmware")
	r = apply({ confirm = "FLASH_FIRMWARE", sha256 = SHA_A, keep_config = false })
	assert(r.ok == false and r.reason == "no_wifi" and not flashed(), "an image without Wi-Fi firmware was flashed")
	assert(test_cmd:find("sysupgrade -n -T ", 1, true), "Wi-Fi files kept with the settings counted, but the settings are dropped")
	files[UP], test_rc = { size = 8 * 1048576, sha = SHA_A }, 0
	assert(apply({ confirm = "FLASH_FIRMWARE", sha256 = SHA_A, keep_config = false }).ok and flashed():find("sysupgrade -n ", 1, true),
		"settings not dropped when asked")

	local pf = mod.methods.managePortForward.call
	uci_type = { cfg02dc81 = "zone", defaults = "defaults", i29pf_8080_tcp = "redirect" }
	ran = {}
	assert(pf({ action = "delete", section = "cfg02dc81" }).ok == false, "a firewall zone was deleted as a port forward")
	assert(pf({ action = "delete", section = "nosuch" }).ok == false, "a missing section was 'deleted'")
	local deleted = false
	for _, c in ipairs(ran) do if c:find("uci -q delete", 1, true) then deleted = true end end
	assert(not deleted, "uci delete ran for a section that is not a redirect")
	-- A real port forward passes the type check and reaches the config guard (whose snapshot needs the real /etc)
	local okc, res = pcall(pf, { action = "delete", section = "i29pf_8080_tcp" })
	assert((okc and res.ok) or (not okc and tostring(res):find("Config Guard", 1, true)),
		"a port forward was refused by the type check: " .. tostring(okc and res.error or res))
	fs_stub.readfile, fs_stub.stat, fs_stub.remove, io.popen, io.open, os.rename, os.execute = unpack(saved)
end

-- The journal (S18): each line in memory, the flash only for a change, or once an hour for what a program repeats
do
	local A, now, disk, flash = dofile("luci-app-i29-pro/usr/libexec/i29pro/audit.lua"), 1000000, {}, 0
	local real_time = os.time
	os.time = function() return now end
	local ctx = {
		fs = { readfile = function(p) return disk[p] and disk[p].text end, stat = function(p) return disk[p] end },
		json = { stringify = function(t) return t.action .. " " .. t.detail end },
		writefile_atomic = function(p, text) disk[p] = { text = text, mtime = now } if p == A.COPY then flash = flash + 1 end return true end
	}
	A.write_log(ctx, "setLed", "ok")
	assert(flash == 1 and disk[A.COPY].text == "setLed ok\n", "a change is not in the flash at once")
	for i = 1, 500 do now = now + 7 A.write_log(ctx, "haCommand", tostring(i), true) end -- 3500 s
	assert(flash == 1, "a program that repeats itself writes the flash: " .. flash)
	local _, lines = A.read_log(ctx.fs):gsub("\n", "")
	assert(lines == 100 and A.read_log(ctx.fs):find("haCommand 500\n$"), "the journal does not hold the last 100 lines")
	now = now + 100
	A.write_log(ctx, "haCommand", "late", true)
	assert(flash == 2 and disk[A.COPY].text == disk[A.LOG].text, "no copy after an hour")
	now = now + 1
	A.write_log(ctx, "setLed", "ok")
	assert(flash == 3, "a change waits for the hour")
	now = now - 86400 -- the clock goes back: written, and then it counts from there
	A.write_log(ctx, "haCommand", "back", true)
	A.write_log(ctx, "haCommand", "again", true)
	assert(flash == 4, "copies after the clock went back: " .. flash)
	disk[A.LOG] = nil -- a restart
	A.write_log(ctx, "haCommand", "restarted", true)
	assert(A.read_log(ctx.fs):find("setLed ok\nhaCommand back\nhaCommand restarted\n$"), "the journal does not go on after a restart")
	os.time = real_time
end

-- scanRf excludes the router's own BSSIDs from aps and channels while preserving evil-twin detection
do
	local WM = dofile("luci-app-i29-pro/usr/libexec/i29pro/wifi_methods.lua")
	local scan_out = table.concat({
		"BSS aa:bb:cc:00:00:01(on phy0-ap0)",
		"\tfreq: 2462",
		"\tsignal: -20.00 dBm",
		"\tSSID: MyHome",
		"BSS 11:22:33:44:55:66(on phy0-ap0)",
		"\tfreq: 2437",
		"\tsignal: -65.00 dBm",
		"\tSSID: Neighbour",
		"BSS de:ad:be:ef:00:01(on phy0-ap0)",
		"\tfreq: 2412",
		"\tsignal: -55.00 dBm",
		"\tSSID: MyHome",
		""
	}, "\n")
	local res = WM.scanRf({ band = "24g" }, {
		wifi_real = function(ifn) return ifn == "wlan0.1" and "phy0-ap0" or ifn end,
		exec_out = function(cmd)
			if cmd:find("^iw dev phy0%-ap0 scan ap%-force") then return scan_out end
			if cmd:find("^iw dev ") then return "\t\taddr aa:bb:cc:00:00:01\n\t\taddr aa:bb:cc:00:00:02\n" end
			if cmd:find("^uci show wireless") then return "wireless.radio0_0.ssid='MyHome'\n" end
			return ""
		end
	})
	assert(res.ok == true and #res.aps == 2, "scanRf must drop own BSSIDs and keep 2 neighbours")
	assert(res.aps[1].bssid == "de:ad:be:ef:00:01" and res.aps[2].bssid == "11:22:33:44:55:66", "scanRf sorting/filtering mismatch")
	assert(#res.channels == 2 and res.channels[1].channel == 1 and res.channels[2].channel == 6, "own BSSID channel must not pollute channels")
	assert(#res.evil_twins == 1 and res.evil_twins[1].bssid == "de:ad:be:ef:00:01", "evil twin detection must stay intact")
end

-- getRadioSurvey caches valid per-frequency noise_dbm and back-fills omitted entries (W33)
do
	local RD = dofile("luci-app-i29-pro/usr/libexec/i29pro/rf_dhcp_methods.lua")
	local cache_path = os.tmpname()
	local step = 1
	local fake_O = {
		parse_iw_survey = function(iface)
			if step == 1 then
				if iface == "phy0-ap0" then return { { freq = 2462, channel = 11, noise_dbm = -84, in_use = true } } end
				return { { freq = 5180, channel = 36, noise_dbm = -95, in_use = true } }
			elseif step == 2 then
				if iface == "phy0-ap0" then return { { freq = 2462, channel = 11, in_use = true } } end
				return { { freq = 5180, channel = 36, noise_dbm = -91, in_use = true } }
			else
				if iface == "phy0-ap0" then return { { freq = 2462, channel = 11, in_use = true } } end
				return { { freq = 5180, channel = 36, in_use = true } }
			end
		end
	}
	local r1 = RD.getRadioSurvey({ O = fake_O, noise_cache = cache_path })
	assert(r1.radio0[1].noise_dbm == -84 and r1.radio1[1].noise_dbm == -95, "initial survey noise mismatch")
	step = 2
	local r2 = RD.getRadioSurvey({ O = fake_O, noise_cache = cache_path })
	assert(r2.radio0[1].noise_dbm == -84 and r2.radio1[1].noise_dbm == -91, "W33 noise back-fill/update mismatch")
	step = 3
	local r3 = RD.getRadioSurvey({ O = fake_O, noise_cache = cache_path })
	assert(r3.radio0[1].noise_dbm == -84 and r3.radio1[1].noise_dbm == -91, "W33 noise cache must persist updated values")
	os.remove(cache_path)
	os.remove(cache_path .. ".tmp")
end

-- setUplinkWatchdog preserves /tmp/i29_uplink.seen when action changes on the same enabled targets
do
	local EM = dofile("luci-app-i29-pro/usr/libexec/i29pro/ext_methods.lua")
	local files = { ["/etc/i29pro_uplink.conf"] = "enabled=1\nip1=192.0.2.1\nip2=\ninterval_s=60\naction=wifi_off\nfails_before_action=2\n", ["/tmp/i29_uplink.seen"] = "1", ["/tmp/i29_uplink.fails"] = "1" }
	local ctx = {
		O = { V = { valid_ipv4 = function(s) return s:match("^%d+%.%d+%.%d+%.%d+$") ~= nil end } },
		fs = { readfile = function(p) return files[p] end, remove = function(p) files[p] = nil end },
		writefile_atomic = function(p, s) files[p] = s; return true end,
		exec_out = function() return "yes\n" end
	}
	assert(EM.setUplinkWatchdog({ enabled = true, ip1 = "192.0.2.1", ip2 = "", interval_s = 60, action = "reboot", fails_before_action = 2 }, ctx).ok)
	assert(files["/tmp/i29_uplink.seen"] == "1" and files["/tmp/i29_uplink.fails"] == nil, "seen must stay when targets are unchanged")
	assert(EM.setUplinkWatchdog({ enabled = true, ip1 = "192.0.2.2", ip2 = "", interval_s = 60, action = "reboot", fails_before_action = 2 }, ctx).ok)
	assert(files["/tmp/i29_uplink.seen"] == nil, "seen must clear when targets change")
end

print("rpcd/i29pro Lua unit tests PASSED (TOTP, secret redaction, validators, restore safety, fleet pinning, 802.11r/k state, NAS backup key, firmware and port-forward guards, scanRf self-BSSID filter, getRadioSurvey W33 noise cache).")
