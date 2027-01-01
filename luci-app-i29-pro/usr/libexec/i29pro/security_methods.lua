-- Security, TLS/ACME, 2FA, backup restore, and neighbors RPC implementations
-- extracted from usr/libexec/rpcd/i29pro. Lazy-loaded via O.load_mod("security_methods").
local M = {}

function M.restoreBackup(args, ctx)
	local O = ctx.O
	local PLATFORM = ctx.PLATFORM
	local backup_platform = ctx.backup_platform
	local do_config_guard = ctx.do_config_guard
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local writefile_atomic = ctx.writefile_atomic
	local b64 = tostring(args.b64 or ""):gsub("%s+", "")
	if #b64 < 20 or #b64 > 262144 then
		return { ok = false, error = "Invalid backup payload size" }
	end
	local ok_nix, nixio = pcall(require, "nixio")
	if not ok_nix or not nixio.bin or not nixio.bin.b64decode then
		return { ok = false, error = "nixio.bin.b64decode unavailable" }
	end
	local raw = nixio.bin.b64decode(b64)
	if not raw or #raw < 32 or #raw > 196608 or raw:sub(1, 2) ~= "\31\139" then
		return { ok = false, error = "Invalid .tar.gz gzip header or size" }
	end
	local tgz = "/tmp/i29_restore.tar.gz"
	local stage = "/tmp/i29_restore_stage"
	writefile_atomic(tgz, raw, 600)
	local list_out = exec_out("tar -tvzf " .. tgz)
	if list_out == "" then
		fs.remove(tgz)
		return { ok = false, error = "Failed to inspect archive with tar -tvzf" }
	end
	local function allowed_rel(p)
		return O.R.restore_allowed_rel(p, O.V.restore_safe_name)
	end
	local count, total_bytes, rels = 0, 0, {}
	local MAX_ENTRIES, MAX_BYTES = 512, 2 * 1024 * 1024
	for line in list_out:gmatch("[^\r\n]+") do
		local ftype = line:sub(1, 1)
		if ftype ~= "-" and ftype ~= "d" then
			fs.remove(tgz)
			return { ok = false, error = "Unsafe entry type in archive: " .. line }
		end
		-- Bound the extracted size (tmpfs = RAM): a ~190 KB gzip of zeros would
		-- otherwise expand to ~190 MB and OOM the router.
		local esz = tonumber(line:match("^%S+%s+%S+%s+(%d+)%s+%d%d%d%d%-"))
		if not esz then
			fs.remove(tgz)
			return { ok = false, error = "Unrecognized tar listing line" }
		end
		total_bytes = total_bytes + esz
		if total_bytes > MAX_BYTES or count >= MAX_ENTRIES then
			fs.remove(tgz)
			return { ok = false, error = "Backup archive too large once extracted (max 2 MiB / 512 entries)" }
		end
		local entry = line:match("%d%d%d%d%-%d%d%-%d%d%s+%d%d:%d%d:%d%d%s+(.+)$")
			or line:match("%d%d%d%d%-%d%d%-%d%d%s+%d%d:%d%d%s+(.+)$")
		if not entry then
			fs.remove(tgz)
			return { ok = false, error = "Unrecognized tar listing line" }
		end
		entry = entry:gsub("^%./", "")
		if ftype == "-" and not allowed_rel(entry) then
			fs.remove(tgz)
			return { ok = false, error = "Disallowed archive path: " .. entry }
		elseif ftype == "d" then
			local dir_rel = entry:gsub("/+$", "")
			if dir_rel ~= "" and dir_rel ~= "." and not O.V.restore_safe_name(dir_rel) then
				fs.remove(tgz)
				return { ok = false, error = "Unsafe path in archive: " .. entry }
			end
		end
		if ftype == "-" then rels[#rels + 1] = entry end
		count = count + 1
	end
	if count == 0 then
		fs.remove(tgz)
		return { ok = false, error = "Archive contains no entries" }
	end
	os.execute("rm -rf " .. stage .. " && mkdir -p " .. stage)
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin tar -C " .. stage .. " -xzf " .. tgz .. " 2>/dev/null")
	fs.remove(tgz)
	if backup_platform(stage) ~= PLATFORM then
		os.execute("rm -rf " .. stage)
		return { ok = false, error = "This backup comes from the other system (Tenda's Linux 4.9 or the 6.12 image): its network and Wi-Fi settings would not work here" }
	end

	local fit = O.restore_fit(stage)

	-- Walk extracted staging tree safely (lstat == reg only, never follows symlinks)
	local copied = 0
	local function walk_copy(rel)
		local sp = stage .. "/" .. rel
		local lst = fs.lstat(sp)
		if not lst then return true end
		if lst.type == "dir" then
			local it = fs.dir(sp)
			if it then
				for name in it do
					if name ~= "." and name ~= ".." then
						local ok_w, err_w = walk_copy(rel == "" and name or (rel .. "/" .. name))
						if not ok_w then return false, err_w end
					end
				end
			end
			return true
		elseif lst.type == "reg" then
			if not allowed_rel(rel) then
				return false, "Disallowed staged path: " .. rel
			end
			local data = fs.readfile(sp) or ""
			local dst = "/" .. rel
			-- No shell: names come from an uploaded archive (already restricted by
			-- O.V.restore_safe_name, but keep the sinks shell-free as defence in depth).
			local parent = dst:match("^(.*)/[^/]+$") or "/etc"
			if not fs.stat(parent) and not (fs.mkdirr and fs.mkdirr(parent)) then
				return false, "Failed to create " .. parent
			end
			local cur_st = fs.stat(dst)
			if not writefile_atomic(dst, data, O.R.restore_file_mode(rel, cur_st and cur_st.modedec)) then
				return false, "Failed to write " .. dst
			end
			if rel:sub(1, 12) == "etc/i29acme/" then
				fs.chmod("/etc/i29acme", 700)
			end
			copied = copied + 1
			return true
		else
			return false, "Unsafe entry type in staged archive: " .. rel
		end
	end

	-- The staging tree holds every secret of the archive: never leave it behind,
	-- including when the Config Guard refuses to arm (full /overlay).
	local ok_g, err_g = pcall(do_config_guard, "arm", nil, stage, rels)
	if not ok_g then
		os.execute("rm -rf " .. stage)
		error(err_g, 0)
	end
	local ok_w, err_w = walk_copy("")
	os.execute("rm -rf " .. stage)
	-- An old backup may hold a value that rpcd refuses: /pro/ would be closed at the next start (see setWebTimeout)
	if (tonumber((exec_out("uci -q get rpcd.@rpcd[0].timeout"):gsub("%s+$", ""))) or 0) > 600 then
		exec_out("uci set rpcd.@rpcd[0].timeout=30 && uci commit rpcd")
	end
	if not ok_w then
		return { ok = false, error = err_w }
	end
	fs.remove("/tmp/i29_slow.json")
	-- The backup may be the one of another mode: its Wi-Fi, its DHCP server or none, the services that it needs
	os.execute("(sleep 1; export PATH=/usr/sbin:/usr/bin:/sbin:/bin; " .. O.reload_all_cmd() .. "/etc/init.d/firewall reload; /etc/init.d/uhttpd reload; "
		.. "/etc/init.d/dnsmasq enabled && /etc/init.d/dnsmasq restart; " .. O.MODE_CMD
		.. "[ -x /etc/init.d/i29-mqttd ] && { /etc/init.d/i29-mqttd enable; /etc/init.d/i29-mqttd restart; }) >/dev/null 2>&1 </dev/null &")
	return { ok = true, entries = copied, guard_armed = true, replaced = fit }
end

function M.setAcmeConfig(args, ctx)
	local O = ctx.O
	local acme_valid_domain = ctx.acme_valid_domain
	local fs = ctx.fs
	local read_acme_cfg_raw = ctx.read_acme_cfg_raw
	local read_acme_status = ctx.read_acme_status
	local writefile_atomic = ctx.writefile_atomic
	local enabled  = (args.enabled == true)
	local staging  = (args.staging == true)
	local domain   = tostring(args.domain or ""):gsub("^%s+", ""):gsub("%s+$", ""):lower()
	local email    = tostring(args.email or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local provider = tostring(args.provider or "cloudflare"):gsub("^%s+", ""):gsub("%s+$", ""):lower()
	local zone_id  = tostring(args.zone_id or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local wh_url   = tostring(args.webhook_url or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local new_tok  = tostring(args.api_token or ""):gsub("^%s+", ""):gsub("%s+$", "")
	local renew_d  = math.max(1, math.min(85, math.floor(tonumber(args.renew_days) or 30)))
	local prop_s   = math.max(5, math.min(300, math.floor(tonumber(args.propagation_sec) or 20)))
	-- The UI only ever sees the redacted URL: submitting it back unchanged keeps the stored one.
	do
		local stored_wh = tostring(read_acme_cfg_raw().webhook_url or "")
		if stored_wh ~= "" and wh_url == O.V.redact_url(stored_wh) then wh_url = stored_wh end
	end

	if (enabled or domain ~= "") and not acme_valid_domain(domain) then
		return { ok = false, error = "Invalid domain name (expected FQDN or *.FQDN)" }
	end
	if email ~= "" and (#email > 128 or not email:match("^[%w%.%_%-%+]+@[%w%-%.]+%.[%a]+$")) then
		return { ok = false, error = "Invalid email address" }
	end
	if provider ~= "cloudflare" and provider ~= "duckdns" and provider ~= "desec" and provider ~= "webhook" then
		return { ok = false, error = "Unsupported DNS provider" }
	end
	if zone_id ~= "" and (#zone_id > 128 or not zone_id:match("^[%w%.%_%-]+$")) then
		return { ok = false, error = "Invalid DNS zone ID" }
	end
	if enabled and provider == "cloudflare" and zone_id == "" then
		return { ok = false, error = "Cloudflare DNS provider requires Zone ID" }
	end
	if wh_url ~= "" and (#wh_url > 256 or wh_url:sub(1, 8) ~= "https://" or wh_url:find("[%s'\r\n%z\"]")) then
		return { ok = false, error = "Webhook URL must start with https:// without spaces or quotes" }
	end
	if enabled and provider == "webhook" and wh_url == "" then
		return { ok = false, error = "Webhook DNS provider requires HTTPS webhook URL" }
	end
	if new_tok ~= "" and (#new_tok > 512 or new_tok:find("[\r\n%z'\"]")) then
		return { ok = false, error = "Invalid API token characters or length" }
	end

	local cur = read_acme_cfg_raw()
	local eff_tok = (args.clear_token == true) and "" or ((new_tok ~= "") and new_tok or cur.token)
	if enabled and eff_tok == "" and provider ~= "webhook" then
		return { ok = false, error = "API token required when ACME renewal is enabled" }
	end

	os.execute("mkdir -p /etc/i29acme && chmod 700 /etc/i29acme")
	local cfg_lines = {
		"ENABLED=" .. (enabled and "1" or "0"),
		"STAGING=" .. (staging and "1" or "0"),
		"DOMAIN=" .. domain,
		"EMAIL=" .. email,
		"PROVIDER=" .. provider,
		"ZONE_ID=" .. zone_id,
		"WEBHOOK_URL=" .. wh_url,
		"RENEW_DAYS=" .. tostring(renew_d),
		"PROPAGATION_SEC=" .. tostring(prop_s),
		"API_TOKEN=" .. eff_tok
	}
	if cur.kid ~= "" and cur.staging == staging then
		cfg_lines[#cfg_lines + 1] = "KID=" .. cur.kid
	end
	if not writefile_atomic("/etc/i29acme/config", table.concat(cfg_lines, "\n") .. "\n", "0600") then
		return { ok = false, error = "Failed to save /etc/i29acme/config" }
	end

	local cron_path = "/etc/crontabs/root"
	local raw_cron = fs.readfile(cron_path) or ""
	local clines, skip = {}, false
	for line in raw_cron:gmatch("[^\r\n]+") do
		if line == "# BEGIN i29-acme" then
			skip = true
		elseif line == "# END i29-acme" then
			skip = false
		elseif not skip then
			clines[#clines + 1] = line
		end
	end
	if enabled then
		clines[#clines + 1] = "# BEGIN i29-acme"
		clines[#clines + 1] = "17 3 * * * /usr/sbin/i29acme renew >/dev/null 2>&1"
		clines[#clines + 1] = "# END i29-acme"
	end
	writefile_atomic(cron_path, table.concat(clines, "\n") .. "\n")
	os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/cron restart >/dev/null 2>&1")
	fs.remove("/tmp/i29_slow.json")
	return { ok = true, acme = read_acme_status() }
end

function M.manageTotp(args, req, h)
	local O = h.O
	local TOTP_PEND_PATH = h.TOTP_PEND_PATH
	local TOTP_SEC_PATH = h.TOTP_SEC_PATH
	local exec_out = h.exec_out
	local fs = h.fs
	local readfile = h.readfile
	local totp_check = h.totp_check
	local totp_clear_sessions = h.totp_clear_sessions
	local totp_mark_session = h.totp_mark_session
	local totp_state = h.totp_state
	local writefile_atomic = h.writefile_atomic
	local act = tostring(args.action or "")
	local code = tostring(args.code or "")
	local sid = req and req.sid
	local sec_path = TOTP_SEC_PATH
	local pend_path = TOTP_PEND_PATH
	local state, cur = totp_state()
	if state == "broken" then
		return { ok = false, enabled = true, verified = false, broken = true,
			error = "The 2FA key stored on the router is damaged, so nobody can sign in. Repair it by SSH: rm " .. sec_path
				.. " (2FA is then off), and set 2FA up again" }
	end
	local clock = O.clock_unset() or nil	-- told with each refusal: the code may be the right one
	if clock and (act == "setup" or act == "enable") then
		return { ok = false, clock_unset = true, error = "The router does not know the time yet: 2FA would refuse every code. Give it Internet access, wait a minute, then try again" }
	end
	if act == "setup" then
		-- Re-enrolling while 2FA is active must prove possession of the current secret.
		if cur then
			local ok, err = totp_check(cur, code, nil, sid)
			if not ok then return { ok = false, error = err } end
		end
		local f = io.open("/dev/urandom", "rb")
		local rnd = f and f:read(20) or ""
		if f then f:close() end
		if #rnd < 20 then return { ok = false, error = "Entropy unavailable" } end
		local b32 = O.T.base32_encode(rnd)
		writefile_atomic(pend_path, b32 .. "\n", 600)
		local host = exec_out("uci -q get system.@system[0].hostname"):gsub("[%s'\"]+", "")
		if host == "" then host = "i29-Pro" end
		local uri = "otpauth://totp/i29%20Pro:" .. host .. "?secret=" .. b32 .. "&issuer=i29%20Pro&digits=6&period=30"
		return { ok = true, secret = b32, otpauth_uri = uri }
	elseif act == "enable" then
		local pend = readfile(pend_path)
		if not pend or #pend < 16 then return { ok = false, error = "No pending TOTP setup" } end
		local ok, err = totp_check(pend, code, nil, sid)
		if not ok then return { ok = false, error = err } end
		writefile_atomic(sec_path, pend .. "\n", 600)
		fs.remove(pend_path)
		-- Sessions verified against a previous secret lose their 2FA grant;
		-- the session that just proved the new code keeps working.
		totp_clear_sessions()
		totp_mark_session(sid)
		return { ok = true, enabled = true }
	elseif act == "verify" then
		if not cur then return { ok = true, enabled = false, verified = true } end
		local ok, err = totp_check(cur, code, nil, sid)
		if not ok then return { ok = false, enabled = true, verified = false, clock_unset = clock, error = err } end
		totp_mark_session(sid)
		return { ok = true, enabled = true, verified = true }
	elseif act == "disable" then
		if not cur then return { ok = true, enabled = false } end
		local ok, err = totp_check(cur, code, nil, sid)
		if not ok then return { ok = false, clock_unset = clock, error = err } end
		O.remove(sec_path)
		fs.remove(pend_path)
		totp_clear_sessions()
		return { ok = true, enabled = false }
	end
	return { ok = false, error = "Invalid TOTP action" }
end

function M.manageNeighbors(args, ctx)
	local O = ctx.O
	local apply_neighbors = ctx.apply_neighbors
	local fs = ctx.fs
	local json = ctx.json
	local peer_status = ctx.peer_status
	local valid_peer_host = ctx.valid_peer_host
	local valid_peer_token = ctx.valid_peer_token
	local valid_spki_pin = ctx.valid_spki_pin
	local writefile_atomic = ctx.writefile_atomic
	local act = tostring(args.action or "")
	local path = "/etc/i29pro_neighbors.json"
	local raw = fs.readfile(path) or "[]"
	local ok_p, list = pcall(json.parse, raw)
	if not ok_p or type(list) ~= "table" then list = {} end
	if act == "add" then
		local ifn = tostring(args.ifname or "wlan2.1")
		local bssid = tostring(args.bssid or ""):lower()
		local ssid = tostring(args.ssid or "")
		local ch = math.floor(tonumber(args.channel) or 0)
		if not ifn:match("^wlan[02]%.[12]$") or not bssid:match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") then
			return { ok = false, error = "Invalid interface or BSSID" }
		end
		if #ssid < 1 or #ssid > 32 or ssid:match("[%z\r\n'\"]") then
			return { ok = false, error = "Invalid SSID (1-32 chars)" }
		end
		if ch < 1 or ch > 165 then return { ok = false, error = "Invalid channel (1-165)" } end
		if #list >= 16 then return { ok = false, error = "Maximum 16 802.11k neighbors supported" } end
		local opc = tonumber(args.op_class) or (ch <= 14 and 81 or (ch >= 100 and 121 or 128))
		local phy = tonumber(args.phy_type) or 14
		local out = {}
		for _, n in ipairs(list) do if not (n.ifname == ifn and n.bssid == bssid) then out[#out + 1] = n end end
		out[#out + 1] = { ifname = ifn, bssid = bssid, ssid = ssid, channel = ch, op_class = opc, phy_type = phy }
		list = out
		writefile_atomic(path, json.stringify(list) or "[]", 600)
		apply_neighbors(list)
	elseif act == "delete" then
		local ifn = tostring(args.ifname or "")
		local bssid = tostring(args.bssid or ""):lower()
		local out = {}
		for _, n in ipairs(list) do if not (n.ifname == ifn and n.bssid == bssid) then out[#out + 1] = n end end
		list = out
		writefile_atomic(path, json.stringify(list) or "[]", 600)
		apply_neighbors(list)
	elseif act == "sync" then
		apply_neighbors(list)
	elseif act == "sync_fleet" then
		local fraw = fs.readfile("/etc/i29pro_fleet.json") or "[]"
		local ok_f, peers = pcall(json.parse, fraw)
		if not ok_f or type(peers) ~= "table" then peers = {} end
		local polled, added = 0, 0
		for _, p in ipairs(peers) do
			local port = type(p) == "table" and tonumber(p.port) or nil
			if type(p) == "table" and valid_peer_host(p.host) and port and port == math.floor(port)
			and port >= 1 and port <= 65535 and valid_spki_pin(p.pin)
			and valid_peer_token(p.token) then
				polled = polled + 1
				local st = peer_status(p)
				if st then
					for _, r in ipairs(st.radios or {}) do
						local bssid = tostring(r.bssid or ""):lower()
						local ssid = tostring(r.ssid or "")
						local ch = math.floor(tonumber(r.channel) or 0)
						if O.V.valid_mac(bssid) and #ssid >= 1 and #ssid <= 32 and ssid ~= "-" and not ssid:match("[%z\r\n'\"]") and ch >= 1 and ch <= 165 then
							local ifn = (ch > 14 or r.band == "5 GHz") and "wlan2.1" or "wlan0.1"
							local opc = (ch <= 14) and 81 or ((ch >= 100) and 121 or 128)
							local out = {}
							local found_existing = false
							for _, n in ipairs(list) do
								if n.ifname == ifn and n.bssid == bssid then
									found_existing = true
								else
									out[#out + 1] = n
								end
							end
							if #out < 16 then
								out[#out + 1] = { ifname = ifn, bssid = bssid, ssid = ssid, channel = ch, op_class = opc, phy_type = 14 }
								list = out
								if not found_existing then added = added + 1 end
							end
						end
					end
				end
			end
		end
		writefile_atomic(path, json.stringify(list) or "[]", 600)
		apply_neighbors(list)
		return { ok = true, peers_polled = polled, added = added, neighbors = list }
	elseif act ~= "list" then
		return { ok = false, error = "Invalid action (add/delete/sync/sync_fleet/list)" }
	end
	return { ok = true, neighbors = list }
end

return M
