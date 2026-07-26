#!/usr/bin/env python3
"""Verify that every file listed in sources.json exists and looks like a PDF."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KB = ROOT / "knowledge_base"
SOURCES_FILE = KB / "metadata" / "sources.json"

PDF_MAGIC = b"%PDF"
MIN_BYTES = 1024


def load_sources() -> list[dict]:
    with SOURCES_FILE.open(encoding="utf-8") as f:
        return json.load(f)["sources"]


def verify_pdf(path: Path) -> tuple[bool, str]:
    if not path.exists():
        return False, "missing"
    size = path.stat().st_size
    if size < MIN_BYTES:
        return False, f"too small ({size} bytes)"
    with path.open("rb") as f:
        header = f.read(4)
    if header != PDF_MAGIC:
        return False, "not a PDF (bad header)"
    return True, f"{size:,} bytes"


def main() -> int:
    if not SOURCES_FILE.exists():
        print(f"Missing sources file: {SOURCES_FILE}", file=sys.stderr)
        return 1

    sources = load_sources()
    failures = 0

    print(f"Verifying {len(sources)} files under {KB}\n")
    for source in sources:
        rel_path = source["path"]
        full_path = KB / rel_path
        ok, detail = verify_pdf(full_path)
        status = "OK" if ok else "FAIL"
        print(f"  [{status}] {rel_path} — {detail}")
        if not ok:
            failures += 1

    print()
    if failures:
        print(f"{failures} file(s) failed verification.", file=sys.stderr)
        print("Run: python scripts/download_knowledge_base.py", file=sys.stderr)
        return 1

    print("All files verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
