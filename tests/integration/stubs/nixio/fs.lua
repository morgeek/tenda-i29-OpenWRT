-- Minimal nixio.fs stub backed by the real filesystem (container only).
local M = {}
local function q(p) return "'" .. tostring(p):gsub("'", "'\\''") .. "'" end
function M.readfile(p)
	local f = io.open(p, "rb"); if not f then return nil end
	local s = f:read("*a"); f:close(); return s
end
function M.lstat(p)
	if os.execute("test -L " .. q(p)) == 0 then return { type = "lnk" } end
	if os.execute("test -d " .. q(p)) == 0 then return { type = "dir" } end
	if os.execute("test -f " .. q(p)) == 0 then return { type = "reg" } end
	if os.execute("test -e " .. q(p)) == 0 then return { type = "other" } end
	return nil
end
function M.stat(p) return os.execute("test -e " .. q(p)) == 0 and M.lstat(p) or nil end
function M.mkdir(p) return os.execute("mkdir -p " .. q(p)) == 0 end
function M.mkdirr(p) return M.mkdir(p) end
function M.chmod() return true end
function M.remove(p) return os.remove(p) end
function M.statvfs() return nil end
function M.access(p) return os.execute("test -e " .. q(p)) == 0 or nil end
function M.realpath(p)
	if os.execute("test -e " .. q(p)) ~= 0 then return nil end
	local h = io.popen("readlink -f " .. q(p)); local r = h:read("*l"); h:close()
	return r
end
function M.dir(p)
	if os.execute("test -d " .. q(p)) ~= 0 then return nil end
	local h = io.popen("ls -A " .. q(p)); local names = {}
	for l in h:lines() do names[#names + 1] = l end
	h:close()
	local i = 0
	return function() i = i + 1; return names[i] end
end
return M
