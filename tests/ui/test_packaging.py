# SPDX-License-Identifier: MIT
"""Checks on the files a package installs: licences, sources, units, rules."""

from __future__ import annotations

import configparser
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKGBUILDS = (ROOT / "pkgbuild" / "PKGBUILD", ROOT / "contrib" / "omamobile" / "PKGBUILD")
VERSION = re.compile(r'"(\d+\.\d+\.\d+)"')
SOURCE_SUFFIXES = (".blood", ".c", ".h", ".cpp", ".rs", ".py", ".sh", ".lua")


def bash(script: str) -> str:
    return subprocess.run(["bash", "-c", script], check=True, capture_output=True, text=True).stdout


def field(pkgbuild: Path, name: str) -> list[str]:
    return bash(f'. "{pkgbuild}"; printf "%s\\n" "${{{name}[@]}}"').split()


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


class PkgbuildTests(unittest.TestCase):
    def test_compiler_archives_are_pinned_sources(self) -> None:
        for arch, target in (("aarch64", "arm64"), ("x86_64", "x86_64")):
            sums = set()
            for pkgbuild in PKGBUILDS:
                (url,) = field(pkgbuild, f"source_{arch}")
                (digest,) = field(pkgbuild, f"sha256sums_{arch}")
                self.assertRegex(url, rf"^https://\S+-linux-{target}\.tar\.gz$")
                self.assertRegex(digest, r"^[0-9a-f]{64}$")
                self.assertIn(url.rsplit("/", 1)[1], field(pkgbuild, "noextract"))
                sums.add(digest)
            self.assertEqual(len(sums), 1, arch)

    def test_no_source_skips_its_checksum(self) -> None:
        for pkgbuild in PKGBUILDS:
            self.assertEqual(len(field(pkgbuild, "source")), len(field(pkgbuild, "sha256sums")))
            self.assertNotIn("SKIP", field(pkgbuild, "sha256sums"))

    def test_package_functions_download_no_scripts(self) -> None:
        for pkgbuild in PKGBUILDS:
            code = "\n".join(
                line for line in pkgbuild.read_text(encoding="utf-8").splitlines()
                if not line.lstrip().startswith("#")
            )
            self.assertNotRegex(code, r"\b(curl|wget)\b|install\.sh|fetch-blood")

    def test_versions_agree(self) -> None:
        found = {str(path): field(path, "pkgver")[0] for path in PKGBUILDS}
        for name, line in (
            ("package.blood", "version:"),
            ("cli/package.blood", "version:"),
            ("cabi/package.blood", "version:"),
            ("cabi/ffi.blood", "pub const VERSION"),
            ("ui/linux_auto_ui/__init__.py", "__version__"),
        ):
            text = next(row for row in (ROOT / name).read_text(encoding="utf-8").splitlines() if line in row)
            found[name] = VERSION.search(text).group(1)
        makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
        found["Makefile"] = re.search(r"^VERSION \?= (\S+)$", makefile, re.M).group(1)
        self.assertEqual(len(set(found.values())), 1, found)


class ServiceTests(unittest.TestCase):
    UNIT = ROOT / "pkgbuild" / "linux-auto.service"

    def _unit(self) -> configparser.ConfigParser:
        unit = configparser.ConfigParser(interpolation=None, strict=False)
        unit.optionxform = str  # type: ignore[assignment]
        unit.read(self.UNIT, encoding="utf-8")
        return unit

    def test_restarts_are_bounded(self) -> None:
        unit = self._unit()
        self.assertEqual(unit["Unit"]["ConditionPathExists"], "/dev/usb_accessory")
        burst = int(unit["Unit"]["StartLimitBurst"])
        window = int(unit["Unit"]["StartLimitIntervalSec"])
        self.assertLess(burst * int(unit["Service"]["RestartSec"]), window)

    def test_missing_usb_is_not_retried(self) -> None:
        unit = self._unit()
        code = re.search(r"EXIT_NO_USB: u8 = (\d+)", (ROOT / "daemon.blood").read_text(encoding="utf-8"))
        assert code is not None
        self.assertEqual(unit["Service"]["RestartPreventExitStatus"], code.group(1))

    def test_service_uses_accessory_mode_only(self) -> None:
        self.assertIn("usb --mode accessory", self._unit()["Service"]["ExecStart"])

    @unittest.skipUnless(shutil.which("systemd-analyze"), "systemd-analyze is not installed")
    def test_systemd_accepts_the_unit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / self.UNIT.name
            text = self.UNIT.read_text(encoding="utf-8")
            copy.write_text(text.replace("/usr/bin/linux-auto", "/bin/true"), encoding="utf-8")
            env = {**os.environ, "XDG_RUNTIME_DIR": tmp}
            proc = subprocess.run(
                ["systemd-analyze", "--user", "verify", "--man=no", "--recursive-errors=no", str(copy)],
                capture_output=True, text=True, env=env, check=False,
            )
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))

    def test_udev_grants_access_and_starts_nothing(self) -> None:
        rules = (ROOT / "pkgbuild" / "99-linux-auto-aoa.rules").read_text(encoding="utf-8")
        active = [line for line in rules.splitlines() if line.strip() and not line.startswith("#")]
        self.assertEqual(active, ['KERNEL=="usb_accessory", TAG+="uaccess"'])


if __name__ == "__main__":
    unittest.main()
