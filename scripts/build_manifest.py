#!/usr/bin/env python3
"""Build the deterministic byte/SHA-256 manifest for this skill package."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from typing import Any


MANIFEST_NAME = "MANIFEST.json"
IGNORED_DIR_NAMES = {"__pycache__", ".git"}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def collect_manifest(root: Path) -> dict[str, dict[str, Any]]:
    root = root.expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"skill root does not exist: {root}")

    entries: dict[str, dict[str, Any]] = {}
    for path in sorted(
        (
            item
            for item in root.rglob("*")
            if item.is_file() and not any(part in IGNORED_DIR_NAMES for part in item.relative_to(root).parts)
        ),
        key=lambda item: item.as_posix(),
    ):
        relative = path.relative_to(root).as_posix()
        if relative == MANIFEST_NAME:
            continue
        data = path.read_bytes()
        entries[relative] = {"bytes": len(data), "sha256": _sha256(data)}
    return entries


def manifest_bytes(entries: dict[str, dict[str, Any]]) -> bytes:
    return (json.dumps(entries, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def write_manifest(root: Path) -> Path:
    root = root.expanduser().resolve()
    output = root / MANIFEST_NAME
    data = manifest_bytes(collect_manifest(root))
    with tempfile.NamedTemporaryFile(
        mode="wb", prefix=".MANIFEST.", suffix=".tmp", dir=root, delete=False
    ) as handle:
        temporary = Path(handle.name)
        handle.write(data)
        handle.flush()
    temporary.replace(output)
    return output


def check_manifest(root: Path) -> tuple[bool, str]:
    root = root.expanduser().resolve()
    output = root / MANIFEST_NAME
    if not output.is_file():
        return False, f"missing {MANIFEST_NAME}"
    expected = manifest_bytes(collect_manifest(root))
    actual = output.read_bytes()
    if actual != expected:
        return False, f"{MANIFEST_NAME} is stale or non-deterministically formatted"
    return True, f"{MANIFEST_NAME} matches every packaged file"


def main(argv: list[str] | None = None) -> int:
    default_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Generate only MANIFEST.json for the skill package.")
    parser.add_argument("root", nargs="?", type=Path, default=default_root, help="Skill package root.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Compare the existing manifest without writing any file.",
    )
    args = parser.parse_args(argv)

    try:
        if args.check:
            ok, message = check_manifest(args.root)
            print(("PASS: " if ok else "FAIL: ") + message)
            return 0 if ok else 1
        output = write_manifest(args.root)
        print(f"WROTE: {output}")
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
