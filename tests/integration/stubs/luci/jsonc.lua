local cjson = require "cjson"
return {
	parse = function(s) return cjson.decode(s) end,
	stringify = function(t) return cjson.encode(t) end
}
