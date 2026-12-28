# SPDX-License-Identifier: MIT
"""Checks on the files a package installs: licences, sources, units, rules."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKGBUILDS = (ROOT / "pkgbuild" / "PKGBUILD", ROOT / "contrib" / "omamobile" / "PKGBUILD")
SOURCE_SUFFIXES = (".blood", ".c", ".h", ".cpp", ".rs", ".py", ".sh", ".lua")


def bash(script: str) -> str:
    return subprocess.run(["bash", "-c", script], check=True, capture_output=True, text=True).stdout


class LicenceTests(unittest.TestCase):
    def test_every_source_file_names_its_licence(self) -> None:
        skip = {"build", "lib", ".blood", "src", "pkg", "protocols", "target"}
        for path in ROOT.rglob("*"):
            rel = path.relative_to(ROOT)
            if skip & set(rel.parts) or path.suffix not in SOURCE_SUFFIXES or not path.is_file():
                continue
            head = path.read_text(encoding="utf-8")[:400]
            self.assertIn("SPDX-License-Identifier:", head, str(rel))

    def test_protocol_code_credits_its_upstreams(self) -> None:
        for name in ("ids", "proto_aap", "frame", "session", "headunit", "wpp", "wireless"):
            head = (ROOT / f"{name}.blood").read_text(encoding="utf-8")[:600]
            self.assertIn("SPDX-License-Identifier: GPL-3.0-or-later", head, name)
            self.assertIn("f1x.studio (Michal Szwaj)", head, name)
            self.assertIn("AARE", head, name)

    def test_packages_declare_the_gpl(self) -> None:
        self.assertIn("GNU GENERAL PUBLIC LICENSE", (ROOT / "LICENSE").read_text(encoding="utf-8")[:200])
        for path in PKGBUILDS:
            licence = bash(f'startdir=/tmp; CARCH=aarch64; . "{path}"; printf %s "${{license[*]}}"')
            self.assertEqual(licence, "GPL-3.0-or-later AND MIT", str(path))


if __name__ == "__main__":
    unittest.main()
