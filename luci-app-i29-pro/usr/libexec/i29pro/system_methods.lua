-- System, services, processes, backup, SSH, CPU profile, diff, and diag RPC
-- implementations extracted from usr/libexec/rpcd/i29pro.
local M = {}

function M.setSystemSettings(args, ctx)
	local O = ctx.O
	local exec_out = ctx.exec_out
	local unquote = ctx.unquote
	local writefile_direct = ctx.writefile_direct
	local host  = tostring(args.hostname or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local tz    = tostring(args.timezone or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local lsz   = math.floor(tonumber(args.log_size) or 128)
	local lip   = tostring(args.log_ip or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local lport = math.floor(tonumber(args.log_port) or 514)
	local lpro  = (tostring(args.log_proto or "udp") == "tcp") and "tcp" or "udp"
	if #host < 1 or #host > 32 or not host:match("^[%w%-]+$") then
		return { ok = false, error = "Invalid hostname (1-32 alphanumeric/hyphen chars)" }
	end
	if #tz < 1 or #tz > 48 or not tz:match("^[%w%-%+:,/%.<>]+$") then
		return { ok = false, error = "Invalid POSIX timezone string" }
	end
	if lsz < 32 then lsz = 32 elseif lsz > 256 then lsz = 256 end
	if lport < 1 or lport > 65535 then lport = 514 end
	if lip ~= "" and not O.V.valid_ipv4(lip) then
		return { ok = false, error = "Invalid remote syslog IPv4 address" }
	end

	local ntp_cmds = {}
	local ntp_changed = false
	local res = { ok = true, hostname = host, timezone = tz, log_size = lsz, log_ip = lip, log_port = lport, log_proto = lpro }
	if args.ntp_enabled ~= nil then
		local ne = (args.ntp_enabled == true) and "1" or "0"
		ntp_cmds[#ntp_cmds + 1] = string.format("uci set system.ntp.enabled='%s'", ne)
		res.ntp_enabled = (ne == "1")
		ntp_changed = true
	end
	if args.ntp_servers ~= nil then
		local raw_srv = tostring(args.ntp_servers or ""):gsub(",", " ")
		local valid_srvs = {}
		for tok in raw_srv:gmatch("%S+") do
			if #tok > 128 or not tok:match("^[%w%.%-]+$") then
				return { ok = false, error = "Invalid NTP server hostname or IP" }
			end
			if #valid_srvs < 4 then valid_srvs[#valid_srvs + 1] = tok end
		end
		if #valid_srvs > 0 then
			ntp_cmds[#ntp_cmds + 1] = "uci -q delete system.ntp.server || true"
			for _, s in ipairs(valid_srvs) do
				ntp_cmds[#ntp_cmds + 1] = string.format("uci add_list system.ntp.server='%s'", s)
			end
			res.ntp_servers = table.concat(valid_srvs, " ")
			ntp_changed = true
		end
	end

	local su = exec_out("uci show system")
	local old_lsz  = tonumber(unquote(su:match("system%.@system%[0%]%.log_size=([^\n]+)"))) or 64
	local old_lip  = unquote(su:match("system%.@system%[0%]%.log_ip=([^\n]+)"))
	local old_lpt  = tonumber(unquote(su:match("system%.@system%[0%]%.log_port=([^\n]+)"))) or 514
	local old_lpr  = unquote(su:match("system%.@system%[0%]%.log_proto=([^\n]+)"))
	if old_lpr ~= "tcp" then old_lpr = "udp" end

	local log_cmd
	if lip ~= "" then
		log_cmd = string.format(
			"uci set system.@system[0].log_ip='%s' && uci set system.@system[0].log_port='%d' && uci set system.@system[0].log_proto='%s' && uci set system.@system[0].log_remote='1'",
			lip, lport, lpro
		)
	else
		log_cmd = "uci -q delete system.@system[0].log_ip; uci set system.@system[0].log_remote='0'"
	end
	local ntp_part = (#ntp_cmds > 0) and (table.concat(ntp_cmds, " && ") .. " && ") or ""
	exec_out(string.format(
		"uci set system.@system[0].hostname='%s' && uci set system.@system[0].timezone='%s' && uci set system.@system[0].log_size='%d' && %s && %suci commit system",
		host, tz, lsz, log_cmd, ntp_part
	))
	writefile_direct("/proc/sys/kernel/hostname", host .. "\n")
	-- 25.12 has a zone name beside the POSIX string, and only "reload" gives both to the running system (/tmp/TZ)
	exec_out("uci -q delete system.@system[0].zonename || true; uci commit system")
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/system reload >/dev/null 2>&1")
	if old_lsz ~= lsz or old_lip ~= lip or old_lpt ~= lport or old_lpr ~= lpro then
		os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/log restart >/dev/null 2>&1 </dev/null &")
	end
	if ntp_changed then
		os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/sysntpd restart >/dev/null 2>&1 </dev/null &")
	end
	return res
end

function M.getPacketData(ctx)
	local fs = ctx.fs
	local function read_num(path)
		local v = fs.readfile(path)
		return tonumber((v or ""):match("(%d+)")) or 0
	end
	local order = {
		{ name = "lan0", group = "wired" },
		{ name = "lan1", group = "wired" },
		{ name = "br-lan", group = "bridge" }
	}
	for k = 0, ctx.O.NETS.radio0 - 1 do order[#order + 1] = { name = "phy0-ap" .. k, group = "band_24g" } end
	for k = 0, ctx.O.NETS.radio1 - 1 do order[#order + 1] = { name = "phy1-ap" .. k, group = "band_5g" } end
	local rows = {}
	local totals = {
		wired    = { rx_packets = 0, tx_packets = 0, rx_bytes = 0, tx_bytes = 0, rx_errors = 0, tx_errors = 0, rx_dropped = 0, tx_dropped = 0 },
		band_24g = { rx_packets = 0, tx_packets = 0, rx_bytes = 0, tx_bytes = 0, rx_errors = 0, tx_errors = 0, rx_dropped = 0, tx_dropped = 0 },
		band_5g  = { rx_packets = 0, tx_packets = 0, rx_bytes = 0, tx_bytes = 0, rx_errors = 0, tx_errors = 0, rx_dropped = 0, tx_dropped = 0 }
	}
	for _, item in ipairs(order) do
		local base = "/sys/class/net/" .. item.name .. "/statistics"
		if fs.stat(base) then
			local r = {
				iface      = item.name,
				group      = item.group,
				rx_packets = read_num(base .. "/rx_packets"),
				tx_packets = read_num(base .. "/tx_packets"),
				rx_bytes   = read_num(base .. "/rx_bytes"),
				tx_bytes   = read_num(base .. "/tx_bytes"),
				rx_errors  = read_num(base .. "/rx_errors"),
				tx_errors  = read_num(base .. "/tx_errors"),
				rx_dropped = read_num(base .. "/rx_dropped"),
				tx_dropped = read_num(base .. "/tx_dropped")
			}
			rows[#rows + 1] = r
			local tg = totals[item.group]
			if tg then
				for _, k in ipairs({ "rx_packets", "tx_packets", "rx_bytes", "tx_bytes", "rx_errors", "tx_errors", "rx_dropped", "tx_dropped" }) do
					tg[k] = tg[k] + r[k]
				end
			end
		end
	end
	return { ok = true, interfaces = rows, totals = totals }
end

function M.getProcesses(ctx)
	local O = ctx.O
	local fs = ctx.fs
	local procs = {}
	local iter = fs.dir("/proc")
	if iter then
		for entry in iter do
			if entry:match("^%d+$") then
				local st = fs.readfile("/proc/" .. entry .. "/status")
				if st then
					local name = st:match("Name:%s*([^\r\n]+)") or "?"
					local state = st:match("State:%s*(%S+)") or "?"
					local rss = tonumber(st:match("VmRSS:%s*(%d+)")) or 0
					local vsz = tonumber(st:match("VmSize:%s*(%d+)")) or 0
					local cmd = fs.readfile("/proc/" .. entry .. "/cmdline") or ""
					cmd = O.V.redact_cmdline(cmd:gsub("%z", " "):gsub("%s+$", ""))
					if cmd == "" then cmd = "[" .. name .. "]" end
					if #cmd > 120 then cmd = cmd:sub(1, 117) .. "..." end
					procs[#procs + 1] = {
						pid        = tonumber(entry),
						state      = state,
						vm_rss_kb  = rss,
						vm_size_kb = vsz,
						cmd        = cmd
					}
				end
			end
		end
	end
	table.sort(procs, function(a, b)
		if a.vm_rss_kb ~= b.vm_rss_kb then return a.vm_rss_kb > b.vm_rss_kb end
		return a.pid < b.pid
	end)
	local total = #procs
	if #procs > 120 then
		local trimmed = {}
		for i = 1, 120 do trimmed[i] = procs[i] end
		procs = trimmed
	end
	return { total = total, list = procs }
end

function M.setLedSchedule(args, ctx)
	local fs = ctx.fs
	local writefile_atomic = ctx.writefile_atomic
	local enabled = (args.enabled == true)
	local off_h = math.floor(tonumber(args.off_hour) or 23)
	local on_h  = math.floor(tonumber(args.on_hour) or 7)
	if off_h < 0 then off_h = 0 elseif off_h > 23 then off_h = 23 end
	if on_h < 0 then on_h = 0 elseif on_h > 23 then on_h = 23 end

	local cron_path = "/etc/crontabs/root"
	local raw = fs.readfile(cron_path) or ""
	local lines = {}
	local skip = false
	for line in raw:gmatch("[^\r\n]+") do
		if line == "# BEGIN i29-led-sched" then
			skip = true
		elseif line == "# END i29-led-sched" then
			skip = false
		elseif not skip then
			lines[#lines + 1] = line
		end
	end
	if enabled then
		lines[#lines + 1] = "# BEGIN i29-led-sched"
		lines[#lines + 1] = string.format(
			"0 %d * * * sh -c 'echo none > /sys/class/leds/green_led/trigger; echo 0 > /sys/class/leds/green_led/brightness; echo none > /sys/class/leds/red_led/trigger; echo 0 > /sys/class/leds/red_led/brightness'",
			off_h
		)
		lines[#lines + 1] = string.format(
			"0 %d * * * sh -c 'echo none > /sys/class/leds/red_led/trigger; echo 0 > /sys/class/leds/red_led/brightness; echo default-on > /sys/class/leds/green_led/trigger; echo 1 > /sys/class/leds/green_led/brightness'",
			on_h
		)
		lines[#lines + 1] = "# END i29-led-sched"
	end
	writefile_atomic(cron_path, table.concat(lines, "\n") .. "\n")
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/cron restart >/dev/null 2>&1")
	fs.remove("/tmp/i29_slow.json")
	return { ok = true, led_schedule = { enabled = enabled, off_hour = off_h, on_hour = on_h } }
end

function M.createBackup(ctx)
	local fs = ctx.fs
	-- One list of files for this button and for the NAS: the one of i29-cfgexport.
	local exporter = "/usr/libexec/i29-cfgexport"
	if not fs.access(exporter) then
		return { ok = false, error = exporter .. " is not installed" }
	end
	local out_tgz = "/tmp/i29_cfg_backup.tar.gz"
	fs.remove(out_tgz)
	-- The archive holds every secret (PSKs, tokens, TOTP, ACME and HTTPS keys): umask 077.
	local rc = os.execute("umask 077; unset SSH_ORIGINAL_COMMAND SSH_CLIENT; " .. exporter .. " > " .. out_tgz .. " 2>/dev/null")
	if rc ~= 0 and rc ~= true then
		fs.remove(out_tgz)
		return { ok = false, error = "Backup archive creation failed" }
	end
	local st = fs.stat(out_tgz)
	local sz = (st and st.size) or 0
	if sz <= 0 then
		fs.remove(out_tgz)
		return { ok = false, error = "Backup archive creation failed" }
	end
	local raw_bin = fs.readfile(out_tgz) or ""
	fs.remove(out_tgz)
	local b64 = ""
	if raw_bin ~= "" then
		local nixio = require "nixio"
		b64 = nixio.bin.b64encode(raw_bin)
	end
	return {
		ok       = (b64 ~= ""),
		filename = "i29-pro-backup-" .. os.date("%Y%m%d-%H%M%S") .. ".tar.gz",
		size     = sz,
		b64      = b64
	}
end

function M.serviceAction(args, ctx)
	local O = ctx.O
	local fs = ctx.fs
	local name = tostring(args.name or "")
	local act  = tostring(args.action or "")
	if not name:match("^[%w_%-%.]+$") or not fs.stat("/etc/init.d/" .. name) then
		return { ok = false, error = "Invalid init service" }
	end
	local ALLOWED = { restart = true, start = true, stop = true, enable = true, disable = true }
	if not ALLOWED[act] then
		return { ok = false, error = "Invalid action" }
	end
	local PROTECTED = {
		boot = true, done = true, network = true, system = true, sysctl = true,
		ppa = true, limitTemperature = true, ap_watchdog = true, steerd = true,
		wireless = true, dropbear = true, uhttpd = true, rpcd = true, firewall = true,
		cron = true, log = true, urandom_seed = true, sysfixtime = true,
		-- 6.12 image: the Wi-Fi daemon, its thermal guard and the boot confirmation
		wpad = true, ["i29-thermal"] = true, ["i29-confirm"] = true, ubus = true
	}
	if (PROTECTED[name] or O.PROTECTED[name]) and (act == "stop" or act == "disable") then
		return { ok = false, error = "Refused: '" .. name .. "' is a protected system invariant" }
	end
	os.execute(string.format("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/%s %s >/dev/null 2>&1", name, act))
	if act == "enable" or act == "disable" then
		local linked = false
		local it = fs.dir("/etc/rc.d")
		if it then for e in it do if e:match("^S%d+(.+)$") == name then linked = true end end end
		if linked ~= (act == "enable") then
			return { ok = false, error = "'" .. name .. "' does not start at boot by itself: nothing changed" }
		end
	end
	return { ok = true, name = name, action = act }
end

function M.manageSshKey(args, ctx)
	local fs = ctx.fs
	local writefile_atomic = ctx.writefile_atomic
	local act = tostring(args.action or "")
	local ak_path = "/etc/dropbear/authorized_keys"
	os.execute("mkdir -p /etc/dropbear && chmod 700 /etc/dropbear")
	local raw = fs.readfile(ak_path) or ""
	local keys = {}
	for line in raw:gmatch("[^\r\n]+") do
		local tr = line:gsub("^%s+", ""):gsub("%s+$", "")
		if tr ~= "" and tr:sub(1, 1) ~= "#" then keys[#keys + 1] = tr end
	end
	if act == "add" then
		local k = tostring(args.key or ""):gsub("^%s+", ""):gsub("%s+$", "")
		if #k < 20 or #k > 1024 or k:match("[\r\n%z]") then
			return { ok = false, error = "Invalid SSH public key length or control chars" }
		end
		if not (k:match("^ssh%-rsa%s+[A-Za-z0-9+/=]+") or k:match("^ssh%-ed25519%s+[A-Za-z0-9+/=]+") or k:match("^ecdsa%-sha2%-nistp256%s+[A-Za-z0-9+/=]+")) then
			return { ok = false, error = "Unsupported key type (expected ssh-rsa, ssh-ed25519, or ecdsa-sha2-nistp256)" }
		end
		keys[#keys + 1] = k
	elseif act == "remove" then
		local idx = math.floor(tonumber(args.index) or 0)
		if idx < 1 or idx > #keys then
			return { ok = false, error = "Invalid SSH key index" }
		end
		table.remove(keys, idx)
	else
		return { ok = false, error = "Invalid action (expected 'add' or 'remove')" }
	end
	writefile_atomic(ak_path, (#keys > 0 and (table.concat(keys, "\n") .. "\n") or ""), 600)
	fs.remove("/tmp/i29_slow.json")
	return { ok = true, count = #keys }
end

function M.setCpuProfile(args, ctx)
	local O = ctx.O
	local SYSROOT = ctx.SYSROOT
	local fs = ctx.fs
	local read_cpufreq_info = ctx.read_cpufreq_info
	local writefile_atomic = ctx.writefile_atomic
	local writefile_direct = ctx.writefile_direct
	local prof = tostring(args.profile or ""):gsub("%s+", "")
	if not O.V.valid_cpu_profile(prof) then
		return { ok = false, error = "Invalid CPU profile (expected performance, balanced, or eco)" }
	end
	if not read_cpufreq_info().available then
		return { ok = false, error = "This kernel has no CPU frequency driver: nothing was changed" }
	end
	if not writefile_atomic("/etc/i29pro_cpu.profile", prof .. "\n", 644) then
		return { ok = false, error = "Failed to write /etc/i29pro_cpu.profile" }
	end
	local gov = (prof == "performance") and "performance" or "conservative"
	local min_khz = (prof == "performance") and "800000" or ((prof == "balanced") and "600000" or "150000")
	local cp = SYSROOT .. "/sys/devices/system/cpu/cpu0/cpufreq"
	if fs.stat(cp .. "/scaling_governor") then
		writefile_direct(cp .. "/scaling_governor", gov .. "\n")
	end
	if fs.stat(cp .. "/scaling_min_freq") then
		writefile_direct(cp .. "/scaling_min_freq", min_khz .. "\n")
	end
	local info = O.settle(read_cpufreq_info, function(i)
		return i.throttled or i.governor ~= gov or i.min_mhz * 1000 == tonumber(min_khz)
	end)
	local res = {
		ok       = true,
		profile  = prof,
		governor = info.governor,
		cur_mhz  = info.cur_mhz,
		min_mhz  = info.min_mhz
	}
	-- The kernel has the last word: read back what it took.
	res.max_mhz, res.throttled = info.max_mhz, info.throttled
	if info.governor ~= gov then
		res.ok, res.error = false, "The kernel refused the governor " .. gov .. " (still " .. info.governor .. ")"
	elseif info.min_mhz * 1000 ~= tonumber(min_khz) and not info.throttled then
		res.ok, res.error = false, string.format("The kernel kept a minimum of %d MHz", info.min_mhz)
	end
	return res
end

function M.getConfigDiff(ctx)
	local O = ctx.O
	local fs = ctx.fs
	local names = { "wireless", "network", "firewall", "uhttpd", "dropbear", "vlan", "system" }
	local function read_lines(p)
		local s = fs.readfile(p)
		if not s then return nil end
		local arr, map = {}, {}
		for ln in s:gmatch("[^\r\n]+") do
			local t = O.V.redact_cfg_line(ln:gsub("%s+$", ""))
			if t ~= "" then arr[#arr + 1] = t; map[t] = (map[t] or 0) + 1 end
		end
		return arr, map
	end
	local bts = tonumber((fs.readfile("/etc/i29pro_baseline/.ts") or ""):match("^(%d+)"))
	local has_custom = false
	local files = {}
	for _, nm in ipairs(names) do
		local cur_p = "/etc/config/" .. nm
		local cb_p = "/etc/i29pro_baseline/" .. nm .. ".base"
		local fb_p = "/root/factory_backup/" .. nm .. ".factory"
		local rom_p = "/rom/etc/config/" .. nm
		local base_p = fs.stat(cb_p) and cb_p or (fs.stat(fb_p) and fb_p or (fs.stat(rom_p) and rom_p or nil))
		if base_p == cb_p then has_custom = true end
		local ca, cm = read_lines(cur_p)
		if base_p and ca then
			local ba, bm = read_lines(base_p)
			local dlines, add_c, rem_c = {}, 0, 0
			local cur_used = {}
			for _, l in ipairs(ba or {}) do
				cur_used[l] = (cur_used[l] or 0)
				if not cm[l] or cur_used[l] >= cm[l] then
					rem_c = rem_c + 1
					if #dlines < 80 then dlines[#dlines + 1] = "- " .. l end
				else
					cur_used[l] = cur_used[l] + 1
				end
			end
			local base_used = {}
			for _, l in ipairs(ca) do
				base_used[l] = (base_used[l] or 0)
				if not (bm and bm[l]) or base_used[l] >= bm[l] then
					add_c = add_c + 1
					if #dlines < 80 then dlines[#dlines + 1] = "+ " .. l end
				else
					base_used[l] = base_used[l] + 1
				end
			end
			files[#files + 1] = { file = cur_p, baseline = base_p, added = add_c, removed = rem_c, lines = dlines }
		end
	end
	return { ok = true, has_custom_baseline = has_custom, baseline_ts = bts, files = files }
end

function M.runDiag(args, ctx)
	local exec_out = ctx.exec_out
	local shq = ctx.shq
	local tool = tostring(args.tool or "")
	local target = tostring(args.target or ""):gsub("^%s+", ""):gsub("%s+$", "")
	if tool ~= "ping" and tool ~= "nslookup" and tool ~= "traceroute" then
		return { ok = false, error = "Invalid tool (expected 'ping', 'traceroute', or 'nslookup')" }
	end
	if #target == 0 or #target > 128 or target:sub(1, 1) == "-" or not target:match("^[%w%.%-:]+$") then
		return { ok = false, error = "Invalid target hostname or IP" }
	end
	local count = math.floor(tonumber(args.count) or 3)
	if count < 1 then count = 1 elseif count > 4 then count = 4 end
	local cmd
	if tool == "ping" then
		cmd = string.format("ping -c %d -W 2 '%s' 2>&1", count, target)
	elseif tool == "traceroute" then
		-- One question per hop, one second each: 20 s at most. rpcd stops a call after 30 s, and the whole answer is lost
		cmd = string.format("traceroute -m 20 -q 1 -w 1 -n '%s' 2>&1", target)
	elseif tool == "nslookup" then
		cmd = string.format("nslookup '%s' 2>&1", target)
	else
		return { ok = false, error = "Invalid tool (expected 'ping', 'traceroute', or 'nslookup')" }
	end
	-- exec_out drops stderr, where "bad address" and "unreachable" are written
	local out = exec_out("sh -c " .. shq(cmd))
	return { ok = (out ~= ""), tool = tool, target = target, output = out:gsub("%s+$", "") }
end

return M
