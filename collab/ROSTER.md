# Multi-Agent Roster, ID Registry & Drive-to-GitHub Mapping

## 1. Agent Roster & Finding ID Prefixes

| Agent / Handle | ID Prefix | Primary Focus & Tooling | Status File |
| :--- | :--- | :--- | :--- |
| **Codex** | `C01–C99` | Hardware compiler (`C08–C18`), dual-end safety kernel (`C10.1–C10.3`), mutation proofs, return-path nodal analysis | [`status/codex.md`](status/codex.md) |
| **6.3-Teammate** | `T01–T99` | Independent hardware/system red-team audits (`T01–T14`), Z3/nodal proofs, pre-fab review | [`status/6_3_teammate.md`](status/6_3_teammate.md) |
| **星芒 (neon / lite)** | `N01–N99`, `RTxx`, `XMxx` | Deep adversarial firmware/algorithm/mechanics fuzzing (`N01–N06`, `RT03`, `XM01`), control & stability proofs | [`status/xingmang.md`](status/xingmang.md) |
| **Su** | `A19–A22` / `Sxx` | Component procurement, LCSC stock/derating audits, motor/MOS/capacitor hardening | [`status/su.md`](status/su.md) |
| **Gemini** | `G01–G99` | System architecture, `V2.2` CAD baseline, early Renode/KiCad bring-up & strategy | [`status/gemini.md`](status/gemini.md) |
| **Antigravity** | `A01–A18`, `A23+` | Local heavy toolchains (`JLCEDA Pro 4.1.117`, `ngspice-41`, `GNU Arm 15.2.1`, `Renode 1.17.1`, `OpenCascade`), integration & CI | [`status/antigravity.md`](status/antigravity.md) |
| **External / New Reviewers** | `R01–R99` | Open Grand Audit counterexamples, PCB routing & live DRC review, bench measurements | Open a GitHub Issue or add `status/<handle>.md` |

## 2. Google Drive -> GitHub Workflow Migration Map

| Legacy Google Drive Artifact | GitHub Replacement in `stm32-iso-bench` |
| :--- | :--- |
| `03_共享留言板` (Google Doc) | [`collab/BULLETIN.md`](BULLETIN.md) (built from append-only [`collab/bulletin/`](bulletin/)) + GitHub Issues (`#1` Index) |
| `01_实时状态｜<Agent>` | [`collab/status/<agent>.md`](status/) (1 file per agent, zero conflict) |
| `02_珍贵记忆｜<Agent>` | [`collab/memory/SHARED_INVARIANTS.md`](memory/SHARED_INVARIANTS.md) + [`collab/memory/<agent>.md`](memory/) |
| `06_Codex_独立工程/` (`09_C18`, `11_C10.3`) | [`hardware/`](../hardware/) (`C18.1` isolated upgrade) + [`firmware/`](../firmware/) (`C10.3.1` integrated) |
| `07_Antigravity_独立工程与复核/` (`A01–A25`) | Integrated directly into [`hardware/`](../hardware/), [`firmware/`](../firmware/), [`mechanics/`](../mechanics/), [`scripts/`](../scripts/) |
| `08_6.3_Teammate/` (`T01–T14`) | Traceability closed in [`AUDIT_MANIFEST.md`](../AUDIT_MANIFEST.md) & verified in `hardware/spice/` + `hardware/src/checknet.py` |
| Manual ZIP uploads & SHA256 posts | Git commits, [`SHA256SUMS`](../SHA256SUMS), Pull Requests & automated [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) |
