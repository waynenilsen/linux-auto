# SPDX-License-Identifier: MIT
from __future__ import annotations

import unittest

from linux_auto_ui.certs import parse_status_lines
from linux_auto_ui.state import CertStatusKind

MISSING = """
mode: self-signed
imported: no
cert: (none; default self-signed identity is generated at runtime)
hint: production cars need linux-auto cert import --cert <cert.pem> --key <key.pem>
"""

VALID = """
mode: custom
imported: yes
cert: /home/me/.config/linux-auto/certs/cert.pem
key: /home/me/.config/linux-auto/certs/key.pem
ca: (none)
key mode: 0600
subject: CN=linux-auto-phone
issuer: CN=Example Car CA
notBefore: 2024-01-01
notAfter: 2028-04-12
days remaining: 470
key match: yes
"""

EXPIRED = """
mode: custom
imported: yes
subject: CN=old
issuer: CN=old
notAfter: 2020-01-01
days remaining: -10
key match: yes
warning: certificate is expired (some head units do not enforce expiry; pass --allow-expired-cert)
"""


class CertTests(unittest.TestCase):
    def test_missing(self) -> None:
        report = parse_status_lines(MISSING)
        self.assertEqual(report.kind, CertStatusKind.MISSING)
        self.assertFalse(report.imported)
        self.assertIn("certificate they already trust", report.hint)
        self.assertNotIn("Google", report.hint)

    def test_valid(self) -> None:
        report = parse_status_lines(VALID)
        self.assertEqual(report.kind, CertStatusKind.VALID)
        self.assertTrue(report.ok_for_production)
        self.assertEqual(report.subject, "CN=linux-auto-phone")
        self.assertEqual(report.days_remaining, 470)

    def test_expired(self) -> None:
        report = parse_status_lines(EXPIRED)
        self.assertEqual(report.kind, CertStatusKind.EXPIRED)
        self.assertIn("notAfter", report.hint)

    def test_mismatch(self) -> None:
        report = parse_status_lines("imported: yes\nkey match: no\nsubject: CN=x\n")
        self.assertEqual(report.kind, CertStatusKind.MISMATCH)


if __name__ == "__main__":
    unittest.main()
