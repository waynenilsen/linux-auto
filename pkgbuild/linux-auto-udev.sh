#!/bin/sh
# SPDX-License-Identifier: MIT
# udev helper: poke the user session so Linux Auto can auto-connect.
# Prefer SYSTEMD_USER_WANTS on the rule; this script is a fallback.
if [ "$(id -u)" -eq 0 ]; then
  uid=$(loginctl list-sessions --no-legend 2>/dev/null | awk 'NF{print $2; exit}')
  if [ -n "$uid" ]; then
    systemctl --machine="${uid}@" --user start linux-auto.service 2>/dev/null || true
  fi
  exit 0
fi
systemctl --user start linux-auto.service 2>/dev/null || true
