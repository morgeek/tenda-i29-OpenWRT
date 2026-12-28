-- Integration test: drive the real rpcd plugin through `call` with stdin JSON.
local PLUGIN = "/src/luci-app-i29-pro/usr/libexec/rpcd/i29pro"
local cjson = require "cjson"
local SID  = "0123456789abcdef0123456789abcdef"
local SID2 = "fedcba9876543210fedcba9876543210"
local SEC  = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"

local function call(method, input)
	local tmp = os.tmpname()
	local f = io.open(tmp, "w"); f:write(cjson.encode(input or {})); f:close()
	local h = io.popen("lua5.1 " .. PLUGIN .. " call " .. method .. " < " .. tmp)
	local out = h:read("*a"); h:close(); os.remove(tmp)
	local ok, res = pcall(cjson.decode, out)
	assert(ok, "bad JSON from " .. method .. ": " .. out)
	return res
end

arg = { "--export-test" }
local mod = dofile(PLUGIN)
local function code_at(offset)
	return mod.totp_code_for_step(mod.base32_decode(SEC), math.floor(os.time() / 30) + (offset or 0))
end
local function reset_tmp()
	os.execute("rm -rf /tmp/i29_totp_ok /tmp/i29_totp_fail /tmp/i29_totp_fail.d /tmp/i29_totp_last_step /tmp/i29_totp_pending")
end
local function gated(r) return r.error == "TOTP_REQUIRED" end

os.remove("/etc/i29pro_totp.secret"); reset_tmp()

-- 2FA disabled: no gate.
assert(not gated(call("setLed", { ubus_rpc_session = SID, mode = "bogus" })), "gate active while 2FA disabled")

-- Enable 2FA out of band (as a previous enrollment would have).
local f = io.open("/etc/i29pro_totp.secret", "w"); f:write(SEC .. "\n"); f:close()

-- Unverified HTTP session is blocked; local ubus caller (no sid) is not.
assert(gated(call("setLed", { ubus_rpc_session = SID, mode = "bogus" })), "unverified session not gated")
assert(gated(call("restoreBackup", { ubus_rpc_session = SID })), "restoreBackup not gated")
assert(not gated(call("setLed", { mode = "bogus" })), "local caller gated")
assert(call("getTotpStatus", { ubus_rpc_session = SID }).enabled == true)

-- Re-enrollment while enabled needs the current code (the takeover path).
local r = call("manageTotp", { ubus_rpc_session = SID, action = "setup" })
assert(r.ok == false and r.secret == nil, "setup without current code leaked a new secret")

-- Brute force: wrong codes lock out, even a correct code is then refused.
reset_tmp()
local wrong = (code_at(0) == "000000") and "111111" or "000000"
for i = 1, 5 do
	r = call("manageTotp", { ubus_rpc_session = SID, action = "verify", code = wrong })
	assert(r.verified == false, "wrong code verified at try " .. i)
end
r = call("manageTotp", { ubus_rpc_session = SID, action = "verify", code = code_at(0) })
assert(r.verified == false and r.error:find("Too many"), "lockout not enforced: " .. tostring(r.error))
-- The lockout is per session: another session (the real admin) is not locked out by those 5
r = call("manageTotp", { ubus_rpc_session = SID2, action = "verify", code = wrong })
assert(r.verified == false and r.error:find("Invalid"), "other session wrongly locked: " .. tostring(r.error))
-- ...but a brute force spread over many sessions hits the global cap (20 / 5 min)
for i = 1, 20 do
	call("manageTotp", { ubus_rpc_session = string.format("%032x", 1000 + i), action = "verify", code = wrong })
end
r = call("manageTotp", { ubus_rpc_session = string.format("%032x", 9999), action = "verify", code = code_at(0) })
assert(r.verified == false and r.error:find("Too many"), "global cap not enforced: " .. tostring(r.error))
-- Per-session counters are bounded: expired ones are pruned on the next failure
local function count_fail_files()
	local n, p = 0, io.popen("ls /tmp/i29_totp_fail.d 2>/dev/null")
	for _ in p:lines() do n = n + 1 end
	p:close()
	return n
end
assert(count_fail_files() >= 15, "per-session counters not stored in /tmp/i29_totp_fail.d")
os.remove("/tmp/i29_totp_fail")  -- lift the global cap so the next failure is recorded
for name in io.popen("ls /tmp/i29_totp_fail.d"):lines() do
	local f = io.open("/tmp/i29_totp_fail.d/" .. name, "w"); f:write("5 1\n"); f:close()  -- expired record
end
call("manageTotp", { ubus_rpc_session = string.format("%032x", 7777), action = "verify", code = wrong })
assert(count_fail_files() == 1, "expired per-session counters not pruned: " .. count_fail_files())

-- After lockout expiry: correct code verifies this session only.
reset_tmp()
local used = code_at(0)
r = call("manageTotp", { ubus_rpc_session = SID, action = "verify", code = used })
assert(r.verified == true, "valid code rejected: " .. tostring(r.error))
assert(not gated(call("setLed", { ubus_rpc_session = SID, mode = "bogus" })), "verified session still gated")
assert(gated(call("setLed", { ubus_rpc_session = SID2, mode = "bogus" })), "other session inherited 2FA grant")

-- Replay of the same code is refused. The code itself, not code_at(0) again: a new 30 s step may have begun since.
r = call("manageTotp", { ubus_rpc_session = SID2, action = "verify", code = used })
assert(r.verified == false and r.error:find("already used"), "replay accepted: " .. tostring(r.error))

-- Forged sid values cannot escape the marker dir.
r = call("setLed", { ubus_rpc_session = "../i29_totp_ok/" .. SID, mode = "bogus" })
assert(gated(r), "path-like sid bypassed the gate")

-- Disable needs a fresh code and revokes all grants.
r = call("manageTotp", { ubus_rpc_session = SID, action = "disable", code = code_at(1) })
assert(r.ok == true, "disable with next-step code failed: " .. tostring(r.error))
assert(io.open("/etc/i29pro_totp.secret") == nil, "secret not removed")
assert(io.open("/tmp/i29_totp_ok/" .. SID) == nil, "session grant not revoked")

-- A damaged secret file is not "2FA off": empty, cut short, no base32, or 16 characters of which too few are base32.
for _, damaged in ipairs({ "", "\n", "GEZDGNBV\n", string.rep("0189", 10) .. "\n", "GEZDGNBV00000000\n" }) do
	reset_tmp()
	f = io.open("/etc/i29pro_totp.secret", "w"); f:write(damaged); f:close()
	os.remove("/tmp/i29_audit_2fa_deny") -- refusals are written once a minute
	local what = string.format("%q: ", damaged)
	assert(gated(call("setLed", { ubus_rpc_session = SID, mode = "bogus" })), what .. "a session with the password only passes")
	r = call("getTotpStatus", { ubus_rpc_session = SID })
	assert(r.enabled == true and r.broken == true, what .. "status does not say it")
	for _, act in ipairs({ "verify", "setup", "enable", "disable" }) do
		r = call("manageTotp", { ubus_rpc_session = SID, action = act, code = code_at(0) })
		assert(r.ok == false and r.broken == true and not r.verified and not r.secret, what .. act .. " accepted")
		assert(r.error:find("rm /etc/i29pro_totp.secret", 1, true), what .. "the repair is not said")
	end
	assert(io.open("/etc/i29pro_totp.secret"):read("*a") == damaged, what .. "file changed")
	assert(not gated(call("setLed", { mode = "bogus" })), what .. "a root shell is refused")
end
os.remove("/etc/i29pro_totp.secret") -- the repair
r = call("getTotpStatus", { ubus_rpc_session = SID })
assert(r.enabled == false and r.broken == nil and not gated(call("setLed", { ubus_rpc_session = SID, mode = "bogus" })), "repaired: 2FA is off")

-- Audit trail: blocked password-only attempt and failed 2FA codes are recorded
local af = io.open("/etc/i29pro_audit.log"); local audit = af and af:read("*a") or ""; if af then af:close() end
assert(audit:find("BLOCKED: session without 2FA verification", 1, true), "2FA denial not audited")
assert(audit:find("BLOCKED: the 2FA key is damaged", 1, true), "damaged key not audited")
assert(audit:find('"action":"manageTotp","detail":"FAILED: Invalid 6-digit TOTP code"', 1, true)
	or audit:find("FAILED: Invalid 6-digit TOTP code", 1, true), "failed 2FA code not audited")
assert(not audit:find(SEC, 1, true), "TOTP secret leaked into the audit log")

print("TOTP integration test PASSED (gate, lockout, replay, rotation guard, revoke, damaged key, audit).")
