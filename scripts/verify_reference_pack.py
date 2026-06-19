#!/usr/bin/env python3
"""Verify files listed in manifest.jsonl."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "manifest.jsonl"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    if not MANIFEST.exists():
        print("manifest.jsonl not found", file=sys.stderr)
        return 2

    checked = 0
    failures: list[str] = []
    for line_no, line in enumerate(MANIFEST.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        item = json.loads(line)
        rel_path = item["path"]
        expected_size = int(item["bytes"])
        expected_hash = item["sha256"]
        path = ROOT / rel_path
        if not path.exists():
            failures.append(f"{line_no}: missing {rel_path}")
            continue
        actual_size = path.stat().st_size
        if actual_size != expected_size:
            failures.append(f"{line_no}: size mismatch {rel_path}: {actual_size} != {expected_size}")
            continue
        actual_hash = sha256_file(path)
        if actual_hash != expected_hash:
            failures.append(f"{line_no}: sha256 mismatch {rel_path}")
            continue
        checked += 1

    if failures:
        print("Reference pack verification failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1

    print(f"Reference pack OK: {checked} files verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
