-- Pure backup-restore path allowlist and file-permission policy extracted from
-- usr/libexec/rpcd/i29pro to reduce monolith size and free Lua 5.1 locals.
local M = {}

M.ALLOW_RESTORE_PREFIX = {
	"etc/config/", "etc/dropbear/", "etc/firewall.user",
	"etc/rc.local", "etc/sysctl.d/", "etc/crontabs/root",
	"etc/rc.button/reset", "etc/hotplug.d/net/", "etc/i29pro_",
	"etc/hostapd.psk.", "etc/i29acme/", "etc/uhttpd.crt", "etc/uhttpd.key"
}

M.RESTORE_SECRET_REL = {
	["etc/dropbear/authorized_keys"] = true, ["etc/i29pro_metrics.token"] = true,
	["etc/i29pro_webhook.url"] = true, ["etc/i29pro_totp.secret"] = true,
	["etc/i29pro_fleet.json"] = true, ["etc/uhttpd.key"] = true,
	["etc/config/i29mqtt"] = true -- password of the broker
}

-- File mode (nixio decimal-octal notation) for a restored file: secrets are always
-- 0600; otherwise keep the mode of the file being replaced (e.g. executable hooks),
-- defaulting to 0755 for hook scripts and 0644 for everything else.
function M.restore_file_mode(rel, cur_modedec)
	if M.RESTORE_SECRET_REL[rel] or rel:sub(1, 16) == "etc/hostapd.psk." or rel:sub(1, 12) == "etc/i29acme/"
		or rel:sub(1, 13) == "etc/dropbear/" or rel:sub(1, 17) == "etc/i29pro_modes/" then -- the last one: the password of a provider
		return 600
	end
	local cur = tonumber(cur_modedec)
	if cur and cur >= 400 and cur <= 777 then return cur end
	if rel:sub(1, 14) == "etc/rc.button/" or rel:sub(1, 14) == "etc/hotplug.d/" or rel == "etc/rc.local" then
		return 755
	end
	return 644
end

function M.restore_allowed_rel(p, safe_name_fn)
	if safe_name_fn and not safe_name_fn(p) then return false end
	for _, ap in ipairs(M.ALLOW_RESTORE_PREFIX) do
		if p:sub(1, #ap) == ap then return true end
	end
	return false
end

return M
