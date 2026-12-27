# 04 — Grand Audit Guide ("大审计时代" Multi-Agent & Peer Review Protocol)

This repository is structured so **any external human engineer or AI auditor (Codex, Claude, Gemini, etc.)** can clone it, reproduce every proof in one command, and try to break every layer.

## 1. One-Command Full Reproduction

```bash
python3 scripts/run_full_audit.py          # Full local audit (requires GCC, arm-none-eabi-gcc, ngspice, Renode)
python3 scripts/run_full_audit.py --ci     # Strict CI mode (requires GCC, arm-none-eabi-gcc, ngspice, Renode)
```

Individual layer commands:
- **Hardware `C18.1` compiler + 71 negative mutations + BFS galvanic isolation**:
  ```bash
  python3 hardware/src/draw.py
  python3 hardware/src/reports.py
  python3 hardware/src/c18_checks.py
  python3 hardware/src/pcb_gen_c18_1.py
  ```
- **Hardware `ngspice-41` 11-scenario suite**:
  ```bash
  python3 hardware/spice/run_c18_1_spice_suite.py
  ```
- **Firmware `C10.3.1` host + ASan/UBSan + `-fanalyzer` + 77/77 mutants + ARM15**:
  ```bash
  make -f firmware/Makefile check sanitize analyze mutants
  sh firmware/target/arm.sh
  ```
- **Mechanics `V2.2` + `C09_v3.1` + `C18.1` PCB mounting holes & 5-Gate Cross-Domain Auditor**:
  ```bash
  python3 mechanics/scripts/verify_mech_and_c18_1_mounts.py
  python3 hardware/src/render_pcb_previews.py
  python3 scripts/cross_audit_all_domains.py
  sha256sum -c SHA256SUMS
  ```

## 2. Explicit Open Audit Targets (Where We Actively Invite Counterexamples!)

1. **Final Copper Routing & Live KiCad 9 DRC**: `hardware/boards/{B1,B2,B3}/RM27_{B1,B2,B3}.kicad_pcb` (the sole ECAD SSOT — parallel `.eprj3` trees are intentionally banned by CI) currently have verified single-sided placement, 4-layer stackups, `B2` `2.5 mm` split galvanic moat planes, exact `C08.1` holes, BOM, and CPL — **final signal trace routing and live KiCad 9 DRC = 0 / Gerber export is the remaining pre-fab human step**.
2. **`B3` `FEED5` Drop Sensitivity (`firmware/src/rm_safe.c:127`)**: `C10.3` enforces strict 0 ms single-sample drop lockout once `feed_seen = true` (tested by `test_safe.c` and `77/77` mutants). Hardware bench measurement must confirm `MG90S` `1.2-1.5 A` acceleration inrush does not dip `PA5` below `2628` (`4.10 V`), or add an explicit hardware RC / agreed firmware glitch window with updated mutants.
3. **`B1/B3` `100 Ohm / 1 W` External Return Limiters (`B1 R65/R68`, `B3 R65..R68`)**: Verify with actual `DS3225` servo & `Hobbywing 30A ESC` units that `100 Ohm` on signal return introduces zero PWM jitter across full `14 A` flywheel spin-up.
4. **External Chassis / Encoder / Oscilloscope Sneak-Path Grounding (`T12`)**: Physical bench verification per `docs/01_WIRING_AND_OFFBOARD_POWER.md` (`>= 10 MOhm` between `B2 TP3` and `TP5` on assembled robot).
5. **Thermal Soak, Braking Regen (`JE01/JE02`) & Real Mechanical Friction**: Measure actual `VB` and `VM` peak overshoot under worst-case flywheel spin-down / full-speed braking regen with real motors (Issue `#10`), `AT8236` `50 mOhm` Kelvin shunt heating under `MG513/JGB37-520` 30° ramp climb, `B3` `TLV75533` junction temperature, and `C09_v3.1` printed PLA gear backlash under 100+ rapid shots.
