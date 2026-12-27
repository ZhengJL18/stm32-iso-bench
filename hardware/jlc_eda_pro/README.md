# Native JLCEDA Pro 4.1.117 Project (`ROBOMINI2027-C181.eprj3`)

This directory contains the native **JLCEDA Pro (嘉立创EDA专业版) v4.1.117** 3-board project generated directly from the authoritative `C18.1` manifests (`hardware/reports/{B1,B2,B3}.json`) using live official LCSC system-library devices (with full IPC footprints & 3D models) and verified via `lceda-pro format validate` (`0` errors).

## Boards Included
1. **`B1_Miner_Controller`** (`80 x 60 mm`, C08.1 M3 holes `(20,10)(60,10)(20,50)(60,50)`, `R=4 mm` keepouts, §5.7 silkscreen)
2. **`B2_Isolated_Driver`** (`70 x 50 mm`, C08.1 M3 holes `(8,5)(62,5)(8,45)(62,45)`, **`2.5 mm` galvanic isolation moat** marked on silkscreen separating `CTRL` and `PWR` domains, `2x ISO7740FDBQR (C544482)` + `LTV-356T-B (C10804)` + `TPS70933DBVR (C89347)`)
3. **`B3_Station_Controller`** (`80 x 60 mm`, C08.1 M3 asymmetric holes `(9,23)(61,23)(9,51)(61,51)`, `R=4 mm` keepouts, §5.7 silkscreen)

## Pre-Fab Workflow & §5.7 Live Inspection
1. Open `ROBOMINI2027-C181/ROBOMINI2027-C181.eprj3` directly in **JLCEDA Pro 4.1.117+** (works 100% offline for Rulebook §5.7 live inspection!).
2. Replace `TEAM:TBC | DRAWN:TBC` silkscreen banners with official team & designer names.
3. Complete final 4-layer signal routing & run live **Design -> Check DRC** (`0` errors, `0` unrouted nets; keep `B2` moat `x in [16.5, 19.5] mm` completely copper-free across all 4 layers!).
4. Export final production Gerbers directly from JLCEDA Pro (or KiCad 9 from `hardware/boards/`) paired with `hardware/manufacturing/{B1,B2,B3}_C18_1_JLC_BOM.csv`.
