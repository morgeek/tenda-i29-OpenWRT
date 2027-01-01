-- Pure validation and secret-redaction helpers shared by rpcd/i29pro.
-- Zero side effects (no ubus, no uci, no filesystem access).
local M = {}

function M.valid_ipv4(ip)
	local a, b, c, d = tostring(ip or ""):match("^(%d+)%.(%d+)%.(%d+)%.(%d+)$")
	a, b, c, d = tonumber(a), tonumber(b), tonumber(c), tonumber(d)
	if not a or a > 255 or b > 255 or c > 255 or d > 255 then return nil end
	if ("%d.%d.%d.%d"):format(a, b, c, d) ~= tostring(ip) then return nil end -- 010.1.1.1 is 8.1.1.1 for some programs
	return a, b, c, d
end

function M.valid_host_ipv4(ip)
	local a, b, c, d = M.valid_ipv4(ip)
	if not a or a == 0 or a == 127 or (a == 255 and b == 255 and c == 255 and d == 255) then return false end
	return true
end

-- Length of a network mask (24 for 255.255.255.0), or nil for one with holes, such as 255.0.255.0
function M.mask_len(mask)
	local a, b, c, d = M.valid_ipv4(mask)
	if not a then return nil end
	local v, n = ((a * 256 + b) * 256 + c) * 256 + d, 0
	while v >= 2147483648 do v, n = v * 2 - 4294967296, n + 1 end
	return v == 0 and n or nil
end

-- A home network has room for the i29 and another device: /8 to /30
function M.lan_mask_ok(mask)
	local n = M.mask_len(mask)
	return n ~= nil and n >= 8 and n <= 30
end

function M.valid_mac(s)
	return tostring(s or ""):match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") ~= nil
end

function M.valid_ipv6(s)
	local a = tostring(s or ""):gsub("^%s+", ""):gsub("%s+$", "")
	if a == "" or #a > 45 or not a:match("^[0-9a-fA-F:]+$") then return false end
	if a == "::" or a:find(":::", 1, true) or a:lower():sub(1, 2) == "ff" then return false end
	local dc_pos = a:find("::", 1, true)
	if dc_pos then
		if a:find("::", dc_pos + 2, true) then return false end
		local left = a:sub(1, dc_pos - 1)
		local right = a:sub(dc_pos + 2)
		local cnt = 0
		if left ~= "" then
			for seg in (left .. ":"):gmatch("([^:]*):") do
				if #seg < 1 or #seg > 4 then return false end
				cnt = cnt + 1
			end
		end
		if right ~= "" then
			for seg in (right .. ":"):gmatch("([^:]*):") do
				if #seg < 1 or #seg > 4 then return false end
				cnt = cnt + 1
			end
		end
		return cnt >= 1 and cnt <= 7
	end
	local cnt = 0
	for seg in (a .. ":"):gmatch("([^:]*):") do
		if #seg < 1 or #seg > 4 then return false end
		cnt = cnt + 1
	end
	return cnt == 8
end

function M.valid_ipv6_cidr(s)
	local addr, pfx = tostring(s or ""):gsub("^%s+", ""):gsub("%s+$", ""):match("^(.+)/(%d+)$")
	if not addr or not pfx or addr:find("%s") then return false end
	local n = tonumber(pfx)
	if not n or n < 1 or n > 128 then return false end
	return M.valid_ipv6(addr)
end

function M.valid_ubus_sid(sid)
	return type(sid) == "string" and #sid == 32 and sid:match("^%x+$") ~= nil
end

function M.valid_txlimit(v)
	local n = tonumber(v)
	return n ~= nil and math.floor(n) == n and (n == 0 or (n >= 8 and n <= 30))
end

function M.valid_cpu_profile(p)
	return p == "performance" or p == "balanced" or p == "eco"
end

function M.redact_cfg_line(l)
	local opt = l:match("^%s*option%s+([%w_]+)%s+")
	if opt then
		local lo = opt:lower()
		if lo == "key" or lo == "password" or lo == "secret" or lo == "token" or lo == "community"
			or lo:match("_key$") or lo:match("_password$") or lo:match("_secret$") or lo:match("_token$")
			or lo:find("passphrase", 1, true) then
			return (l:gsub("^([%s]*option%s+[%w_]+%s+).*$", "%1'***REDACTED***'"))
		end
	end
	return l
end

-- Archive member names are later used as filesystem paths: only plain portable
-- characters are accepted (no quotes, spaces, ';', '$', backslashes or control chars).
function M.restore_safe_name(p)
	return type(p) == "string" and p:match("^[%w%._%-/]+$") ~= nil
		and p:sub(1, 1) ~= "/" and not p:find("..", 1, true) and not p:find("//", 1, true)
end

-- Webhook URLs often carry a secret in the path/query: only expose scheme + host.
function M.redact_url(u)
	u = tostring(u or "")
	if u == "" then return "" end
	local base = u:match("^(https?://[^/?#]+)")
	return base and (base .. "/...") or "configured"
end

-- Redact legacy command text before it reaches any admin-facing audit or diagnostic output.
function M.redact_cmdline(cmd)
	return (tostring(cmd or ""):gsub("([Bb]earer%s+)[^%s'\"]+", "%1***"))
end

return M
