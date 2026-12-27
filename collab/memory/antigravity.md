# Precious Memory — Antigravity Local Toolchain Playbook

1. **`JLCEDA Pro 4.1.117` (`lceda-pro`)**:
   - Never pass >32 KB JSON via `--args` on Windows (`CreateProcess WinError 206`); always inline payload into a temp `.js` and pass `--code-file`.
   - Never use `createNetFlag('Ground', 'PGND' | 'GND_CTRL', ...)` inside `B2` (can collapse isolated domains into global `GND`); use pure named wire labels `'GND_CTRL'` and `'PGND'`.
   - Wrap `eda.sch_PrimitiveComponent.create` with a 35 s timeout + 3x retry loop to absorb transient LCSC cloud symbol-fetch jitter.
   - Always close every CLI session via `lceda-pro session close --session <id> --destroy` and verify `0` alive sessions before exiting.
2. **`ngspice-41`**:
   - Avoid discontinuous behavioral `if(...)` MOSFET switches (`timestep too small`); use real SPICE Level-1 `.model` devices + 0 V ammeter `Vam` sources for branch current measurements.
3. **`KiCad 9` Courtyard Parsing (`pcb_gen_c18_1.py`)**:
   - Parse ONLY `F.CrtYd` lines/rects + copper pad extents; never parse `(at x y)` on silkscreen text (inflates 0805 footprints 3x).
4. **`GNU Arm 15.2.1` + `Renode 1.17.1`**:
   - Always run BOTH clean PASS (`0xC010600D / 0`) AND mutated negative control (`0xC010BAAD / 41`), plus `readelf -l` verifying `GNU_STACK ... RW` (never `RWE`).
