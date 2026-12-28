-- SPDX-License-Identifier: MIT
-- Hyprland rules for Linux Auto, for the Lua config of Hyprland 0.57.
-- Load it last, after the rules of the distribution, because later rules win:
--
--   dofile("/usr/share/linux-auto/hyprland-linux-auto.lua")
--
-- The car screen is a compositor of its own (labwc or sway), so its windows
-- normally never reach this Hyprland. The exception is an omaphone or
-- omamessages that cannot open a window on another display yet: its landscape
-- car window opens here and would cover the phone. These rules put it on a
-- workspace of its own, without switching to it. The portrait windows and the
-- Linux Auto companion need no rule.
--
-- To show the car windows on a second Hyprland output, set its name first:
--
--   linux_auto_car_output = "HEADLESS-1"
local output = rawget(_G, "linux_auto_car_output")

for name, title in pairs({
  ["linux-auto-car-phone"] = "^Phone \\(Car\\)$",
  ["linux-auto-car-messages"] = "^Messages \\(Car\\)$",
}) do
  local rule = {
    name = name,
    match = { title = title },
    -- Omamobile maximizes every window, and maximize overrides fullscreen.
    maximize = false,
    fullscreen = true,
    rounding = 0,
    border_size = 0,
    no_shadow = true,
  }
  if output then
    rule.monitor = output .. " silent"
  else
    rule.workspace = "name:linux-auto-car silent"
  end
  hl.window_rule(rule)
end
