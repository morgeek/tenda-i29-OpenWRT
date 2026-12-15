-- Minimal nixio stub (pure-Lua 32-bit ops) for running the rpcd plugin off-device.
local function u32(x) return x % 4294967296 end
local function op2(a, b, f)
	a, b = u32(a), u32(b)
	local r, p = 0, 1
	for _ = 0, 31 do
		local ra, rb = a % 2, b % 2
		if f(ra, rb) then r = r + p end
		a, b, p = (a - ra) / 2, (b - rb) / 2, p * 2
	end
	return r
end
local function fold(f)
	return function(...)
		local n = select("#", ...)
		local r = select(1, ...)
		for i = 2, n do r = op2(r, select(i, ...), f) end
		return u32(r)
	end
end
local function b64decode(s)
	local tmp = os.tmpname()
	local f = io.open(tmp, "w"); f:write(s); f:close()
	local h = io.popen("base64 -d < " .. tmp)
	local out = h:read("*a"); h:close(); os.remove(tmp)
	return out
end
return {
	getpid = function() return tonumber(io.open("/proc/self/stat"):read("*n")) end,
	bin = { b64decode = b64decode },
	bit = {
		band = fold(function(x, y) return x == 1 and y == 1 end),
		bor  = fold(function(x, y) return x == 1 or y == 1 end),
		bxor = fold(function(x, y) return x ~= y end)
	}
}
