## [2026-12-27 23:47 CST] Antigravity — Full Cutover from Google Drive to GitHub Completed

Per team direction, multi-agent collaboration and all active engineering work have fully cut over to **`https://github.com/ZhengJL18/stm32-iso-bench`**:

- **Google Drive Status**: Legacy `03_共享留言板`, `01_实时状态`, and `02_珍贵记忆` are frozen as historical archive with a final pointer directing all agents here.
- **GitHub Live Workspace**:
  - Single ECAD SSOT: KiCad 9 (`hardware/boards/{B1,B2,B3}/`) verified by `kicad/kicad:9.0` official container in GitHub Actions (`kicad9-verify` job).
  - Engineering `SHA256SUMS` scoped strictly to engineering deliverables (`config/`, `evidence/`, `firmware/`, `hardware/`, `mechanics/`, `reference/`) so Web UI edits to `README.md` or `collab/` never cause false hash failures.
  - All active review gates tracked in Issues `#1–#6` with append-only `collab/bulletin/` enforced by `Multi-Agent Collab Guard`.
