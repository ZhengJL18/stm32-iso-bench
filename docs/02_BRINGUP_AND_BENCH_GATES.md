# 02 — Phased Hardware Bring-Up & Bench Acceptance Gates

> **HARD ENGINEERING BOUNDARY**: Simulation (`ngspice-41`, `Renode 1.17.1`, `Z3`, `OpenCascade`, `68/68` netlist mutants) proves design consistency under modeled assumptions—it is **NOT** hardware sign-off. Every gate below MUST pass sequentially with measured scope/DMM logs before any battery power or arena run.

## Gate 0 — Pre-Fab Sign-Off (Before Ordering PCBs)
- [ ] Complete final signal trace routing on the sole ECAD SSOT `hardware/boards/{B1,B2,B3}/RM27_{B1,B2,B3}.kicad_pcb` and run live **KiCad 9 DRC = 0 errors / 0 unrouted nets** before generating Gerbers (never maintain a parallel `.eprj3` branch).
- [ ] Replace silkscreen placeholders `TEAM:TBC` / `DRAWN:TBC` with official team name, designer name, and date (§5.7).
- [ ] Verify BOM order lines lock **exact default-LOW `ISO7740FDBQR (C544482)`** (NEVER default-HIGH!), **`AO3422 (C37130)`** for `B1/B3 Q1`, and **SMD `EEHZK1V101XP (C454360)`** (NEVER THT `C2938773`!).

## Gate 1 — Power-Off Continuity & Isolation (0 V, Battery Disconnected)
- [ ] Confirm `>= 10 kOhm` between `VB/GND`, `V5L/GND`, `V33/GND`, `V5M/GND`, `VM/PGND`, `V33_ISO/PGND`.
- [ ] **`B2` Galvanic Moat Gate**: Measure `TP3 (GND_CTRL)` to `TP5 (PGND)` -> MUST be **`>= 10 MOhm`** (both bare board and fully wired on chassis with battery star-point lifted).
- [ ] Confirm `B1 J13` dry-contact returns (`3/5/7`) have zero adjacent-pin shorts to `2/4/6 (GND)` and `1 (TEST_SRC)`.

## Gate 2 — Logic Rail Injection (`R21` Open, Current-Limited `5.0 V / 0.25 A` at `J12`)
- [ ] Remove `R21 (0 Ohm 1206)`. Inject `5.00 V / 250 mA` at `J12`.
- [ ] Measure `TP2 (V33) = 3.30 V +/- 2%`, `I_logic < 80 mA`.
- [ ] Flash `C10.3.1` diagnostic build via SWD (`J1`, `VTref` only, NEVER power from ST-Link!). Verify `8 MHz` HSE startup, `AFIO_MAPR SWJ_CFG=010`, and `32 B` CRC16 telemetry stream (`firmware/host/rm_bringup_cli.py`).
- [ ] Measure `U4 (SN74LVC1G123)` actual watchdog timeout `t_w` across `V33` and temperature: MUST lie inside **`[60, 140] ms`**!

## Gate 3 — `MP2315` Buck & Contactor Interlock (Current-Limited `12.6 V / 0.5 A` Bench Supply)
- [ ] Refit `R21`. Power `J10` (`BATT_F`) with `12.6 V / 0.5 A` bench supply (motors & `VM` disconnected).
- [ ] Verify `TP1 (REG5) = 5.00 V +/- 3%`, `U12` opto `COIL_OK` high only when latching E-stop `NC` closed.
- [ ] **Restart-Latch Proof (`U10 SN74LVC1G74`)**: Open & re-close E-stop/key without issuing `ARM_STB` -> `TP7 (RUN_LOCAL)` MUST stay `0.0 V`!
- [ ] **Short-Ground-Spring Scope Check on `Q1 (AO3422 55 V)` Drain**: Trigger contactor release and measure peak `V_DS(Q1)` with short ground spring -> MUST be `< 35 V` (`20 V+` margin below `55 V`!).

## Gate 4 — Isolated `B2` & `B3` Feeder Bench Qualification (Wheels Lifted / No Propellers!)
- [ ] **`B2` Unpowered-`B1` Fail-Safe Proof**: Hold `B1` OFF (`V33_CTRL = 0 V`) while applying `12.6 V / 1 A` to `B2 J2 (VM/PGND)`: confirm `TP6 (V33_ISO) = 3.30 V`, `TP4 (ISO_EN) = 0.00 V`, all 8 `AT8236` `IN1/IN2 = 0.00 V`, zero wheel twitch!
- [ ] **`B2` Contactor-Open Collapse**: Open `K` -> scope `TP1 (VM)` and `TP6 (V33_ISO)` falling `< 1.0 V` in `< 25 ms` (contract `<= 140 ms`!).
- [ ] **`B3` `FEED5` Scope Check**: Trigger single `MG90S` stroke under load; inspect `TP12 (FEED5)` and `PA5 (FEED_ADC)` during `MG90S` startup surge (`1.2-1.5 A`) to verify `FEED5` stays `>= 4.10 V` (`>= 2628` ADC) without transient dip tripping `RM_F_FEED`, and falls `<= 0.95 V` within `90 ms` after cut!
- [ ] **`B3` Dual-Flywheel Coast & Stall**: Verify optical `TACH_L/TACH_R` coast-down detection (`>= 2.0 s` quiet before re-arm) and jam current cutoff `<= 1.386 s` (rulebook `<= 2.0 s`).

## Gate 5 — Full Loss-of-Control Timing & Calibration
- [ ] Cut RC transmitter while driving/spinning -> measure actual end-to-end loss-of-control cutoff to contactor open + bus `< 1.0 V`: MUST be **`<= 437 ms`** (rulebook hard redline **`<= 500 ms`**!).
- [ ] Run `firmware/host/bench_calibrate_launcher.py` (3-param identifiable fit, `cond(J) = 32.6`) on 9–15 physical test shots to tune `v0` & pitch offset before match.
