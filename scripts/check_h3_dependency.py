#!/usr/bin/env python3
"""Read-only compatibility check for the local MiniMax H3 prompt skill.

This checker intentionally validates the dependency that is installed now.  It
does not fetch a remote repository and does not pin a commit or known digest.
The raw and newline-normalized digests in the report are evidence, not an
allow-list.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import unicodedata
from typing import Any


REQUIRED_FILES = (
    "SKILL.md",
    "references/base-en.txt",
    "references/ref-en.txt",
)
MODES = ("T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA")
BASE_FIELDS = (
    "integrated_multimodal_description",
    "overall_soundscape",
    "non_diegetic_music",
)
REF_FIELDS = (
    "subject_definitions",
    "summary",
    "retention_analysis",
    "detailed_description",
    "overall_soundscape",
    "non_diegetic_music",
)


def _default_dependency_dir() -> Path:
    codex_home = os.environ.get("CODEX_HOME")
    base = Path(codex_home).expanduser() if codex_home else Path.home() / ".codex"
    return base / "skills" / "h3-prompt-writing"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normalize_text(text: str) -> str:
    """Normalize only representation details, not wording or whitespace."""

    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return unicodedata.normalize("NFC", text)


def _add_issue(
    issues: list[dict[str, str]], code: str, message: str, path: str = ""
) -> None:
    issue = {"code": code, "message": message}
    if path:
        issue["path"] = path
    issues.append(issue)


def _ordered_protocol_present(text: str, fields: tuple[str, ...]) -> bool:
    """Return true when one documented field sequence appears in order.

    Guides contain explanatory mentions before their final examples, so this
    looks for a complete ordered subsequence of field declarations rather than
    assuming the first mention of every name belongs to one prompt.
    """

    declarations: list[tuple[int, str]] = []
    field_set = set(fields)
    for line_number, line in enumerate(text.splitlines(), start=1):
        match = re.match(r"^([a-z][a-z0-9_]*)\s*:\s*", line)
        if match and match.group(1) in field_set:
            declarations.append((line_number, match.group(1)))

    state = 0
    for _, field in declarations:
        if field == fields[state]:
            state += 1
            if state == len(fields):
                return True
        elif field == fields[0]:
            state = 1
    return False


def check_dependency(dependency_dir: Path) -> dict[str, Any]:
    dependency_dir = dependency_dir.expanduser().resolve()
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    files: dict[str, dict[str, Any]] = {}
    texts: dict[str, str] = {}

    if not dependency_dir.is_dir():
        _add_issue(
            errors,
            "DEPENDENCY_DIR_MISSING",
            "Local h3-prompt-writing directory does not exist.",
            str(dependency_dir),
        )

    for relative in REQUIRED_FILES:
        path = dependency_dir / Path(relative)
        if not path.is_file():
            _add_issue(
                errors,
                "REQUIRED_FILE_MISSING",
                f"Required dependency file is missing: {relative}",
                relative,
            )
            continue

        data = path.read_bytes()
        try:
            text = data.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            _add_issue(
                errors,
                "INVALID_UTF8",
                f"File is not valid UTF-8: {exc}",
                relative,
            )
            continue

        if "\x00" in text:
            _add_issue(
                errors,
                "NUL_IN_TEXT",
                "UTF-8 text contains a NUL character.",
                relative,
            )

        normalized = _normalize_text(text)
        texts[relative] = normalized
        files[relative] = {
            "bytes": len(data),
            "raw_sha256": _sha256(data),
            "normalized_utf8_bytes": len(normalized.encode("utf-8")),
            "normalized_sha256": _sha256(normalized.encode("utf-8")),
            "line_endings": {
                "crlf": data.count(b"\r\n"),
                "bare_cr": data.count(b"\r") - data.count(b"\r\n"),
                "lf_total": data.count(b"\n"),
            },
        }

    skill_text = texts.get("SKILL.md", "")
    base_text = texts.get("references/base-en.txt", "")
    ref_text = texts.get("references/ref-en.txt", "")

    if skill_text:
        frontmatter_match = re.match(r"\A---\n(.*?)\n---(?:\n|\Z)", skill_text, re.S)
        if not frontmatter_match:
            _add_issue(errors, "SKILL_FRONTMATTER_MISSING", "SKILL.md has no YAML frontmatter.", "SKILL.md")
        elif not re.search(
            r"(?m)^name\s*:\s*['\"]?h3-prompt-writing['\"]?\s*$",
            frontmatter_match.group(1),
        ):
            _add_issue(
                errors,
                "DEPENDENCY_NAME_MISMATCH",
                "SKILL.md frontmatter name is not h3-prompt-writing.",
                "SKILL.md",
            )

        missing_modes = [mode for mode in MODES if mode not in skill_text]
        if missing_modes:
            _add_issue(
                errors,
                "SKILL_MODES_MISSING",
                "SKILL.md does not advertise every required mode: " + ", ".join(missing_modes),
                "SKILL.md",
            )

        base_positions = [skill_text.find(field) for field in BASE_FIELDS]
        if any(position < 0 for position in base_positions) or base_positions != sorted(base_positions):
            _add_issue(
                errors,
                "SKILL_BASE_PROTOCOL_MISMATCH",
                "SKILL.md does not preserve the documented base-field order.",
                "SKILL.md",
            )

        ref_protocol_start = skill_text.find("subject_definitions")
        ref_positions = [skill_text.find(field, ref_protocol_start) for field in REF_FIELDS]
        if any(position < 0 for position in ref_positions) or ref_positions != sorted(ref_positions):
            _add_issue(
                errors,
                "SKILL_REF_PROTOCOL_MISMATCH",
                "SKILL.md does not preserve the documented Ref2VA field order.",
                "SKILL.md",
            )

    if base_text:
        missing_modes = [mode for mode in MODES[:4] if mode not in base_text]
        if missing_modes:
            _add_issue(
                errors,
                "BASE_MODES_MISSING",
                "base-en.txt is missing base modes: " + ", ".join(missing_modes),
                "references/base-en.txt",
            )
        if not _ordered_protocol_present(base_text, BASE_FIELDS):
            _add_issue(
                errors,
                "BASE_FIELD_PROTOCOL_MISMATCH",
                "No complete base prompt field sequence was found.",
                "references/base-en.txt",
            )

        alignment_markers = {
            "I2VA": "For the target video, at 0.00 seconds into the target video",
            "FL2VA": "Picture 1 (from Shot 1) aligns with the 0.00-second mark",
            "L2VA": "<Picture 1> (from [Shot N]) aligns with the S.SS-second mark",
        }
        for mode, marker in alignment_markers.items():
            if marker not in base_text:
                _add_issue(
                    errors,
                    "KEYFRAME_PROTOCOL_MISSING",
                    f"base-en.txt is missing the {mode} alignment protocol.",
                    "references/base-en.txt",
                )

        duration_guidance = skill_text + "\n" + base_text
        if "4–15 seconds" not in duration_guidance and "4-15 seconds" not in duration_guidance:
            _add_issue(
                warnings,
                "DURATION_GUIDANCE_NOT_FOUND",
                "The expected 4–15 second guidance was not found in base-en.txt.",
                "references/base-en.txt",
            )

    if ref_text:
        if not _ordered_protocol_present(ref_text, REF_FIELDS):
            _add_issue(
                errors,
                "REF_FIELD_PROTOCOL_MISMATCH",
                "No complete six-section Ref2VA field sequence was found.",
                "references/ref-en.txt",
            )

        for label in ("<Subject N>", "<Picture N>", "<Video N>", "<Audio N>"):
            if label not in ref_text:
                _add_issue(
                    errors,
                    "REF_LABEL_PROTOCOL_MISSING",
                    f"ref-en.txt is missing the label protocol {label}.",
                    "references/ref-en.txt",
                )

        visible_markers = (
            "fully_preserved",
            "partially_preserved",
            "attribute_transfer",
            "weak_reference",
        )
        audio_markers = ("fully_copy", "partially_copy", "reference", "weak_reference")
        if any(marker not in ref_text for marker in visible_markers + audio_markers):
            _add_issue(
                errors,
                "RETENTION_PROTOCOL_MISSING",
                "ref-en.txt does not document every visible/audio retention marker.",
                "references/ref-en.txt",
            )

    aggregate_raw = hashlib.sha256()
    aggregate_normalized = hashlib.sha256()
    for relative in REQUIRED_FILES:
        file_info = files.get(relative)
        if not file_info:
            continue
        aggregate_raw.update(relative.encode("utf-8") + b"\0")
        aggregate_raw.update(file_info["raw_sha256"].encode("ascii") + b"\n")
        aggregate_normalized.update(relative.encode("utf-8") + b"\0")
        aggregate_normalized.update(file_info["normalized_sha256"].encode("ascii") + b"\n")

    return {
        "status": "PASS" if not errors else "FAIL",
        "dependency": "h3-prompt-writing",
        "dependency_dir": str(dependency_dir),
        "network_access": False,
        "digest_policy": "observed_not_pinned",
        "files": files,
        "aggregate": {
            "raw_sha256": aggregate_raw.hexdigest(),
            "normalized_sha256": aggregate_normalized.hexdigest(),
        },
        "protocol": {
            "modes": list(MODES),
            "base_fields": list(BASE_FIELDS),
            "ref2va_fields": list(REF_FIELDS),
        },
        "errors": errors,
        "warnings": warnings,
    }


def _print_human(report: dict[str, Any]) -> None:
    print(f"{report['status']}: local {report['dependency']} dependency")
    print(f"path: {report['dependency_dir']}")
    for relative, info in report["files"].items():
        print(
            f"- {relative}: bytes={info['bytes']} "
            f"raw_sha256={info['raw_sha256']} "
            f"normalized_sha256={info['normalized_sha256']}"
        )
    for issue in report["errors"]:
        where = f" [{issue['path']}]" if issue.get("path") else ""
        print(f"ERROR {issue['code']}{where}: {issue['message']}")
    for issue in report["warnings"]:
        where = f" [{issue['path']}]" if issue.get("path") else ""
        print(f"WARN {issue['code']}{where}: {issue['message']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only check of the locally installed h3-prompt-writing skill."
    )
    parser.add_argument(
        "dependency_dir",
        nargs="?",
        type=Path,
        default=_default_dependency_dir(),
        help="Path to h3-prompt-writing (default: current CODEX_HOME user skill).",
    )
    parser.add_argument("--json", action="store_true", help="Emit the full report as JSON.")
    args = parser.parse_args(argv)

    report = check_dependency(args.dependency_dir)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_human(report)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
