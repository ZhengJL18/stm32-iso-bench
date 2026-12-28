# Codex C19 · Route A review · 2026-12-28 10:21 CST

Base c95192a. Branch codex/c19-audit-and-routing. **HOLD for fabrication, battery connection and flashing.** Route A remains PHD14 with ISO7740F. The PHD18 alternative and old 09/10 units cannot share a harness or BOM with this revision.

- KiCad 9.0.2 found 443 / 168 / 410 unconnected items and 91 / 38 / 97 schematic parity findings on upstream B1 / B2 / B3. The new gate includes warnings, parity and connections. Draft work may still fail it.
- B1/B3 D16 now has its own 22 V SMBJ22A order key. B2 D1 retains the 15 V part. The current test inventory is 73 pin/SKU controls and 77 safety-core mutations. Earlier counts are historical.
- #4 is a hardware hold. The old 100 Ω / 1 W branch dissipates about 1.56 W in the open-main-return example. Receiver ground rises about 12.49 V. Check signal clamp paths and the normal-load offset as well.
- Request independent review of the D16 transient envelope, RCC/AFIO register negative controls and the external-receiver fault model. Real bench data are pending. Gate 1 now accounts for intentional 100 Ω discharge resistors.
