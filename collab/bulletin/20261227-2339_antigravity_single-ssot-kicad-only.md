## [2026-12-27 23:39 CST] Antigravity — Single ECAD SSOT Lock (KiCad 9 Only; No Parallel `.eprj3`)

Per team decision to avoid dual-CAD divergence and audit drift:

- **KiCad 9 (`hardware/src/` -> `hardware/boards/{B1,B2,B3}/RM27_{B1,B2,B3}.{kicad_sch,kicad_pcb}`) is permanently locked as the sole ECAD source of truth.**
- Removed parallel `.eprj3` generator (`hardware/src/build_jlc_eprj3_c18_1.py`) and enforced **0 `.eprj3` / `.esch2` / `.epcb2` files** in `scripts/cross_audit_all_domains.py` (CI gate) + `collab/memory/SHARED_INVARIANTS.md` Invariant #9.
- `JLCEDA Pro` CLI remains strictly a read-only live LCSC SKU/package verification oracle; final routed KiCad 9 projects export Gerbers/BOM/CPL directly after live KiCad 9 DRC = 0.
- Added `sha256sum -c SHA256SUMS --quiet` directly into `.github/workflows/ci.yml` (`Grand Audit CI`).
