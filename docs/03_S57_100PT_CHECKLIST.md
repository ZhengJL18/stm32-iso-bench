# 03 — Rulebook §5.7 Hardware Bonus 100-Point Inspection Checklist (`= 10 Starting Balls`)

Per official Rulebook V1.0 §5.7 (max `100 pts` hardware bonus = `10` starting ping-pong balls):

| Bonus Item | Points | Verification Requirement | Repo Asset & Status |
| :--- | :---: | :--- | :--- |
| **Custom Main Controller PCB (`B1` / `B3`)** | `+60` | Self-designed STM32F103RCT6 mainboard, not commercial off-the-shelf dev board | `hardware/boards/{B1,B3}/` + `hardware/jlc_eda_pro/ROBOMINI2027-C181/` |
| **Custom Motor Driver PCB (`B2`)** | `+20` | Self-designed galvanically isolated 4-ch `AT8236` bridge board | `hardware/boards/B2/` + `hardware/jlc_eda_pro/ROBOMINI2027-C181/` |
| **Custom Power / Safety / Interlock Module** | `+10` | Integrated `MP2315` + `TLV75533` + `SN74LVC1G123` WDT + `SN74LVC1G74` restart latch | Integrated on `B1` & `B3` (`02_supply`, `03_interlock`, `07_permit`) |
| **MPS Sponsor Chip Bonus** | `+10` | Genuine **`MP2315GJ-Z` (`C45889`)** visibly mounted & functional on PCB | Fitted as `U2` on both `B1` & `B3` (live-verified LCSC `C45889`) |
| **TOTAL** | **`100`** | **Capped at 100 pts = 10 extra starting balls** | **All 4 categories covered** |

## Mandatory Inspection Anti-Disqualification Gates
1. **Board Silkscreen (NON-NEGOTIABLE)**: Before sending Gerbers to fab, replace `TEAM:TBC | DRAWN:TBC` on `B1`, `B2`, and `B3` silkscreen with the **exact registered Team Name, Designer Real Name, and Design Date** (visible on the assembled PCB without removing components!).
2. **Live EDA Opening at Inspection**: Judges require opening the **native Schematic & PCB project live on a laptop** (`JLCEDA Pro 4.1.117`: `hardware/jlc_eda_pro/ROBOMINI2027-C181/`, or `KiCad 9`: `hardware/boards/{B1,B2,B3}/RM27_*.kicad_pro`). Confirm all 3 boards open cleanly offline before arriving at the venue.
3. **Physical Envelope & Weight**:
   - Mining Car (`磐石-双翼 V2.2`): `< 350 x 350 x 400 mm` (CAD verified `341.0 x 265.6 x 390.3 mm`), `<= 15 kg` (`~3.1 kg`).
   - Fixed Launcher (`雷隼-MK1 V2.2 + C09_v3.1`): `< 300 x 300 x 300 mm`.
   - 3S LiPo `<= 16.8 V`, E-stop / loss-of-control cutoff `<= 0.5 s` (`437 ms` budget), feeder jam cutoff `<= 2.0 s` (`1.386 s` budget).
