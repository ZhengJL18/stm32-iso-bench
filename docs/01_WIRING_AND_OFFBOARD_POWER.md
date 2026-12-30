# 01 — Off-Board Power, Star-Ground Isolation & Wiring Specification (`C20.1 / C20.2`)

## 1. Mandatory Power & Protection BOM (Off-Board)

| Subsystem | Rating / Specification | Verified Purpose & Sizing Basis |
| :--- | :--- | :--- |
| **Battery** | 3S LiPo `2200 mAh >= 25C/30C` (`<= 12.6 V` nominal, rulebook `<= 16.8 V`) | 7-min match draw: Miner `395 mAh` (18%), Launcher `548 mAh` (25%); end-of-match `11.0 V` + `28 A` dual-2212 startup sag `>= 9.88 V` |
| **Main Fuse** | Miner `15 A` / Launcher `30 A` ATC blade fuse | Immediately after battery XT60, upstream of master disconnect |
| **Logic Branch Fuse** | `3 A` fast-acting inline fuse | Feeds `B1/B3 J10.1` (`BATT_F`) strictly upstream of contactor `K` |
| **Master Disconnect** | Physical latching E-stop (`NC` main contact + auxiliary `NC` dry contact) | Main `NC` breaks contactor coil (`J11.1 -> J11.2`); auxiliary `NC` feeds `J13.1 -> J13.3` |
| **Main Contactor `K`** | 12 V DC `30 A / 40 A` **DPDT** relay/contactor (`I_coil <= 0.25 A`) | Contact group A: NO = switched `VM` power bus, NC = `15 Ohm` dump; Contact group B: NC = `K_OPEN` dry mirror (`J13.1 -> J13.7`) |
| **Bus Dump Resistor** | **`RX24-25W-15RJ`** (`15 Ohm`, `25 W` aluminum wirewound) | At 12.6 V dissipates 10.58 W continuously. **HOLD** for heat sinking and [discharge tests](../hardware/spice/README.md). Keep off-board bus capacitance **`<= 1,500 µF`** so bus clears `< 1.0 V` (`0.279 V / 61 code`) by `130 ms` (leaving `10 ms` `bus_off_hold` before `140 ms`); legacy `2,756 µF` leaves `1.12 V` at `140 ms` and fails. |
| **High-Torque Servo BECs** | Independent switched `6 V / >= 5 A` BEC per `DS3225` (`B1 J15 LIFT`, `B1 J18 AUX`, `B3 J15 YAW`, `B3 J16 PITCH`) | Fed downstream of contactor `K` NO contact. Under `C20.1`, connect **all 3 wires (`1 SIG_ISO \| 2 EXT_BEC \| 3 EXT_GND`)** to each isolated `PH-03` header (pin 2 powers the `LTV-356T-B` collector via `470 Ohm` — leaving pin 2 open disables PWM output). **NEVER** tie 6 V BEC `+` or `GND` to controller rails (`V5M`/`V5L`/`V33`/`GND`) or parallel across channels. |
| **Switched `V5M` BEC** | `5 V / >= 3 A` BEC downstream of contactor `K` -> `J14.1` (`BEC_F`) | Powers ONLY `B1` wing `MG90S` (`J16/J17`) and `B3` feeder `MG90S` (`J19` via `Q5`) |
| **Miner Motors (`A20`)** | 4× `MG513 / JGB37-520` (`12 V` Hall encoder, `1:30` or `1:50`) | Verified mechanical & `AT8236` current margin |

## 2. `C20.1 / C20.2` Galvanic & Ground-Return Isolation Rules (T12 and external actuator isolation)

1. **`B2` Strict Two-Domain Isolation**:
   - `B1 J24 <-> B2 J1` (`PHD-14`, pin-for-pin): carries ONLY `V33_CTRL`, `4x GND_CTRL`, `8x` mutually-exclusive `(IN1, IN2)`, and `RUN_HW`.
   - `B2 J2` (`VH-02`): carries switched `3S VM` (pin 1) and **`PGND`** (pin 2).
   - **ZERO ohmic bridge** between `GND_CTRL` (`TP3`) and `PGND` (`TP5`) on `B2` (`>= 3.0 mm` four-layer copper-free strip, x = 16.5–19.5 mm; routed `C20.1 B2` preserves `3.10 mm` projected gap between copper domains. No insulation rating is claimed).
   - **Off-board sneak-path check (MANDATORY before power-on!)**: Codex `return_path.py` proved that even with an isolated `B2`, an accidental `0.10 Ohm` chassis/encoder-shell/BEC/oscilloscope ground clip bridging `B1 GND` to `B2 PGND` diverts **`7.307 A`** when `J2.2` opens! Disconnect battery star ground and confirm **`>= 10 MOhm`** DC resistance between `B2 TP3 (GND_CTRL)` and `B2 TP5 (PGND)` after attaching encoders, motor housings, standoffs, and BECs!
2. **`B1/B3` Isolated 3-Pin External ESC & High-Torque Servo Channels (`C20.1`, supersedes legacy `100 Ohm / 1 W` limiters)**:
   - All 6 external actuator ports (`B1 J15 LIFT`, `J18 AUX`; `B3 J15 YAW`, `J16 PITCH`, `J17 ESC_L`, `J18 ESC_R`) use independent 3-pin isolated domains (`>= 1.60 mm` 4-layer copper moats) replacing the legacy `C18.1` `100 Ohm / 1 W` signal-return resistors:
     - **6 V High-Torque Servos (`4x`: `B1 J15/J18`, `B3 J15/J16`)**: `LTV-356T-B` shallow-saturation optocouplers (`680R / 470R / 1k` -> `3.82 V @ 6 V/10k`, `4.49 V @ 6.8 V`) on **JST PH-3 (`C131339`)** headers (`1 *_ISO | 2 *_BEC | 3 *_GND`). All 3 wires from each channel's dedicated 6 V BEC must connect to its own isolated `PH-03` header.
     - **5 V Brushless ESCs (`2x`: `B3 J17/J18`)**: `ISO6720FBDR (C5216416)` default-LOW digital isolators (`< 1.3 nA` open-GND reverse current) on **JST ZH-3 (`C158001`)** headers (`1 ESC_*_ISO | 2 ESC_*_BEC | 3 ESC_*_GND`). **Mandatory `C20.1` ESC redline**: use **5 V BEC (`<= 5.5 V`)** ESCs with **all 3 wires connected** — **NEVER cut the red wire**, **NEVER use OPTO or 6 V BEC ESCs**, and **NEVER tie `ESC_L_BEC/GND` to `ESC_R_BEC/GND`** off-board!
   - **Connector Keying Warning (`Su A31`)**: On `B3`, both `J15/J16` (6 V isolated servo ports) and `J4/J5` (3.3 V UART ports) use **3-pin PH-03** footprints — color-code and label harnesses before plugging to prevent 6 V back-plugging into 3.3 V UART pins!
   - **NEVER tie external 6 V servo BEC or 5 V ESC BEC rails to `B1/B3` controller rails (`V5M`/`V5L`/`V33`/`GND`) or bridge between isolated ports**; verify `>= 10 MOhm` between each isolated port and controller `GND` before power-on. See [Gate 0–4](02_BRINGUP_AND_BENCH_GATES.md).
3. **Never tie PCB mounting holes (`H1..H4`, NPTH 3.4 mm) to metal standoffs bridging power & logic frames**. Use nylon spacers or verify isolated wood/FR4 plates.
