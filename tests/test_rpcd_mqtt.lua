#!/usr/bin/env lua5.1
-- Unit tests of the Home Assistant methods of the rpcd plugin (haState, haCommand, getMqtt, setMqtt, testMqtt,
-- mqttAction), on a pretend 6.12 system: "uci" is a small in-memory store behind io.popen, files and commands are
-- recorded. Run from the repository root: lua5.1 tests/test_rpcd_mqtt.lua
package.path = "tests/integration/stubs/?.lua;" .. package.path

local store, ran, files, removed = {}, {}, {}, {}

local function unq(v)
	v = v:gsub("^%s+", ""):gsub("%s+$", "")
	local q = v:match("^'(.*)'$")
	if q then return (q:gsub("'\\''", "'")) end
	return v
end

-- Enough of uci for the plugin: get, set, delete, add_list, commit; joined by && or ||
local function fake_uci(cmd)
	local out = ""
	for part in (cmd .. "&&"):gmatch("(.-)%s*[&|][&|]%s*") do
		local verb, rest = part:match("uci%s+%-?q?%s*(%l+[_%l]*)%s+(.+)$")
		if verb == "get" then
			local key = unq((rest:gsub("%s*%d?>.*$", "")))
			local v = store[key]
			if type(v) == "table" then v = table.concat(v, " ") end
			out = v and (v .. "\n") or ""
		elseif verb == "set" then
			local k, v = rest:match("^([^=]+)=(.*)$")
			if k then store[unq(k)] = unq(v) end
		elseif verb == "delete" then
			store[unq((rest:gsub("%s.*$", "")))] = nil
		elseif verb == "add_list" then
			local k, v = rest:match("^([^=]+)=(.*)$")
			local l = type(store[unq(k)]) == "table" and store[unq(k)] or {}
			l[#l + 1] = unq(v)
			store[unq(k)] = l
		end
	end
	return out
end

local popen_answer = {}
io.popen = function(cmd)
	ran[#ran + 1] = cmd
	local out
	if cmd:find("i29-mqttd -T", 1, true) then
		out = popen_answer.test or '{"ok":true,"ms":3}'
	elseif cmd:find("pidof i29-mqttd", 1, true) then
		out = popen_answer.pid or ""
	else
		out = fake_uci(cmd)
	end
	return { read = function() return out end, close = function() return true end }
end
local executed = {}
os.execute = function(cmd) executed[#executed + 1] = cmd; return 0 end
local real_getenv = os.getenv
os.getenv = function(k) if k == "I29_PLATFORM" then return real_getenv("I29_TEST_PLATFORM") or "owrt" end return real_getenv(k) end

package.preload["nixio.fs"] = function()
	return {
		readfile = function(p) return files[p] end,
		stat = function(p) return files[p] and { type = "reg" } or nil end,
		lstat = function() return nil end,
		access = function(p) return files[p] ~= nil or p == "/usr/sbin/i29-mqttd" or p == "/usr/sbin/i29-cfgbackup" end,
		dir = function() return nil end,
		chmod = function() return true end,
		remove = function(p) removed[#removed + 1] = p; files[p] = nil; return true end,
		statvfs = function() return nil end,
		mkdir = function() return true end
	}
end
package.preload["luci.jsonc"] = function()
	-- Tiny encoder/decoder, enough for these answers
	local function enc(v)
		local t = type(v)
		if t == "table" then
			if #v > 0 or next(v) == nil then
				local o = {}
				for _, x in ipairs(v) do o[#o + 1] = enc(x) end
				return "[" .. table.concat(o, ",") .. "]"
			end
			local o = {}
			for k, x in pairs(v) do o[#o + 1] = string.format("%q:%s", tostring(k), enc(x)) end
			return "{" .. table.concat(o, ",") .. "}"
		elseif t == "string" then return string.format("%q", v)
		else return tostring(v) end
	end
	local function parse(s)
		if type(s) ~= "string" or not s:match("^%s*{") then return nil end
		local lua = s:gsub('"([%w_]+)":', '["%1"]='):gsub("%[", "{"):gsub("%]", "}"):gsub("{\"", "[\""):gsub("\"}=", "\"]=")
		local f = loadstring("return " .. lua)
		return f and f() or nil
	end
	return { parse = parse, stringify = enc }
end

arg = { "--export-test" }
local io_open = io.open
io.open = function(p, mode)
	if p:match("^/tmp/") or p:match("^/etc/") then
		return {
			write = function(_, v) files[p] = v; return true end,
			close = function() return true end,
			read = function() return files[p] end
		}
	end
	return io_open(p, mode)
end
os.rename = function(a, b) files[b] = files[a]; files[a] = nil; return true end
local mod = assert(dofile("luci-app-i29-pro/usr/libexec/rpcd/i29pro"))
local M = mod.methods

local function has(list, pat)
	for _, c in ipairs(list) do if c:find(pat, 1, true) then return c end end
	return nil
end
local fails = 0
local function check(cond, what)
	if cond then print("  ok   " .. what) else print("  FAIL " .. what); fails = fails + 1 end
end

-- A 6.12 system with a guest network on 2.4 GHz only
store["wireless.radio0_1.ssid"] = "Guests"
store["wireless.radio0_1.disabled"] = "1"
files["/sys/class/leds/green_led/brightness"] = "1"
files["/sys/class/leds/green_led/trigger"] = "none [default-on] timer"

print("=== haState")
local st = M.haState.call()
check(st.ok and st.led == true and st.guest_wifi == false and st.radio_24 and st.radio_5, "LED on, guest off, radios on")

print("=== setMqtt / getMqtt")
local r = M.setMqtt.call({ enabled = true, host = "ha.lan;reboot", port = 1883, username = "i29", name = "Tenda i29" })
check(r.ok == false and r.error == "Invalid broker address", "broker address checked")
r = M.setMqtt.call({ enabled = true, host = "192.168.1.20", port = 1883, username = "i29 x", name = "Tenda i29" })
check(r.ok == false, "user name without space")
r = M.setMqtt.call({ enabled = true, host = "192.168.1.20", port = 1883, username = "i29", password = "p'w$1",
	name = "Tenda i29", trackers = "allowlist", allow = "AA:BB:CC:00:00:01, aa:bb:cc:00:00:02",
	events = { thermal = false }, commands = { reboot = true, led = false } })
check(r.ok == true, "saved")
check(store["i29mqtt.main.password"] == "p'w$1", "password stored as typed (quotes survive the shell)")
check(store["i29mqtt.events.thermal"] == "0" and store["i29mqtt.commands.reboot"] == "1", "switches stored")
check(type(store["i29mqtt.main.allow"]) == "table" and store["i29mqtt.main.allow"][1] == "aa:bb:cc:00:00:01", "allowlist normalised")
check(has(ran, "chmod 600 /etc/config/i29mqtt") ~= nil, "config file only for root")
check(has(executed, "/etc/init.d/i29-mqttd restart") == nil, "no service restart when the service is not installed")
local g = M.getMqtt.call()
check(g.ok and g.config.has_password == true and g.config.password == nil, "getMqtt never returns the password")
check(g.config.commands.reboot == true and g.config.commands.led == false and g.config.commands.client_block == false,
	"commands: saved values and defaults")
check(g.config.events.thermal == false and g.config.events.client_join == true, "events")
r = M.setMqtt.call({ enabled = true, host = "192.168.1.20", port = 1883, username = "i29", name = "Tenda i29" })
check(store["i29mqtt.main.password"] == "p'w$1", "empty password field keeps the saved one")
r = M.setMqtt.call({ enabled = true, host = "192.168.1.20", port = 1883, username = "i29", name = "Tenda i29", clear_password = true })
check(store["i29mqtt.main.password"] == nil, "password can be cleared")
check(g.config.health.enabled == false and g.config.health.weak_rssi == -80 and g.config.health.reconnect_limit == 6,
	"Wi-Fi health: off by default, -80 dBm, 6 reconnections")
r = M.setMqtt.call({ enabled = true, host = "192.168.1.20", port = 1883, username = "i29", name = "Tenda i29",
	health = { enabled = true, weak_rssi = -120, reconnect_limit = "4; reboot" } })
check(r.ok and store["i29mqtt.health.enabled"] == "1" and store["i29mqtt.health.weak_rssi"] == "-95" and
	store["i29mqtt.health.reconnect_limit"] == "6", "Wi-Fi health saved, values held in range")
g = M.getMqtt.call()
check(g.config.health.enabled == true and g.config.health.weak_rssi == -95, "Wi-Fi health read back")
r = M.setMqtt.call({ enabled = true, host = "192.168.1.20", port = 1883, username = "i29", name = "Tenda i29" })
check(store["i29mqtt.health.enabled"] == "1", "a form without the health part leaves it as it was")
store["i29mqtt.commands.reboot"] = "1"
store["i29mqtt.commands.led"] = "0"

print("=== haCommand")
r = M.haCommand.call({ cmd = "led", on = true })
check(r.ok == false and r.error == "disabled", "LED command switched off in /pro/ is refused here too")
r = M.haCommand.call({ cmd = "rm -rf", on = true })
check(r.ok == false and r.error == "unknown command", "unknown command")
r = M.haCommand.call({ cmd = "guest_wifi", on = true })
check(r.ok == true and has(ran, "uci set wireless.radio0_1.disabled=0") and not has(ran, "radio1_1.disabled"),
	"guest on: only the configured guest network")
store["wireless.radio1.disabled"] = "1"
r = M.haCommand.call({ cmd = "radio_24", on = false })
check(r.ok == false and r.error == "last radio", "never the last radio off")
store["wireless.radio1.disabled"] = nil
r = M.haCommand.call({ cmd = "radio_24", on = false })
check(r.ok == true and has(ran, "uci set wireless.radio0.disabled=1"), "2.4 GHz off")
check(has(executed, "/sbin/wifi reload") ~= nil, "Wi-Fi reloaded")
r = M.haCommand.call({ cmd = "client_block", on = true, mac = "aa:bb:cc:00:00:01" })
check(r.ok == false and r.error == "disabled", "block off by default")
r = M.haCommand.call({ cmd = "reboot", on = false })
check(r.ok == true and has(executed, "reboot") ~= nil, "reboot when switched on")
r = M.haCommand.call({ cmd = "config_backup", on = false })
check(r.ok == true and has(executed, "i29-cfgbackup save") ~= nil, "backup to the cfgbackup partition")

print("=== factoryReset")
executed = {}
r = M.factoryReset.call({ confirm = "yes" })
check(r.ok == false and #executed == 0, "without the confirmation: nothing")
r = M.factoryReset.call({ confirm = "RESET_FACTORY" })
local function at(what) for i, c in ipairs(executed) do if c:find(what, 1, true) then return i end end return 0 end
check(r.ok == true and r.copy_kept == nil and at("i29-cfgbackup forget") == 1 and at("firstboot -y") == 2,
	"the copy of the settings outside /overlay goes first")
check(executed[2]:find("then i29-factory-reset yes; else firstboot -y && reboot; fi", 1, true) ~= nil, "deleted files do not stay in the flash")
local answer = os.execute
os.execute = function(cmd) executed[#executed + 1] = cmd; return cmd:find("cfgbackup", 1, true) and 256 or 0 end
executed = {}
r = M.factoryReset.call({ confirm = "RESET_FACTORY" })
check(r.ok == true and r.copy_kept == true and at("firstboot -y") == 2, "a copy that cannot be erased is said, and the reset goes on")
os.execute = answer

print("=== setSettingsCopy: the settings that could not be put back after an installation")
executed = {}
r = M.setSettingsCopy.call({ action = "keep; reboot" })
check(r.ok == false and #executed == 0, "only its two answers")
r = M.setSettingsCopy.call({ action = "retry" })
check(r.ok == true and r.reboot == true and at("i29-cfgbackup retry") == 1, "retry: put back once more, then a restart is asked for")
r = M.setSettingsCopy.call({ action = "keep" })
check(r.ok == true and r.reboot == nil and at("i29-cfgbackup keep") == 2, "keep: no restart")
os.execute = function() return 256 end
r = M.setSettingsCopy.call({ action = "retry" })
check(r.ok == false, "a copy that still cannot be put back is said")
os.execute = answer
files["/tmp/i29_restore.alert"] = "Settings not put back after the installation\n"
-- Tenda's system has no copy of the settings outside /overlay, so nothing to say about it
local stock = os.getenv("I29_PLATFORM") == "stock"
check((has(M.getHealth.call().alerts, "Settings not put back after the installation") ~= nil) == not stock,
	stock and "never on Tenda's system" or "among the health alerts while the copy waits")
files["/tmp/i29_restore.alert"] = nil
check(has(M.getHealth.call().alerts, "Settings not put back") == nil, "and not after")

local audit = files["/etc/i29pro_audit.log"] or ""
check(audit:find("haCommand", 1, true) and audit:find("from Home Assistant", 1, true), "commands in the audit log")
check(not audit:find("p'w", 1, true), "no password in the audit log")

print("=== testMqtt")
r = M.testMqtt.call({ host = "192.168.1.20", port = 1883, username = "i29", password = "s3cret" })
local tcmd = has(ran, "i29-mqttd -T")
check(r.ok == true and r.ms == 3, "answer of i29-mqttd -T")
check(tcmd and not tcmd:find("s3cret", 1, true) and tcmd:find("I29_MQTT_PASS_FILE=", 1, true), "password not on the command line")
check(has(removed, "/tmp/i29-mqtt-test-") ~= nil, "password file removed")
r = M.testMqtt.call({ host = "$(id)", port = 1883 })
check(r.ok == false, "host checked")

print("=== mqttAction")
popen_answer.pid = "1234\n"
r = M.mqttAction.call({ action = "remove" })
check(r.ok and has(executed, "kill -USR1 1234") and store["i29mqtt.main.enabled"] == "0", "remove: switched off, daemon told")
r = M.mqttAction.call({ action = "republish" })
check(r.ok and has(executed, "kill -USR2 1234"), "republish")
popen_answer.pid = ""
r = M.mqttAction.call({ action = "republish" })
check(r.ok == false, "republish needs the daemon")

print(fails == 0 and "rpcd MQTT methods: all passed" or ("rpcd MQTT methods: " .. fails .. " FAILED"))
os.exit(fails == 0 and 0 or 1)
