local cjson = require "cjson"
return {
	parse = function(s) return cjson.decode(s) end,
	-- as the real one: an empty table is an array
	stringify = function(t) return (cjson.encode(t):gsub("{}", "[]")) end
}
