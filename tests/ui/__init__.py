# SPDX-License-Identifier: MIT
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_UI = _ROOT / "ui"
if str(_UI) not in sys.path:
    sys.path.insert(0, str(_UI))
