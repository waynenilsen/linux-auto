# SPDX-License-Identifier: MIT
"""Parse `linux-auto cert status` into a glanceable report for the setup sheet."""

from __future__ import annotations

from .state import CertReport, CertStatusKind

WARN_DAYS = 14


def parse_status_lines(text: str) -> CertReport:
    fields: dict[str, str] = {}
    warnings: list[str] = []
    error = ""
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("warning:"):
            warnings.append(line[len("warning:") :].strip())
            continue
        if line.startswith("error:"):
            error = line[len("error:") :].strip()
            continue
        if line.startswith("hint:"):
            fields["hint"] = line[len("hint:") :].strip()
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip().lower()] = value.strip()

    imported = (fields.get("imported", "no").lower() in {"yes", "true", "1"})
    report = CertReport(
        imported=imported,
        mode=fields.get("mode", "self-signed"),
        subject=fields.get("subject", ""),
        issuer=fields.get("issuer", ""),
        not_before=fields.get("notbefore", fields.get("not before", "")),
        not_after=fields.get("notafter", fields.get("not after", "")),
        hint=fields.get("hint", ""),
        error=error,
    )
    days_raw = fields.get("days remaining", fields.get("days_remaining", ""))
    if days_raw.lstrip("-").isdigit():
        report.days_remaining = int(days_raw)
    match_raw = fields.get("key match", "")
    if match_raw:
        report.key_match = match_raw.lower() in {"yes", "true", "1"}

    if error:
        report.kind = CertStatusKind.ERROR
        if not report.hint:
            report.hint = _friendly_cert_error(error)
        return report
    if not imported:
        report.kind = CertStatusKind.MISSING
        report.hint = (
            "Desktop simulators work with the built-in self-signed identity. "
            "Some factory radios accept only a certificate they already trust. "
            "If you have one, import its PEM files here."
        )
        return report
    if report.key_match is False:
        report.kind = CertStatusKind.MISMATCH
        report.hint = "The private key does not match this certificate. Import both files from the same identity."
        return report
    blob = " ".join(warnings).lower()
    if "not yet valid" in blob:
        report.kind = CertStatusKind.NOT_YET_VALID
        report.hint = "Check that the phone clock is correct, then import again."
        return report
    if "expired" in blob or (report.days_remaining is not None and report.days_remaining < 0):
        report.kind = CertStatusKind.EXPIRED
        report.hint = (
            "This certificate is past its notAfter date. Some head units still accept it; "
            "most factory radios will refuse it until you import a current identity."
        )
        return report
    if report.days_remaining is not None and report.days_remaining <= WARN_DAYS:
        report.kind = CertStatusKind.EXPIRING
        report.hint = f"Expires in {report.days_remaining} days. Import a replacement before your next long drive."
        return report
    report.kind = CertStatusKind.VALID
    if not report.hint:
        report.hint = "This identity will be presented when Connect uses production certificates."
    return report


def _friendly_cert_error(error: str) -> str:
    text = error.lower()
    if "parse certificate" in text:
        return "That file is not a PEM certificate. Choose the phone certificate."
    if "parse private key" in text:
        return "That file is not a PEM private key."
    if "does not match" in text:
        return "The private key does not belong to this certificate."
    if "expired" in text:
        return "The certificate is expired. Import a current identity, or enable the expired-cert override."
    if "not yet valid" in text:
        return "The certificate is dated in the future. Check the phone clock."
    if "no imported" in text:
        return "Nothing is installed yet. Pick a certificate and key to import."
    return "The certificate could not be read. Choose PEM files from linux-auto cert import."
