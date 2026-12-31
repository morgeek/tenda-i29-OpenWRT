-- Home Assistant / MQTT RPC method implementations extracted from usr/libexec/rpcd/i29pro.
-- Lazy-loaded via O.load_mod("mqtt_methods") (0 new top-level locals).
local M = {}

local function valid_broker_host(h)
	return type(h) == "string" and #h >= 1 and #h <= 128 and h:match("^[%w%.%-:]+$") ~= nil
end

function M.haState(ctx)
	local st = ctx.ha_state()
	st.ok = true
	return st
end

function M.haCommand(args, ctx)
	local MQTT_CMDS = ctx.MQTT_CMDS
	local mqtt_cmd_enabled = ctx.mqtt_cmd_enabled
	local methods = ctx.methods
	local uget = ctx.uget
	local exec_out = ctx.exec_out
	local O = ctx.O
	local radio_on = ctx.radio_on
	local fs = ctx.fs
	local audit_log = ctx.audit_log
	local cmd = tostring(args.cmd or "")
	local known = false
	for _, c in ipairs(MQTT_CMDS) do if c == cmd then known = true end end
	if not known then return { ok = false, error = "unknown command" } end
	-- Checked again here: the switches of /pro/ hold even if someone calls this method directly
	if not mqtt_cmd_enabled(cmd) then return { ok = false, error = "disabled" } end
	local on = (args.on == true)
	local mac = tostring(args.mac or ""):lower()
	local res

	if cmd == "led" then
		res = methods.setLed.call({ mode = on and "on" or "off" })
	elseif cmd == "guest_wifi" then
		local secs = {}
		for _, s in ipairs({ "radio0_1", "radio1_1" }) do
			if uget("wireless." .. s .. ".ssid") ~= "" then secs[#secs + 1] = s end
		end
		if #secs == 0 then return { ok = false, error = "no guest network: set it up in /pro/ first" } end
		local c = {}
		for _, s in ipairs(secs) do c[#c + 1] = string.format("uci set wireless.%s.disabled=%s", s, on and "0" or "1") end
		exec_out(table.concat(c, " && ") .. " && uci commit wireless")
		O.wifi_reload()
		res = { ok = true }
	elseif cmd == "radio_24" or cmd == "radio_5" then
		local r, other = "radio0", "radio1"
		if cmd == "radio_5" then r, other = "radio1", "radio0" end
		if not on and not radio_on(other) then return { ok = false, error = "last radio" } end
		exec_out(string.format("uci set wireless.%s.disabled=%s && uci commit wireless", r, on and "0" or "1"))
		O.wifi_reload()
		res = { ok = true }
	elseif cmd == "client_disconnect" then
		res = methods.kickStation.call({ ifname = tostring(args.ifname or ""), mac = mac })
	elseif cmd == "client_block" then
		res = methods.managePausedMacs.call({ action = on and "pause" or "resume", mac = mac })
	elseif cmd == "config_backup" then
		if not fs.access("/usr/sbin/i29-cfgbackup") then return { ok = false, error = "no settings backup on this image" } end
		os.execute("PATH=/usr/sbin:/usr/bin:/sbin:/bin /usr/sbin/i29-cfgbackup save >/dev/null 2>&1")
		res = { ok = true }
	elseif cmd == "reboot" then
		res = methods.rebootSystem.call()
	end
	res = type(res) == "table" and res or {}
	local ok = (res.ok == true)
	audit_log("haCommand", string.format("%s %s%s from Home Assistant: %s", cmd, on and "on" or "off",
		mac ~= "" and (" " .. mac) or "", ok and "done" or ("FAILED " .. tostring(res.error or "error"):sub(1, 60))), true)
	return { ok = ok, error = (not ok) and tostring(res.error or "failed") or nil }
end

function M.getMqtt(ctx)
	local uget = ctx.uget
	local exec_out = ctx.exec_out
	local MQTT_EVENTS = ctx.MQTT_EVENTS
	local MQTT_CMDS = ctx.MQTT_CMDS
	local mqtt_cmd_enabled = ctx.mqtt_cmd_enabled
	local fs = ctx.fs
	local MQTTD = ctx.MQTTD
	local PLATFORM = ctx.PLATFORM
	local mqtt_status = ctx.mqtt_status
	local cfg = {
		enabled = uget("i29mqtt.main.enabled") == "1",
		host = uget("i29mqtt.main.host"),
		port = tonumber(uget("i29mqtt.main.port")) or 1883,
		username = uget("i29mqtt.main.username"),
		has_password = uget("i29mqtt.main.password") ~= "",
		name = uget("i29mqtt.main.name"),
		interval_fast = tonumber(uget("i29mqtt.main.interval_fast")) or 30,
		interval_slow = tonumber(uget("i29mqtt.main.interval_slow")) or 300,
		consider_home = tonumber(uget("i29mqtt.main.consider_home")) or 180,
		trackers = uget("i29mqtt.main.trackers"),
		allow = {}, events = {}, commands = {}
	}
	if cfg.trackers == "" then cfg.trackers = "all" end
	if cfg.name == "" then cfg.name = "Tenda i29" end
	for m in exec_out("uci -q get i29mqtt.main.allow"):gmatch("%S+") do cfg.allow[#cfg.allow + 1] = m end
	for _, e in ipairs(MQTT_EVENTS) do cfg.events[e] = uget("i29mqtt.events." .. e) ~= "0" end
	for _, c in ipairs(MQTT_CMDS) do cfg.commands[c] = mqtt_cmd_enabled(c) end
	-- Wi-Fi health per device (off by default)
	cfg.health = {
		enabled = uget("i29mqtt.health.enabled") == "1",
		weak_rssi = tonumber(uget("i29mqtt.health.weak_rssi")) or -80,
		reconnect_limit = tonumber(uget("i29mqtt.health.reconnect_limit")) or 6
	}
	return { ok = true, installed = fs.access(MQTTD) and true or false, platform = PLATFORM, config = cfg, status = mqtt_status() }
end

function M.setMqtt(args, ctx)
	local sq = ctx.sq
	local MQTT_EVENTS = ctx.MQTT_EVENTS
	local MQTT_CMDS = ctx.MQTT_CMDS
	local exec_out = ctx.exec_out
	local fs = ctx.fs
	local host = tostring(args.host or "")
	if args.enabled == true and not valid_broker_host(host) then return { ok = false, error = "Invalid broker address" } end
	if host ~= "" and not valid_broker_host(host) then return { ok = false, error = "Invalid broker address" } end
	local port = math.floor(tonumber(args.port) or 1883)
	if port < 1 or port > 65535 then return { ok = false, error = "Invalid port" } end
	local user = tostring(args.username or "")
	if #user > 64 or user:match("[%c'\"\\%s]") then return { ok = false, error = "Invalid user name" } end
	local pw = args.password
	if pw ~= nil then
		pw = tostring(pw)
		if #pw > 128 or pw:match("[%c]") then return { ok = false, error = "Invalid password" } end
	end
	local name = tostring(args.name or "Tenda i29")
	if #name < 1 or #name > 48 or name:match("[%c'\"\\]") then return { ok = false, error = "Invalid name" } end
	local function clamp(v, lo, hi, def)
		v = math.floor(tonumber(v) or def)
		return (v < lo) and lo or ((v > hi) and hi or v)
	end
	local trackers = tostring(args.trackers or "all")
	if trackers ~= "all" and trackers ~= "allowlist" and trackers ~= "off" then return { ok = false, error = "Invalid tracker mode" } end
	local allow = {}
	for tok in tostring(args.allow or ""):gmatch("[^%s,;]+") do
		local m = tok:lower():match("^(%x%x:%x%x:%x%x:%x%x:%x%x:%x%x)$")
		if not m then return { ok = false, error = "Invalid MAC address: " .. tok:sub(1, 20) } end
		if #allow < 64 then allow[#allow + 1] = m end
	end

	local c = {
		"uci -q get i29mqtt.main >/dev/null || { touch /etc/config/i29mqtt; uci set i29mqtt.main=mqtt; }",
		"uci -q get i29mqtt.events >/dev/null || uci set i29mqtt.events=events",
		"uci -q get i29mqtt.commands >/dev/null || uci set i29mqtt.commands=commands",
		"uci set i29mqtt.main.enabled=" .. ((args.enabled == true) and "1" or "0"),
		"uci set i29mqtt.main.host=" .. sq(host),
		"uci set i29mqtt.main.port=" .. port,
		"uci set i29mqtt.main.username=" .. sq(user),
		"uci set i29mqtt.main.name=" .. sq(name),
		"uci set i29mqtt.main.interval_fast=" .. clamp(args.interval_fast, 10, 3600, 30),
		"uci set i29mqtt.main.interval_slow=" .. clamp(args.interval_slow, 60, 86400, 300),
		"uci set i29mqtt.main.consider_home=" .. clamp(args.consider_home, 30, 3600, 180),
		"uci set i29mqtt.main.trackers=" .. trackers,
		"uci -q delete i29mqtt.main.allow || true"
	}
	for _, m in ipairs(allow) do c[#c + 1] = "uci add_list i29mqtt.main.allow=" .. m end
	if args.clear_password == true then
		c[#c + 1] = "uci -q delete i29mqtt.main.password || true"
	elseif pw ~= nil and pw ~= "" then
		c[#c + 1] = "uci set i29mqtt.main.password=" .. sq(pw)
	end
	if type(args.events) == "table" then
		for _, e in ipairs(MQTT_EVENTS) do
			if args.events[e] ~= nil then c[#c + 1] = string.format("uci set i29mqtt.events.%s=%s", e, args.events[e] == true and "1" or "0") end
		end
	end
	if type(args.commands) == "table" then
		for _, k in ipairs(MQTT_CMDS) do
			if args.commands[k] ~= nil then c[#c + 1] = string.format("uci set i29mqtt.commands.%s=%s", k, args.commands[k] == true and "1" or "0") end
		end
	end
	if type(args.health) == "table" then
		local h = args.health
		c[#c + 1] = "uci -q get i29mqtt.health >/dev/null || uci set i29mqtt.health=health"
		c[#c + 1] = "uci set i29mqtt.health.enabled=" .. ((h.enabled == true) and "1" or "0")
		c[#c + 1] = "uci set i29mqtt.health.weak_rssi=" .. clamp(h.weak_rssi, -95, -50, -80)
		c[#c + 1] = "uci set i29mqtt.health.reconnect_limit=" .. clamp(h.reconnect_limit, 2, 16, 6)
	end
	c[#c + 1] = "chmod 600 /etc/config/i29mqtt && uci commit i29mqtt"
	exec_out(table.concat(c, " && "))
	if fs.access("/etc/init.d/i29-mqttd") then
		os.execute("/etc/init.d/i29-mqttd enable >/dev/null 2>&1; /etc/init.d/i29-mqttd restart >/dev/null 2>&1")
	end
	return { ok = true }
end

function M.testMqtt(args, ctx)
	local fs = ctx.fs
	local MQTTD = ctx.MQTTD
	local sq = ctx.sq
	local nixio = ctx.nixio
	local writefile_atomic = ctx.writefile_atomic
	local exec_out = ctx.exec_out
	local json = ctx.json
	if not fs.access(MQTTD) then return { ok = false, error = "i29-mqttd is not installed" } end
	local host = tostring(args.host or "")
	if not valid_broker_host(host) then return { ok = false, error = "Invalid broker address" } end
	local port = math.floor(tonumber(args.port) or 1883)
	if port < 1 or port > 65535 then return { ok = false, error = "Invalid port" } end
	local user, pw = tostring(args.username or ""), tostring(args.password or "")
	if #user > 64 or user:match("[%c'\"\\%s]") or #pw > 128 or pw:match("%c") then return { ok = false, error = "Invalid login" } end
	-- Empty password field: test with the saved one. A typed one goes through a file only root can read, never a
	-- command line (visible in /proc to every process).
	local env = string.format("I29_MQTT_HOST=%s I29_MQTT_PORT=%d I29_MQTT_USER=%s", sq(host), port, sq(user))
	local pwfile
	if pw ~= "" then
		pwfile = string.format("/tmp/i29-mqtt-test-%d.pw", nixio.getpid())
		if not writefile_atomic(pwfile, pw, 600) then return { ok = false, error = "cannot write /tmp" } end
		env = env .. " I29_MQTT_PASS_FILE=" .. pwfile
	end
	local out = exec_out(env .. " " .. MQTTD .. " -T")
	if pwfile then fs.remove(pwfile) end
	local ok, res = pcall(json.parse, out)
	return (ok and type(res) == "table") and res or { ok = false, error = "no answer" }
end

function M.mqttAction(args, ctx)
	local exec_out = ctx.exec_out
	local act = tostring(args.action or "")
	local pid = tonumber(exec_out("pidof i29-mqttd"):match("%d+") or "")
	if act == "republish" then
		if not pid then return { ok = false, error = "the link is off" } end
		os.execute("kill -USR2 " .. pid)
		return { ok = true }
	elseif act == "remove" then
		-- The daemon removes every entity it announced, then stops; switched off so procd does not start it again
		exec_out("uci -q set i29mqtt.main.enabled=0 && uci commit i29mqtt")
		if pid then os.execute("kill -USR1 " .. pid) end
		return { ok = true, was_running = pid ~= nil }
	end
	return { ok = false, error = "Invalid action (expected republish or remove)" }
end

return M
