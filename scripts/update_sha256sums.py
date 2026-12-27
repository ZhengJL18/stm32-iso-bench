#!/usr/bin/env python3
"""Generate deterministic root SHA256SUMS matching the exact Git index blobs (POSIX LF checkout)."""
import hashlib, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
raw = subprocess.check_output(["git", "-c", "core.quotepath=false", "ls-files", "-z"], cwd=ROOT)
files = sorted(f for f in raw.decode("utf-8").split("\0") if f and f != "SHA256SUMS")
lines = []
for rel in files:
    blob = subprocess.check_output(["git", "show", f":{rel}"], cwd=ROOT)
    h = hashlib.sha256(blob).hexdigest()
    lines.append(f"{h}  {rel}")
(ROOT / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print(f"[SHA256SUMS] Wrote {len(lines)} canonical Git-index SHA256 hashes to SHA256SUMS")
