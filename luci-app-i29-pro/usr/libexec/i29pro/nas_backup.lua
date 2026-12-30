-- Pure NAS backup SSH key validation and authorized_keys manipulation helpers
-- extracted from usr/libexec/rpcd/i29pro to reduce monolith size and free
-- Lua 5.1 top-level locals.
local M = {}

M.EXPORT = "/usr/libexec/i29-cfgexport"
M.TAG = "i29-nas-backup"
M.PUB = "/etc/i29pro_nasbackup.pub"
M.LAST = "/tmp/i29_nasbackup.last"

-- "ssh-ed25519 AAAA... [comment]" -> "ssh-ed25519 AAAA..." (comment dropped), or nil, error
function M.nas_valid_pubkey(k)
	k = tostring(k or ""):gsub("^%s+", ""):gsub("%s+$", "")
	if #k < 20 or #k > 1024 or k:find("[%c]") then return nil, "Invalid SSH public key" end
	local kt, b64 = k:match("^(%S+)%s+([A-Za-z0-9+/]+=*)%f[%s%z]")
	if not kt then return nil, "Invalid SSH public key" end
	if kt ~= "ssh-ed25519" and kt ~= "ecdsa-sha2-nistp256" and kt ~= "ssh-rsa" then
		return nil, "Unsupported key type (expected ssh-ed25519, ecdsa-sha2-nistp256 or ssh-rsa)"
	end
	if #b64 < 60 then return nil, "Invalid SSH public key" end
	return kt .. " " .. b64
end

function M.nas_key_line(pub)
	return 'command="' .. M.EXPORT .. '",restrict ' .. pub .. " " .. M.TAG
end

function M.nas_is_line(line)
	return line:sub(1, 9 + #M.EXPORT) == 'command="' .. M.EXPORT and line:find(M.TAG, 1, true) ~= nil
end

-- authorized_keys text without the NAS line(s); every other line is kept as it is
function M.nas_strip(ak)
	local out = {}
	for line in tostring(ak or ""):gmatch("[^\r\n]+") do
		if not M.nas_is_line(line) then out[#out + 1] = line end
	end
	return (#out > 0) and (table.concat(out, "\n") .. "\n") or ""
end

function M.nas_enabled(ak)
	for line in tostring(ak or ""):gmatch("[^\r\n]+") do
		if M.nas_is_line(line) then return true end
	end
	return false
end

return M
