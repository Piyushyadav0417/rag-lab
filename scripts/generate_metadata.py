#!/usr/bin/env python3
"""Enrich sources.json with on-disk file stats (size, sha256)."""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KB = ROOT / "knowledge_base"
SOURCES_FILE = KB / "metadata" / "sources.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    if not SOURCES_FILE.exists():
        print(f"Missing sources file: {SOURCES_FILE}", file=sys.stderr)
        return 1

    with SOURCES_FILE.open(encoding="utf-8") as f:
        config = json.load(f)

    updated = 0
    for source in config["sources"]:
        path = KB / source["path"]
        if not path.exists():
            source.pop("file_size_bytes", None)
            source.pop("sha256", None)
            source.pop("last_verified", None)
            continue

        source["file_size_bytes"] = path.stat().st_size
        source["sha256"] = sha256(path)
        source["last_verified"] = datetime.now(timezone.utc).isoformat()
        updated += 1

    config["generated_at"] = datetime.now(timezone.utc).isoformat()

    with SOURCES_FILE.open("w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
        f.write("\n")

    print(f"Updated metadata for {updated}/{len(config['sources'])} sources.")
    print(f"Written to {SOURCES_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
