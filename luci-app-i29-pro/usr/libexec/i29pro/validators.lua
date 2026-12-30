-- Pure validation and secret-redaction helpers shared by rpcd/i29pro.
-- Zero side effects (no ubus, no uci, no filesystem access).
local M = {}

function M.valid_ipv4(ip)
	local a, b, c, d = tostring(ip or ""):match("^(%d+)%.(%d+)%.(%d+)%.(%d+)$")
	a, b, c, d = tonumber(a), tonumber(b), tonumber(c), tonumber(d)
	if not a or a > 255 or b > 255 or c > 255 or d > 255 then return nil end
	return a, b, c, d
end

function M.valid_host_ipv4(ip)
	local a, b, c, d = M.valid_ipv4(ip)
	if not a or a == 0 or a == 127 or (a == 255 and b == 255 and c == 255 and d == 255) then return false end
	return true
end

function M.valid_mac(s)
	return tostring(s or ""):match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") ~= nil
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
		if lo == "key" or lo == "password" or lo == "secret" or lo == "token"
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
