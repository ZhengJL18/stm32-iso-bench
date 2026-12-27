#!/usr/bin/env python3
"""Generate deterministic root SHA256SUMS for engineering & evidence deliverables (deadlock-free batch mode)."""
import hashlib, io, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCOPES = ("config/", "evidence/", "firmware/", "hardware/", "mechanics/", "reference/")
raw = subprocess.check_output(["git", "-c", "core.quotepath=false", "ls-files", "-s", "-z"], cwd=ROOT)
entries = []
for rec in raw.decode("utf-8").split("\0"):
    if not rec:
        continue
    meta, rel = rec.split("\t", 1)
    if not rel.startswith(SCOPES):
        continue
    oid = meta.split()[1]
    entries.append((rel, oid))
entries.sort(key=lambda x: x[0])

req = ("\n".join(oid for _, oid in entries) + "\n").encode("ascii")
res = subprocess.run(["git", "cat-file", "--batch"], cwd=ROOT, input=req, capture_output=True, check=True)
buf = io.BytesIO(res.stdout)

lines = []
for rel, _ in entries:
    hdr = buf.readline().decode("ascii").strip().split()
    size = int(hdr[2])
    blob = buf.read(size)
    buf.read(1)  # trailing LF
    lines.append(f"{hashlib.sha256(blob).hexdigest()}  {rel}")
(ROOT / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print(f"[SHA256SUMS] Wrote {len(lines)} engineering-deliverable SHA256 hashes to SHA256SUMS")
