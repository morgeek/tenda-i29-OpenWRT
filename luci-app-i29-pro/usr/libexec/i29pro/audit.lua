-- Audit policy tables and safe (redacted) audit log summaries extracted from
-- usr/libexec/rpcd/i29pro to reduce monolith size.
local M = {}

-- Methods that change something: written in the audit log
M.AUD = {
	setPrimarySsid=1, setRadioConfig=1, csaSwitchChannel=1, steerStation=1,
	setTxPowerLimit=1, setCpuProfile=1, setMaxClients=1, manageDhcpLease=1,
	managePausedMacs=1, manageTotp=1, manageFleetPeers=1, manageNdr=1, manageNeighbors=1, saveConfigBaseline=1, setQvlanConfig=1,
	setLanConfig=1, setIpv6Config=1, setDeviceMode=1, manageMultiPsk=1,
	setAcmeConfig=1, manageSshKey=1, setRootPassword=1, setHttpsRedirect=1,
	setMacFilter=1, setBandSteering=1, configureGuestSsid=1, setSsidEnabled=1, uploadTlsCert=1, restoreBackup=1,
	serviceAction=1, setSystemSettings=1, setButtonAction=1, setWifiSchedule=1, setLedSchedule=1,
	manageKnownMacs=1, setLanDns=1, setWifiTuning=1, setWebhookUrl=1, setMetricsToken=1,
	saveCrontab=1, rebootSystem=1, createBackup=1, startIperf3=1,
	setNasBackup=1, setMqtt=1, mqttAction=1,
	setDhcpPool=1, managePortForward=1, setWanMacClone=1, setLanPortSpeed=1,
	factoryReset=1, setQosConfig=1, checkFirmwareImage=1, applyFirmwareUpgrade=1,
	setUplinkWatchdog=1, setWebTimeout=1, setRadiusSsid=1,
	setLoadBalance=1, setSnmpConfig=1, setStaBridge=1, setSettingsCopy=1, setSystemTime=1
}

-- Of these, the ones that write no setting, or that last: they do not wait for the others (O.change_lock)
M.NO_LOCK = {
	steerStation=1, manageTotp=1, serviceAction=1, rebootSystem=1, startIperf3=1, mqttAction=1,
	checkFirmwareImage=1, applyFirmwareUpgrade=1, factoryReset=1, createBackup=1, saveConfigBaseline=1,
	setSystemTime=1
}

M.READ_ACTIONS = { list=1, status=1, get=1 }

-- The journal is in memory, and its copy in the flash outlives a power cut. A change is copied at once. What a program can
-- send again and again (a command of Home Assistant, a request that is refused) waits for the next copy, one hour at the most
-- between two: each copy writes the whole file, and the flash takes only so many (S18)
M.LOG, M.COPY = "/tmp/i29pro_audit.log", "/etc/i29pro_audit.log"
M.COPY_S = 3600

function M.read_log(fs)
	return fs.readfile(M.LOG) or fs.readfile(M.COPY) or ""
end

function M.write_log(ctx, action, detail, often)
	local lines = {}
	for line in M.read_log(ctx.fs):gmatch("[^\r\n]+") do lines[#lines + 1] = line end
	local now = os.time()
	local enc = ctx.json.stringify({ ts = now, action = tostring(action), detail = tostring(detail or "") })
	if enc then lines[#lines + 1] = enc end
	while #lines > 100 do table.remove(lines, 1) end
	local text = table.concat(lines, "\n") .. "\n"
	ctx.writefile_atomic(M.LOG, text, 600)
	local copy = often and ctx.fs.stat(M.COPY)
	local age = copy and now - (copy.mtime or 0)
	if age and age >= 0 and age < M.COPY_S then return end
	ctx.writefile_atomic(M.COPY, text, 600)
end

function M.safe_audit_summary(method, args, res, redact_url)
	if method == "setPrimarySsid" then return string.format("band=%s ssid=%s", tostring(args.band or ""), tostring(args.ssid or ""))
	elseif method == "setRadioConfig" then return string.format("band=%s ch=%s ht=%s tx=%s", tostring(args.band or ""), tostring(args.channel or ""), tostring(args.htmode or ""), tostring(args.txpower or ""))
	elseif method == "setTxPowerLimit" then return string.format("24g=%s 5g=%s", tostring(args.tx24 or ""), tostring(args.tx5 or ""))
	elseif method == "setMaxClients" then return "max_clients=" .. tostring(args.max_clients or "")
	elseif method == "setCpuProfile" then return "profile=" .. tostring(args.profile or "")
	elseif method == "csaSwitchChannel" then return string.format("band=%s freq=%s bw=%s", tostring(args.band or ""), tostring(res.freq or ""), tostring(res.bw_mhz or ""))
	elseif method == "steerStation" then return string.format("%s -> ch %s", tostring(args.mac or ""), tostring(res.target_channel or ""))
	elseif method == "managePausedMacs" then return string.format("%s %s", tostring(args.action or ""), tostring(args.mac or "all"))
	elseif method == "manageTotp" then return string.format("action=%s", tostring(args.action or ""))
	elseif method == "manageFleetPeers" then return string.format("%s %s", tostring(args.action or ""), tostring(args.host or args.id or ""))
	elseif method == "manageNdr" then return string.format("%s %s", tostring(args.action or ""), tostring(args.ip or ""))
	elseif method == "manageNeighbors" then return string.format("%s %s %s", tostring(args.action or ""), tostring(args.ifname or ""), tostring(args.bssid or ""))
	elseif method == "manageSshKey" then return string.format("action=%s", tostring(args.action or ""))
	elseif method == "setRootPassword" then return "password updated"
	elseif method == "setHttpsRedirect" then return "redirect_https=" .. tostring(args.enabled == true)
	elseif method == "setDeviceMode" then return "mode=" .. tostring(args.mode or "")
	elseif method == "setLanConfig" then return string.format("proto=%s ip=%s", tostring(args.proto or ""), tostring(args.ipaddr or ""))
	elseif method == "setIpv6Config" then return "mode=" .. tostring(args.mode or "")
	elseif method == "setQvlanConfig" then return "enable=" .. tostring(args.enabled == true) .. " list=" .. tostring(args.vlanlist or "")
	elseif method == "manageMultiPsk" then return string.format("%s %s %s", tostring(args.action or ""), tostring(args.section or ""), tostring(args.label or ""))
	elseif method == "setAcmeConfig" then return string.format("en=%s dom=%s", tostring(args.enabled == true), tostring(args.domain or ""))
	elseif method == "setMacFilter" then return string.format("%s mode=%s", tostring(args.section or ""), tostring(args.mode or ""))
	elseif method == "setQosConfig" then
		return string.format("%s kb/s: down=%s up=%s each device: down=%s up=%s", tostring(args.section or ""), tostring(args.down_kbps or 0),
			tostring(args.up_kbps or 0), tostring(args.dev_down_kbps or 0), tostring(args.dev_up_kbps or 0))
	elseif method == "setBandSteering" then return "enable=" .. tostring(args.enable == true)
	elseif method == "configureGuestSsid" then return string.format("band=%s network=%d %s", tostring(args.band or ""), (tonumber(args.slot) or 1) + 1, args.remove == true and "removed" or "en=" .. tostring(args.enabled == true))
	elseif method == "setSsidEnabled" then return string.format("section=%s en=%s", tostring(args.section or ""), tostring(args.enabled == true))
	elseif method == "uploadTlsCert" then return "custom cert installed"
	elseif method == "restoreBackup" then return "archive restored"
	elseif method == "setSettingsCopy" then return "action=" .. tostring(args.action or "")
	elseif method == "serviceAction" then return string.format("%s %s", tostring(args.action or ""), tostring(args.name or ""))
	elseif method == "setSystemSettings" then return string.format("hostname=%s tz=%s", tostring(args.hostname or ""), tostring(args.timezone or ""))
	elseif method == "setButtonAction" then return "mode=" .. tostring(args.mode or "")
	elseif method == "setWifiSchedule" or method == "setLedSchedule" then
		return string.format("en=%s off=%s on=%s %s", tostring(args.enabled == true), tostring(args.off_hour or ""), tostring(args.on_hour or ""), tostring(args.target or ""))
	elseif method == "manageKnownMacs" then return string.format("%s %s", tostring(args.action or ""), tostring(args.mac or ""))
	elseif method == "setLanDns" then return "dns=" .. tostring(args.dns or "")
	elseif method == "setWifiTuning" then return string.format("dtim=%s bss_transition=%s", tostring(args.dtim_period or ""), tostring(args.bss_transition == true))
	elseif method == "setWebhookUrl" then return "url=" .. (redact_url and redact_url(args.url) or "")
	elseif method == "setMetricsToken" then return "metrics token updated"
	elseif method == "saveCrontab" then return "crontab updated"
	elseif method == "rebootSystem" then return "reboot requested"
	elseif method == "createBackup" then return "configuration backup exported (contains secrets)"
	elseif method == "setNasBackup" then return "enabled=" .. tostring(args.enabled == true) .. ((res and res.key_tail) and (" key=..." .. tostring(res.key_tail)) or "")
	end
	return "ok"
end

return M
