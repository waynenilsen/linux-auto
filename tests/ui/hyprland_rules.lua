-- SPDX-License-Identifier: MIT
-- Runs the shipped rules under a stub of Hyprland's Lua API that, like
-- Hyprland 0.57 (src/config/lua/bindings), rejects unknown names and types.
-- Usage: lua hyprland_rules.lua RULES [OUTPUT]
local MATCH = { class = "string", title = "string" }
local EFFECTS = {
  maximize = "boolean", fullscreen = "boolean", float = "boolean", no_shadow = "boolean",
  rounding = "number", border_size = "number", workspace = "string", monitor = "string",
}
local rules = {}

local function check(fields, known, where)
  for key, value in pairs(fields) do
    assert(known[key], where .. ": unknown field " .. tostring(key))
    assert(type(value) == known[key], where .. ": wrong type for " .. key)
  end
end

hl = setmetatable({
  window_rule = function(rule)
    local effects = {}
    for key, value in pairs(rule) do
      if key ~= "name" and key ~= "match" then effects[key] = value end
    end
    check(rule.match, MATCH, "match")
    check(effects, EFFECTS, "window_rule")
    assert(not rules[rule.match.title], "two rules for one title")
    rules[rule.match.title] = effects
  end,
}, { __index = function(_, key) error("hl." .. key .. " is not in the stub") end })

linux_auto_car_output = arg[2]
dofile(arg[1])

for _, title in ipairs({ "^Phone \\(Car\\)$", "^Messages \\(Car\\)$" }) do
  local rule = assert(rules[title], "no rule for " .. title)
  assert(rule.fullscreen and rule.maximize == false)
  if arg[2] then
    assert(rule.monitor == arg[2] .. " silent" and not rule.workspace)
  else
    assert(rule.workspace == "name:linux-auto-car silent" and not rule.monitor)
  end
end
print("ok")
