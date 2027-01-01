-- Remaining RPC method implementations extracted from usr/libexec/rpcd/i29pro.
-- Lazy-loaded via O.load_mod("misc_methods") (0 new top-level locals).
local M = {}

function M.setNasBackup(args, ctx)
	local O = ctx.O
	local fs = ctx.fs
	local nas_status = ctx.nas_status
	local readfile = ctx.readfile
	local writefile_atomic = ctx.writefile_atomic
	local ak_path = "/etc/dropbear/authorized_keys"
	local pub = readfile(O.N.PUB) or ""
	if args.key ~= nil and tostring(args.key):match("%S") then
		local k, err = O.N.nas_valid_pubkey(args.key)
		if not k then return { ok = false, error = err } end
		pub = k
	end
	local en = (args.enabled == true)
	if en then
		if pub == "" then return { ok = false, error = "Paste the NAS public key first" } end
		if not fs.access(O.N.EXPORT, "x") then
			return { ok = false, error = "i29-cfgexport is not installed on this router" }
		end
		writefile_atomic(O.N.PUB, pub .. "\n", 644)
	end
	os.execute("mkdir -p /etc/dropbear && chmod 700 /etc/dropbear")
	local cur = fs.readfile(ak_path) or ""
	local new = O.N.nas_strip(cur)
	if en then new = new .. O.N.nas_key_line(pub) .. "\n" end
	if new ~= cur then writefile_atomic(ak_path, new, 600) end
	fs.remove("/tmp/i29_slow.json")
	local st = nas_status()
	st.ok = true
	return st
end

function M.setTxPowerLimit(args, ctx)
	local O = ctx.O
	local fs = ctx.fs
	local radio_set_txpower = ctx.radio_set_txpower
	local read_tx_limit = ctx.read_tx_limit
	local writefile_atomic = ctx.writefile_atomic
	local tx24 = tonumber(args.tx24)
	local tx5 = tonumber(args.tx5)
	if not O.V.valid_txlimit(tx24) or not O.V.valid_txlimit(tx5) then
		return { ok = false, error = "Invalid TX power limit (use 0 for driver auto or 8..30 dBm)" }
	end
	tx24 = math.floor(tx24)
	tx5 = math.floor(tx5)
	if not writefile_atomic("/etc/i29pro_txlimit", string.format("tx24=%d\ntx5=%d\n", tx24, tx5), 644) then
		return { ok = false, error = "Failed to write /etc/i29pro_txlimit" }
	end
	if args.apply_now ~= false then
		radio_set_txpower("24g", tx24)
		radio_set_txpower("5g", tx5)
	end
	fs.remove("/tmp/i29_med.json")
	local cur = read_tx_limit()
	return {
		ok          = true,
		tx24        = tx24,
		tx5         = tx5,
		live_24_dbm = cur.live_24_dbm,
		live_5_dbm  = cur.live_5_dbm
	}
end

function M.setRootPassword(args, ctx, h)
	local O = h.O
	local exec_out = h.exec_out
	local pw = tostring(args.password or "")
	local before = O.root_hash()
	if #pw < 12 or #pw > 64 or pw:match("[\r\n%z]") then
		return { ok = false, error = "Password must be 12-64 chars with no newlines" }
	end
	local p = io.popen("PATH=/usr/sbin:/usr/bin:/sbin:/bin /bin/passwd root >/dev/null 2>&1", "w")
	if not p then
		return { ok = false, error = "Failed to invoke passwd" }
	end
	p:write(pw .. "\n" .. pw .. "\n")
	p:close()
	-- Lua 5.1 does not give passwd's exit code: look at what it wrote
	if O.no_password() or O.root_hash() == before then
		return { ok = false, error = "The password was not changed" }
	end
	-- Whoever signed in with the password of before, or without any, has to sign in again. Not this session.
	for sid in exec_out("ubus call session list 2>/dev/null"):gmatch('"ubus_rpc_session": "(%x+)"') do
		if #sid == 32 and sid ~= string.rep("0", 32) and sid ~= (ctx and ctx.sid) then
			exec_out("ubus call session destroy '{\"ubus_rpc_session\":\"" .. sid .. "\"}' 2>/dev/null")
		end
	end
	return { ok = true }
end

function M.runAcmeRenew(args, ctx)
	local writefile_atomic = ctx.writefile_atomic
	local acme_valid_domain = ctx.acme_valid_domain
	local fs = ctx.fs
	local read_acme_status = ctx.read_acme_status
	if not fs.stat("/usr/sbin/i29acme") then
		return { ok = false, error = "i29acme binary not installed" }
	end
	local st = read_acme_status()
	if st.running then
		return { ok = false, error = "ACME certificate job already running" }
	end
	if not acme_valid_domain(st.domain) or (not st.has_token and st.provider ~= "webhook") then
		return { ok = false, error = "Configure domain, DNS provider, and API token before running ACME" }
	end
	if st.provider == "cloudflare" and st.zone_id == "" then
		return { ok = false, error = "Cloudflare DNS provider requires Zone ID" }
	end
	if st.provider == "webhook" and st.webhook_url == "" then
		return { ok = false, error = "Webhook DNS provider requires HTTPS webhook URL" }
	end
	local force_flag = (args.force == false) and "" or " --force"
	writefile_atomic("/tmp/i29acme.status", '{"ok":true,"stage":"starting","action":"running","message":"Starting ACME DNS-01 issuance"}')
	fs.remove("/tmp/i29_slow.json")
	os.execute(string.format("PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '/usr/sbin/i29acme issue%s >/dev/null 2>&1' </dev/null &", force_flag))
	return { ok = true, started = true }
end

function M.setBandSteering(args, ctx)
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local owrt_steering_cmds = ctx.owrt_steering_cmds
	local read_steering_cfg = ctx.read_steering_cfg
	local shq = ctx.shq
	local en    = (args.enable == true) and 1 or 0
	local l5    = math.floor(tonumber(args.lrssi_5) or -85)
	local l2    = math.floor(tonumber(args.lrssi_2) or -60)
	local delta = math.floor(tonumber(args.rssi_delta) or 7)
	if l5 < -95 then l5 = -95 elseif l5 > -50 then l5 = -50 end
	if l2 < -95 then l2 = -95 elseif l2 > -50 then l2 = -50 end
	if delta < 2 then delta = 2 elseif delta > 20 then delta = 20 end

	if not fs.stat("/etc/init.d/usteer") then
		return { ok = false, error = "usteer is not installed" }
	end
	if en == 1 and args.en_btm == false then
		return { ok = false, error = "Band steering needs 802.11v: it is the only way to invite a device" }
	end
	do_config_guard("arm")
	exec_out("sh -c " .. shq(owrt_steering_cmds(en, l5, l2, delta)))
	fs.remove("/tmp/i29_slow.json")
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '/etc/init.d/usteer enable; /etc/init.d/usteer restart' >/dev/null 2>&1 </dev/null &")
	return { ok = true, guard_armed = true, steering = read_steering_cfg() }
end

function M.uploadTlsCert(args, ctx)
	local do_config_guard = ctx.do_config_guard
	local fs = ctx.fs
	local writefile_atomic = ctx.writefile_atomic
	local cert = tostring(args.cert or ""):gsub("\r\n", "\n")
	local key  = tostring(args.key or ""):gsub("\r\n", "\n")
	if #cert < 100 or #cert > 16384 or not cert:find("-----BEGIN CERTIFICATE-----", 1, true) then
		return { ok = false, error = "Invalid PEM certificate" }
	end
	if #key < 80 or #key > 16384 or not key:find("PRIVATE KEY-----", 1, true) then
		return { ok = false, error = "Invalid PEM private key" }
	end
	do_config_guard("arm")
	local cur_c = fs.readfile("/etc/uhttpd.crt")
	local cur_k = fs.readfile("/etc/uhttpd.key")
	if cur_c then writefile_atomic("/etc/uhttpd.crt.bak", cur_c, 644) end
	if cur_k then writefile_atomic("/etc/uhttpd.key.bak", cur_k, 600) end
	-- Both are written in full before one of them counts. The certificate first, in both steps: a key.new without a crt.new
	-- says that the power went between the two, and /etc/init.d/i29-cert finishes at the next start
	local crt, k = "/etc/uhttpd.crt", "/etc/uhttpd.key"
	fs.remove(k .. ".new")
	if not writefile_atomic(crt .. ".new", cert .. (cert:sub(-1) == "\n" and "" or "\n"), 644) or
	   not writefile_atomic(k .. ".new", key .. (key:sub(-1) == "\n" and "" or "\n"), 600) or
	   not os.rename(crt .. ".new", crt) then
		fs.remove(k .. ".new")
		fs.remove(crt .. ".new")
		return { ok = false, error = "Failed to write /etc/uhttpd.{crt,key}" }
	end
	if not os.rename(k .. ".new", k) then
		if cur_c then writefile_atomic(crt, cur_c, 644) end
		fs.remove(k .. ".new")
		return { ok = false, error = "Failed to write /etc/uhttpd.{crt,key}" }
	end
	fs.remove("/tmp/i29_slow.json")
	os.execute("(sleep 1; PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/uhttpd restart) >/dev/null 2>&1 </dev/null &")
	return { ok = true, guard_armed = true }
end

function M.saveCrontab(args, ctx)
	local fs = ctx.fs
	local writefile_atomic = ctx.writefile_atomic
	local raw = tostring(args.content or "")
	if #raw > 4096 or raw:match("%z") then
		return { ok = false, error = "Crontab too large or contains invalid characters" }
	end
	local lines, has_guard = {}, false
	for line in raw:gmatch("[^\r\n]+") do
		local tr = line:gsub("^%s+", ""):gsub("%s+$", "")
		if tr ~= "" then
			lines[#lines + 1] = tr
			if tr:sub(1, 1) ~= "#" and (tr .. " "):find("/usr/sbin/i29%-health%-guard%.sh%s+[^%-]") or tr:find("/usr/sbin/i29%-health%-guard%.sh$") then has_guard = true end
		end
	end
	if not has_guard then
		lines[#lines + 1] = "*/5 * * * * /usr/sbin/i29-health-guard.sh >/dev/null 2>&1"
	end
	writefile_atomic("/etc/crontabs/root", table.concat(lines, "\n") .. "\n")
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/cron restart >/dev/null 2>&1")
	fs.remove("/tmp/i29_slow.json")
	return { ok = true, lines = #lines }
end

function M.manageNdr(args, ctx)
	local O = ctx.O
	local read_dhcp_allow = ctx.read_dhcp_allow
	local valid_rfc1918_ip = ctx.valid_rfc1918_ip
	local writefile_atomic = ctx.writefile_atomic
	local act = tostring(args.action or "")
	local path = "/etc/i29pro_dhcp_allow"
	local list = read_dhcp_allow()
	if act == "trust_dhcp" then
		local ip = tostring(args.ip or ""):gsub("%s+", "")
		if not valid_rfc1918_ip(ip) then return { ok = false, error = "Invalid RFC1918 IPv4 address" } end
		local seen = false
		for _, x in ipairs(list) do if x == ip then seen = true break end end
		if not seen and #list >= 8 then return { ok = false, error = "Eight DHCP servers are known already: clear the list first" } end
		if not seen then list[#list + 1] = ip end
		writefile_atomic(path, table.concat(list, "\n") .. "\n", 600)
	elseif act == "clear_allow" then
		list = {}
		O.remove(path)
	elseif act ~= "reset" then
		return { ok = false, error = "Invalid action (trust_dhcp/clear_allow/reset)" }
	end
	os.execute("ubus -s /var/run/ubus/ubus.sock call i29prod resetNdr >/dev/null 2>&1 || true")
	return { ok = true, dhcp_allow = list }
end

function M.setLed(args, ctx)
	local read_leds = ctx.read_leds
	local writefile_atomic = ctx.writefile_atomic
	local writefile_direct = ctx.writefile_direct
	if args.mode == "off" then
		writefile_direct("/sys/class/leds/green_led/trigger", "none")
		writefile_direct("/sys/class/leds/red_led/trigger", "none")
		writefile_direct("/sys/class/leds/green_led/brightness", "0")
		writefile_direct("/sys/class/leds/red_led/brightness", "0")
		writefile_atomic("/etc/i29pro_led.mode", "off\n", 644)
	elseif args.mode == "on" then
		writefile_direct("/sys/class/leds/red_led/trigger", "none")
		writefile_direct("/sys/class/leds/red_led/brightness", "0")
		writefile_direct("/sys/class/leds/green_led/trigger", "default-on")
		writefile_direct("/sys/class/leds/green_led/brightness", "1")
		os.remove("/etc/i29pro_led.mode")
	elseif args.mode == "locate" then
		os.execute("/usr/sbin/i29-health-guard.sh --locate >/dev/null 2>&1 </dev/null &")
	else
		return { error = "Invalid mode (expected 'on', 'off' or 'locate')" }
	end
	return { ok = true, leds = read_leds() }
end

function M.sendWol(args, ctx)
	local mac = tostring(args.mac or ""):lower()
	if not mac:match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") then
		return { ok = false, error = "Invalid MAC address" }
	end
	local mac_bytes = ""
	for hx in mac:gmatch("%x%x") do
		mac_bytes = mac_bytes .. string.char(tonumber(hx, 16))
	end
	local pkt = string.rep("\255", 6) .. string.rep(mac_bytes, 16)
	local nixio = require "nixio"
	local sock = nixio.socket("inet", "dgram")
	if not sock then
		return { ok = false, error = "Failed to open UDP socket" }
	end
	sock:setsockopt("socket", "broadcast", 1)
	local sent = sock:sendto(pkt, "255.255.255.255", 9)
	sock:close()
	return { ok = (sent == 102), mac = mac, bytes = sent or 0 }
end

function M.setSsidEnabled(args, ctx)
	local O = ctx.O
	local backup_once = ctx.backup_once
	local do_config_guard = ctx.do_config_guard
	local ensure_ssid_section = ctx.ensure_ssid_section
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local sec = tostring(args.section or "")
	if not O.has_net(sec) then
		return { ok = false, error = "Invalid SSID section" }
	end
	if type(args.enabled) ~= "boolean" then
		return { ok = false, error = "Invalid enabled flag (expected boolean)" }
	end
	local en = (args.enabled == true)
	backup_once("wireless")
	do_config_guard("arm")
	if sec == "radio0_1" or sec == "radio1_1" then
		ensure_ssid_section(sec)
	end
	exec_out(string.format("uci set wireless.%s.disabled='%d' && uci commit wireless", sec, en and 0 or 1))
	fs.remove("/tmp/i29_slow.json")
	fs.remove("/tmp/i29_med.json")
	O.wifi_reload()
	return { ok = true, section = sec, enabled = en, guard_armed = true }
end

function M.saveConfigBaseline(ctx)
	local O = ctx.O
	local fs = ctx.fs
	local writefile_atomic = ctx.writefile_atomic
	local names = { "wireless", "network", "firewall", "uhttpd", "dropbear", "vlan", "system" }
	os.execute("mkdir -p /etc/i29pro_baseline && chmod 700 /etc/i29pro_baseline")
	local saved = 0
	for _, nm in ipairs(names) do
		local raw = fs.readfile("/etc/config/" .. nm)
		if raw then
			local out = {}
			for ln in raw:gmatch("[^\r\n]+") do
				local t = O.V.redact_cfg_line(ln:gsub("%s+$", ""))
				if t ~= "" then out[#out + 1] = t end
			end
			if writefile_atomic("/etc/i29pro_baseline/" .. nm .. ".base", table.concat(out, "\n") .. "\n", 600) then
				saved = saved + 1
			end
		end
	end
	local ts = os.time()
	writefile_atomic("/etc/i29pro_baseline/.ts", tostring(ts) .. "\n", 600)
	return { ok = true, saved = saved, baseline_ts = ts }
end

function M.setLanDns(args, ctx)
	local O = ctx.O
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local list = {}
	for tok in tostring(args.dns or ""):gmatch("%S+") do
		if not O.V.valid_ipv4(tok) then
			return { ok = false, error = "Invalid IPv4 DNS address: " .. tok }
		end
		list[#list + 1] = tok
		if #list >= 3 then break end
	end
	if #list == 0 then
		return { ok = false, error = "Provide 1 to 3 valid IPv4 DNS addresses" }
	end
	local clean = table.concat(list, " ")
	do_config_guard("arm")
	exec_out(string.format("uci set network.lan.dns='%s' && uci commit network", clean))
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin sh -c '(sleep 1; /etc/init.d/network reload) >/dev/null 2>&1 </dev/null &' ")
	return { ok = true, dns = clean, guard_armed = true }
end

function M.kickStation(args, ctx)
	local hapd_ubus_ok = ctx.hapd_ubus_ok
	local list_active_radios = ctx.list_active_radios
	local wifi_real = ctx.wifi_real
	local ifname = tostring(args.ifname or "")
	local mac = tostring(args.mac or ""):lower()
	if not mac:match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") then
		return { error = "Invalid MAC address" }
	end
	local valid_if = false
	for _, r in ipairs(list_active_radios()) do
		if r.ifname == ifname then valid_if = true break end
	end
	if not valid_if then
		return { error = "Invalid AP interface" }
	end
	-- reason 8: disassociated because the station left; no ban.
	local ok = hapd_ubus_ok(wifi_real(ifname), "del_client", { addr = mac, reason = 8, deauth = false, ban_time = 0 })
	return { ok = ok, output = ok and "OK" or "FAIL" }
end

function M.setMetricsToken(args, ctx)
	local O = ctx.O
	local fs = ctx.fs
	local writefile_atomic = ctx.writefile_atomic
	local tok = tostring(args.token or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local tok_path = "/etc/i29pro_metrics.token"
	if tok == "" then
		O.remove(tok_path)
		fs.remove("/tmp/i29_slow.json")
		return { ok = true, active = false }
	end
	-- The CGIs have no lockout: require enough entropy to resist online guessing.
	if #tok < 20 or #tok > 64 or not tok:match("^[%w%-%._]+$") then
		return { ok = false, error = "Token must be 20-64 chars (A-Za-z0-9._-)" }
	end
	writefile_atomic(tok_path, tok .. "\n", "0600")
	fs.remove("/tmp/i29_slow.json")
	return { ok = true, active = true }
end

function M.setStormControl(args, ctx)
	local owrt_apply_storm = ctx.owrt_apply_storm
	local owrt_storm_state = ctx.owrt_storm_state
	local writefile_atomic = ctx.writefile_atomic
	local bc = (args.broadcast == true) and 1 or 0
	local mc = (args.multicast == true) and 1 or 0
	local applied = owrt_apply_storm(bc == 1, mc == 1)
	-- nftables tables vanish at reboot: O.reapply() reads this back
	if applied then writefile_atomic("/etc/i29pro_storm.conf", string.format("broadcast=%d\nmulticast=%d\n", bc, mc), 600) end
	local st = owrt_storm_state()
	return {
		ok              = applied,
		error           = (not applied) and "nftables refused the storm rules (kmod-nft-bridge missing?)" or nil,
		broadcast       = st.broadcast,
		multicast       = st.multicast,
		meter_rate_kbps = (st.broadcast or st.multicast) and 10000 or 0,
		backend         = "nftables"
	}
end

function M.getHealth(ctx)
	local eval_health = ctx.eval_health
	local fs = ctx.fs
	local read_hw_fast_cached = ctx.read_hw_fast_cached
	local read_med_cached = ctx.read_med_cached
	local scan_procs = ctx.scan_procs
	local services = scan_procs()
	local med = read_med_cached()
	local hw  = read_hw_fast_cached(med.radios)
	local thermal = {
		temp_c        = hw.temp_c,
		guard_running = services.thermal
	}
	local meminfo = fs.readfile("/proc/meminfo") or ""
	local mem_avail = tonumber(meminfo:match("MemAvailable:%s*(%d+)")) or 0
	local sv = fs.statvfs("/overlay")
	local fr = (sv and (sv.frsize or sv.bsize)) or 4096
	local ov_avl = sv and math.floor((sv.bavail * fr) / 1024) or 0
	return eval_health(thermal, services, mem_avail, ov_avl)
end

function M.setSystemTime(args, ctx)
	local exec_out = ctx.exec_out
	local dt = tostring(args.datetime or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local y, mo, d, h, mi, s = dt:match("^(%d%d%d%d)%-(%d%d)%-(%d%d) (%d%d):(%d%d):(%d%d)$")
	y, mo, d, h, mi, s = tonumber(y), tonumber(mo), tonumber(d), tonumber(h), tonumber(mi), tonumber(s)
	if not y or y < 2024 or y > 2099 or mo < 1 or mo > 12 or d < 1 or d > 31 or h > 23 or mi > 59 or s > 59 then
		return { ok = false, error = "Invalid datetime (expected YYYY-MM-DD HH:MM:SS, 2024-2099)" }
	end
	local clean = string.format("%04d-%02d-%02d %02d:%02d:%02d", y, mo, d, h, mi, s)
	local rc = os.execute(string.format("PATH=/usr/sbin:/usr/bin:/sbin:/bin date -s '%s' >/dev/null 2>&1", clean))
	if rc ~= 0 and rc ~= true then
		return { ok = false, error = "Failed to set system time" }
	end
	local now = exec_out("date '+%Y-%m-%d %H:%M:%S'"):gsub("%s+$", "")
	return { ok = true, datetime = clean, system_date = now }
end

function M.setWebhookUrl(args, ctx)
	local O = ctx.O
	local writefile_atomic = ctx.writefile_atomic
	local url = tostring(args.url or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local wh_path = "/etc/i29pro_webhook.url"
	if url == "" then
		O.remove(wh_path)
		return { ok = true, active = false }
	end
	if #url > 256 or url:match("[\r\n%z'\"]") or not url:match("^https?://[%w%.%-:/_%?&=%%#@+]+$") then
		return { ok = false, error = "Invalid HTTP/HTTPS webhook URL" }
	end
	writefile_atomic(wh_path, url .. "\n", "0600")
	return { ok = true, active = true }
end

function M.startIperf3(ctx)
	local fs = ctx.fs
	local scan_procs = ctx.scan_procs
	-- iperf3 is optional since 2026-12-16 (packages/optional/, flash space): say so instead of failing silently.
	if not (fs.access("/usr/bin/iperf3") and true or false) then
		return { ok = false, error = "iperf3 is not installed (optional package, left out to save flash space)" }
	end
	local svcs = scan_procs()
	if not svcs.iperf3 then
		-- One-shot server that also exits if no client connects within 5 min
		-- (iperf3 >= 3.10 --idle-timeout; bundled 3.17.1), instead of listening forever.
		os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /usr/bin/iperf3 -s -1 -D --idle-timeout 300 >/dev/null 2>&1 </dev/null &")
	end
	return { ok = true, port = 5201 }
end

-- Opens or closes what waits for its trial on a real i29 (docs/guides/I29_TRIALS.md): a name in /etc/i29pro_trials.conf
function M.setTrial(args, ctx)
	local O, readfile = ctx.O, ctx.readfile
	local name, on = tostring(args.name or ""), args.on == true or args.on == "true"
	if O.caps().trials[name] == nil then return { ok = false, error = "This system has no trial of this name" } end
	if O.DRIVER_TRIALS[name] then
		-- A parameter of the driver, read when it is loaded
		local text, n = (readfile(O.DRIVER_LOAD) or ""):gsub(" " .. name .. "=%d", ""):gsub("(wave600_wifi[^\n]*)", on and ("%1 " .. name .. "=1") or "%1")
		if n ~= 1 or not ctx.writefile_atomic(O.DRIVER_LOAD, text, 644) then return { ok = false, error = "Cannot write " .. O.DRIVER_LOAD } end
		-- The driver takes this one while it runs too. The others wait for the restart
		if name == "address_first" then ctx.poke(O.DRIVER_KNOBS .. name, on and "Y" or "N") end
	else
		local keep = {}
		for w in (readfile("/etc/i29pro_trials.conf") or ""):gmatch("%S+") do
			if w ~= name then keep[#keep + 1] = w end
		end
		if on then keep[#keep + 1] = name end
		if not ctx.writefile_atomic("/etc/i29pro_trials.conf", table.concat(keep, "\n") .. "\n", 644) then
			return { ok = false, error = "Cannot write /etc/i29pro_trials.conf" }
		end
		if name == "night_channel" and not on and ctx.fs.stat("/etc/i29pro_autochannel.conf") then O.load_mod("rf_dhcp_methods").setAutoChannel({ enabled = false }) end
	end
	ctx.fs.remove("/tmp/i29_slow.json")
	return { ok = true, name = name, state = O.caps().trials[name] }
end

return M
