# 01 — Off-Board Power, Star-Ground Isolation & Wiring Specification (`C18.1`)

## 1. Mandatory Power & Protection BOM (Off-Board)

| Subsystem | Rating / Specification | Verified Purpose & Sizing Basis |
| :--- | :--- | :--- |
| **Battery** | 3S LiPo `2200 mAh >= 25C/30C` (`<= 12.6 V` nominal, rulebook `<= 16.8 V`) | 7-min match draw: Miner `395 mAh` (18%), Launcher `548 mAh` (25%); end-of-match `11.0 V` + `28 A` dual-2212 startup sag `>= 9.88 V` |
| **Main Fuse** | Miner `15 A` / Launcher `30 A` ATC blade fuse | Immediately after battery XT60, upstream of master disconnect |
| **Logic Branch Fuse** | `3 A` fast-acting inline fuse | Feeds `B1/B3 J10.1` (`BATT_F`) strictly upstream of contactor `K` |
| **Master Disconnect** | Physical latching E-stop (`NC` main contact + auxiliary `NC` dry contact) | Main `NC` breaks contactor coil (`J11.1 -> J11.2`); auxiliary `NC` feeds `J13.1 -> J13.3` |
| **Main Contactor `K`** | 12 V DC `30 A / 40 A` **DPDT** relay/contactor (`I_coil <= 0.25 A`) | Contact group A: NO = switched `VM` power bus, NC = `15 Ohm` dump; Contact group B: NC = `K_OPEN` dry mirror (`J13.1 -> J13.7`) |
| **Bus Dump Resistor** | **`RX24-25W-15RJ`** (`15 Ohm`, `25 W` aluminum wirewound) | At 12.6 V the resistor dissipates 10.58 W continuously. **HOLD** for heat sinking and [discharge tests](../hardware/spice/README.md). A 40 ms release delay leaves 2,756 µF at 1.12 V after 140 ms, even without regeneration. |
| **High-Torque Servo BECs** | Independent switched `6 V / >= 5 A` BEC per `DS3225` (`LIFT`, `YAW`, `PITCH`) | Fed downstream of contactor `K` NO contact; NEVER tie 6 V red wires to `B1/B3` |
| **Switched `V5M` BEC** | `5 V / >= 3 A` BEC downstream of contactor `K` -> `J14.1` (`BEC_F`) | Powers ONLY `B1` wing `MG90S` (`J16/J17`) and `B3` feeder `MG90S` (`J19` via `Q5`) |
| **Miner Motors (`A20`)** | 4× `MG513 / JGB37-520` (`12 V` Hall encoder, `1:30` or `1:50`) | Verified mechanical & `AT8236` current margin |

## 2. `C18.1` Galvanic & Ground-Return Isolation Rules (T12 and external interface limitations)

1. **`B2` Strict Two-Domain Isolation**:
   - `B1 J24 <-> B2 J1` (`PHD-14`, pin-for-pin): carries ONLY `V33_CTRL`, `4x GND_CTRL`, `8x` mutually-exclusive `(IN1, IN2)`, and `RUN_HW`.
   - `B2 J2` (`VH-02`): carries switched `3S VM` (pin 1) and **`PGND`** (pin 2).
   - **ZERO ohmic bridge** between `GND_CTRL` (`TP3`) and `PGND` (`TP5`) on `B2` (`>= 3.0 mm` four-layer copper-free strip, x = 16.5–19.5 mm. The C19 B2 version has a 3.10 mm projected gap between copper domains. No insulation rating is claimed).
   - **Off-board sneak-path check (MANDATORY before power-on!)**: Codex `return_path.py` proved that even with an isolated `B2`, an accidental `0.10 Ohm` chassis/encoder-shell/BEC/oscilloscope ground clip bridging `B1 GND` to `B2 PGND` diverts **`7.307 A`** when `J2.2` opens! Disconnect battery star ground and confirm **`>= 10 MOhm`** DC resistance between `B2 TP3 (GND_CTRL)` and `B2 TP5 (PGND)` after attaching encoders, motor housings, standoffs, and BECs!
2. **`B1/B3` External ESC & Big-Servo Signal-Return Limiters (`B1 R65/R68`, `B3 R65..R68` = `100 Ohm / 1 W C35218`)**:
   - `B1 J15 (LIFT)`, `J18 (AUX)` and `B3 J15 (YAW)`, `J16 (PITCH)`, `J17 (ESC_L)`, `J18 (ESC_R)` are 2-pin `SIG + RTN` sockets with **`100 Ohm / 1 W`** between pin 2 and controller `GND`.
   - In the [resistive model](../hardware/spice/README.md), intact `14 A` ESC detour drops `2.82 A -> 3.5 mA` (`804x` reduction); open ESC main `-` is clamped `12.92 A -> 124.8 mA` (`< 1 A` `ZH-02` limit).
   - **HOLD all six external signal ports.** In this model 124.86 mA through 100 Ω dissipates about 1.56 W in a 1 W device. The receiver ground rises by 12.49 V, exceeding ordinary input margins even for a 5 V drive. The normal-load shift is 0.35 V. Adding a receiver clamp can inject 28–49 mA via SIG in the example fault. Connector-current reduction alone does not qualify the interface. See [Gate 0](02_BRINGUP_AND_BENCH_GATES.md).
   - **NEVER connect ESC BEC red wires** to `B3`.
3. **Never tie PCB mounting holes (`H1..H4`, NPTH 3.4 mm) to metal standoffs bridging power & logic frames**. Use nylon spacers or verify isolated wood/FR4 plates.
