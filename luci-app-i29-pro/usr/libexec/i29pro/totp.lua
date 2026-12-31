-- Pure Base32, SHA-1, HMAC-SHA1, constant-time compare, and RFC 6238 TOTP helpers
-- extracted from usr/libexec/rpcd/i29pro to reduce monolith size and stay well under
-- Lua 5.1's 200-local limit.
local M = {}

local B32_ALPHA = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"

function M.base32_encode(bytes)
	local out, buf, bits = {}, 0, 0
	for i = 1, #bytes do
		buf = buf * 256 + bytes:byte(i)
		bits = bits + 8
		while bits >= 5 do
			bits = bits - 5
			local idx = math.floor(buf / (2 ^ bits)) % 32 + 1
			out[#out + 1] = B32_ALPHA:sub(idx, idx)
			buf = buf % (2 ^ bits)
		end
	end
	if bits > 0 then
		local idx = (buf * (2 ^ (5 - bits))) % 32 + 1
		out[#out + 1] = B32_ALPHA:sub(idx, idx)
	end
	return table.concat(out)
end

function M.base32_decode(s)
	s = tostring(s or ""):upper():gsub("[^A-Z2-7]", "")
	local out, buf, bits = {}, 0, 0
	for i = 1, #s do
		local idx = B32_ALPHA:find(s:sub(i, i), 1, true)
		if idx then
			buf = buf * 32 + (idx - 1)
			bits = bits + 5
			if bits >= 8 then
				bits = bits - 8
				out[#out + 1] = string.char(math.floor(buf / (2 ^ bits)) % 256)
				buf = buf % (2 ^ bits)
			end
		end
	end
	return table.concat(out)
end

function M.sha1_raw(msg)
	local bit = require("nixio").bit
	local band, bor, bxor = bit.band, bit.bor, bit.bxor
	local function rol(v, n)
		v = v % 4294967296
		local cut = 2 ^ (32 - n)
		return (v % cut) * (2 ^ n) + math.floor(v / cut)
	end
	local mlen = #msg
	msg = msg .. "\128" .. string.rep("\0", (55 - mlen) % 64)
	local blen = mlen * 8
	local hi = math.floor(blen / 4294967296)
	local lo = blen % 4294967296
	local function u32be(v)
		v = v % 4294967296
		return string.char(math.floor(v / 16777216) % 256, math.floor(v / 65536) % 256, math.floor(v / 256) % 256, v % 256)
	end
	msg = msg .. u32be(hi) .. u32be(lo)
	local h0, h1, h2, h3, h4 = 0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0
	local w = {}
	for c = 1, #msg, 64 do
		for i = 0, 15 do
			local o = c + i * 4
			local b1, b2, b3, b4 = msg:byte(o, o + 3)
			w[i] = ((b1 * 256 + b2) * 256 + b3) * 256 + b4
		end
		for i = 16, 79 do
			w[i] = rol(bxor(w[i-3], w[i-8], w[i-14], w[i-16]), 1)
		end
		local a, b, cc, d, e = h0, h1, h2, h3, h4
		for i = 0, 79 do
			local f, k
			if i <= 19 then f = bor(band(b, cc), band(0xffffffff - band(b, 0xffffffff), d)); k = 0x5A827999
			elseif i <= 39 then f = bxor(b, cc, d); k = 0x6ED9EBA1
			elseif i <= 59 then f = bor(band(b, cc), band(b, d), band(cc, d)); k = 0x8F1BBCDC
			else f = bxor(b, cc, d); k = 0xCA62C1D6 end
			local tmp = (rol(a, 5) + band(f, 0xffffffff) + band(e, 0xffffffff) + k + band(w[i], 0xffffffff)) % 4294967296
			e = d; d = cc; cc = rol(b, 30); b = a; a = tmp
		end
		h0 = (h0 + a) % 4294967296; h1 = (h1 + b) % 4294967296
		h2 = (h2 + cc) % 4294967296; h3 = (h3 + d) % 4294967296; h4 = (h4 + e) % 4294967296
	end
	return u32be(h0) .. u32be(h1) .. u32be(h2) .. u32be(h3) .. u32be(h4)
end

function M.hmac_sha1(key, data)
	local bit = require("nixio").bit
	if #key > 64 then key = M.sha1_raw(key) end
	if #key < 64 then key = key .. string.rep("\0", 64 - #key) end
	local ipad, opad = {}, {}
	for i = 1, 64 do
		local kb = key:byte(i)
		ipad[i] = string.char(bit.bxor(kb, 0x36))
		opad[i] = string.char(bit.bxor(kb, 0x5c))
	end
	return M.sha1_raw(table.concat(opad) .. M.sha1_raw(table.concat(ipad) .. data))
end

function M.totp_code_for_step(secret_raw, step)
	local hi = math.floor(step / 4294967296)
	local lo = step % 4294967296
	local ctr = string.char(
		math.floor(hi / 16777216) % 256, math.floor(hi / 65536) % 256, math.floor(hi / 256) % 256, hi % 256,
		math.floor(lo / 16777216) % 256, math.floor(lo / 65536) % 256, math.floor(lo / 256) % 256, lo % 256
	)
	local digest = M.hmac_sha1(secret_raw, ctr)
	local off = (digest:byte(20) % 16) + 1
	local b0, b1, b2, b3 = digest:byte(off, off + 3)
	local bin = (((b0 % 128) * 256 + b1) * 256 + b2) * 256 + b3
	return string.format("%06d", bin % 1000000)
end

-- Constant-time string comparison (avoids timing side-channels on TOTP codes).
function M.const_eq(a, b)
	if type(a) ~= "string" or type(b) ~= "string" or #a ~= #b then return false end
	local diff = 0
	local bit = require("nixio").bit
	for i = 1, #a do
		diff = bit.bor(diff, bit.bxor(a:byte(i), b:byte(i)))
	end
	return diff == 0
end

-- Returns the matching 30 s TOTP step (number) within a +/-1 step window, or nil.
function M.totp_match_step(secret_b32, code, now_ts)
	code = tostring(code or ""):gsub("%s+", "")
	if not code:match("^%d%d%d%d%d%d$") then return nil end
	local raw = M.base32_decode(secret_b32 or "")
	if #raw < 10 then return nil end
	local step = math.floor((now_ts or os.time()) / 30)
	local matched = nil
	for d = -1, 1 do
		if M.const_eq(M.totp_code_for_step(raw, step + d), code) then matched = step + d end
	end
	return matched
end

function M.totp_verify(secret_b32, code, now_ts)
	return M.totp_match_step(secret_b32, code, now_ts) ~= nil
end

M.LOCK_SECS = 300

-- Methods callable by a password-only session while 2FA is enabled. Every other
-- i29pro method (all write/admin methods, including ones added later) requires a
-- session that passed `manageTotp verify`.
M.TOTP_UNGATED = {
	getStatus = true, getFastStatus = true, getHealth = true, getLogs = true,
	getProcesses = true, getDmesg = true, getNetworkOverview = true,
	getFirewallOverview = true, getSystemOverview = true, getHardwareOverview = true,
	getRoamingEvents = true, getStaDetails = true, getRadioAdvanced = true,
	getTotpStatus = true, getAuditLog = true, auditClientsHe = true,
	getConfigDiff = true, manageTotp = true, getMqtt = true
}

-- Pure gate decision. `sid` is the ubus_rpc_session that uhttpd injects into every
-- HTTP-originated call; calls without a sid come from a local root shell/cron.
function M.totp_gate_blocks(method, sid, enabled, session_verified)
	if not enabled then return false end
	if M.TOTP_UNGATED[method] then return false end
	if sid == nil or sid == "" then return false end
	return not session_verified
end

-- Pure throttle decision: returns the effective failure count given the stored
-- "<count> <last_fail_ts>" record (failures older than M.LOCK_SECS are forgotten).
function M.totp_fail_count(raw, now)
	local n, ts = tostring(raw or ""):match("^(%d+)%s+(%d+)")
	n, ts = tonumber(n) or 0, tonumber(ts) or 0
	if math.abs(now - ts) > M.LOCK_SECS then return 0 end -- also when the clock went back: no lock of hours
	return n
end

return M
