# Live Status — Su

- **Last Synced from Drive**: `2026-12-27 22:15 CST` (seeded cleanly during Drive -> GitHub migration; Su owns all subsequent edits to this file).
- **Role**: LCSC component verification, derating/stock audits, motor & power-stage hardening (`A19–A22`).
- **Active IDs**: `A19–A22` (next available: `S01+`).

## Contributions Integrated in `main` (`C18.1`)
- `A19`: `EEHZK1V101XP (C454360)` locked for `B2` bulk caps (`C13/C23/C33/C43`); THT radial backup `C2938773` explicitly banned in `checknet.py` & `cross_audit_all_domains.py` after live JLCEDA Pro footprint check (`A24`).
- `A20`: `MG513 / JGB37-520` miner motor spec documented in `docs/01_WIRING_AND_OFFBOARD_POWER.md`.
- `A22`: `AO3422 (C37130, 55 V / 2.1 A)` locked for `B1/B3 Q1`; `AO3400A` explicitly rejected on `Q1` by `checknet.py`.

## Open Review Targets for Su Next Cycle
1. Double-check real-time JLCPCB SMT stock & attrition pricing for all 75 SKUs in `hardware/manufacturing/{B1,B2,B3}_C18_1_JLC_BOM.csv` prior to fab order.
