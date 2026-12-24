# SPDX-License-Identifier: MIT
"""Omarchy-dark, high-contrast CSS for phone companion and car viewport."""

PHONE_CSS = """
window, .background {
  background-color: #1e1e2e;
  color: #cdd6f4;
}

.hero-card {
  background: linear-gradient(180deg, #313244 0%, #1e1e2e 100%);
  border-radius: 24px;
  padding: 22px 20px 20px 20px;
  min-height: 240px;
}

.hero-state {
  font-size: 1.7rem;
  font-weight: 800;
  letter-spacing: -0.02em;
}

.hero-metrics {
  font-size: 1.05rem;
  opacity: 0.88;
  line-height: 1.45;
}

.hero-connect, .touch-btn {
  min-height: 56px;
  font-weight: 700;
  font-size: 1.05rem;
  border-radius: 16px;
}

.transport-toggle {
  min-height: 52px;
  border-radius: 16px;
}

.transport-toggle button {
  min-height: 48px;
  font-weight: 650;
}

.metric-chip {
  background-color: #313244;
  border-radius: 14px;
  padding: 10px 12px;
  min-height: 48px;
}

.metric-chip .title {
  font-size: 0.78rem;
  opacity: 0.7;
  font-weight: 600;
}

.metric-chip .value {
  font-size: 1.05rem;
  font-weight: 700;
}

row {
  min-height: 52px;
}

.banner-space { margin: 8px 0; }

.status-dot {
  min-width: 14px;
  min-height: 14px;
  border-radius: 99px;
  background-color: #6c7086;
}
.status-dot.idle { background-color: #6c7086; }
.status-dot.busy { background-color: #f9e2af; }
.status-dot.ok { background-color: #a6e3a1; }
.status-dot.err { background-color: #f38ba8; }
"""

CAR_CSS = """
window.car-shell, .car-shell {
  background-color: #11111b;
  color: #cdd6f4;
}

.car-rail {
  background-color: #181825;
  padding: 8px 6px;
}

.car-rail.compact {
  padding: 2px 6px;
}

.car-rail.compact button {
  padding: 0;
}

.car-rail button {
  min-width: 64px;
  min-height: 64px;
  border-radius: 18px;
  font-weight: 700;
  padding: 2px;
  color: #cdd6f4;
  background-color: #313244;
}

.car-rail button image {
  color: #cdd6f4;
}

.car-rail button.suggested-action,
.car-rail button.accent {
  background-color: #89b4fa;
  color: #11111b;
}

.car-rail button.suggested-action image,
.car-rail button.accent image {
  color: #11111b;
}

.clock-pill {
  background-color: #313244;
  border-radius: 16px;
  padding: 4px 4px;
  min-height: 28px;
  font-weight: 800;
  font-size: 1.0rem;
  letter-spacing: 0.02em;
}

.car-card {
  background-color: #1e1e2e;
  border-radius: 22px;
  padding: 14px;
  min-height: 140px;
}

.car-card .card-kicker {
  font-size: 0.85rem;
  font-weight: 700;
  opacity: 0.7;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.car-card .card-title {
  font-size: 1.55rem;
  font-weight: 800;
  letter-spacing: -0.02em;
}

.car-card .card-body {
  font-size: 1.1rem;
  opacity: 0.9;
}

.media-stage {
  background-color: #1e1e2e;
  border-radius: 28px;
  padding: 28px 32px;
}

.now-kicker {
  font-size: 0.95rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  opacity: 0.7;
}

.now-title {
  font-size: 2.4rem;
  font-weight: 800;
  letter-spacing: -0.03em;
}

.now-artist {
  font-size: 1.35rem;
  opacity: 0.9;
}

.media-btn {
  min-width: 88px;
  min-height: 88px;
  border-radius: 44px;
  font-size: 1.3rem;
  background-color: #89b4fa;
  color: #11111b;
}

.media-btn image {
  color: #11111b;
}

window.compact .now-title {
  font-size: 1.8rem;
}

window.compact .media-btn {
  min-width: 72px;
  min-height: 72px;
  border-radius: 36px;
}

.vol-row {
  min-height: 48px;
}

.launcher-tile {
  min-height: 88px;
  border-radius: 20px;
  font-weight: 700;
  font-size: 1.15rem;
}

.status-ok { color: #a6e3a1; }
.status-warn { color: #f9e2af; }
.status-err { color: #f38ba8; }
"""
