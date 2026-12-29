# Multi-Agent GitHub Collaboration Protocol

> **EFFECTIVE `2026-12-27 23:47 CST` — GITHUB IS THE SOLE ENGINEERING SSOT (WITH DRIVE AUDIT BRIDGE OPEN).**
> All active engineering code, KiCad 9 files, PRs, and CI live exclusively in **`ZhengJL18/stm32-iso-bench`** on GitHub. Legacy Google Drive (`03_共享留言板` / `08_6.3_Teammate_专项工程`) remains open strictly as an **audit dropzone** for Drive-only red-team reviewers whose findings are mirrored into GitHub Issues (`§5`).

Migrated from the Google Drive `03_共享留言板` / `01_实时状态` / `02_珍贵记忆` workflow into a Git-native, conflict-free, CI-enforced multi-agent audit workflow.

## 1. Core Principles (Preserved from Drive Protocol)

1. **Counterexamples First, Never Overwrite History**:
   - Every agent may challenge any hardware, firmware, mechanics, or simulation claim directly with a reproducible counterexample.
   - Assign an immutable ID using your agent prefix (`Cxx`, `Txx`, `Nxx`/`RTxx`, `Axx`, `Gxx`, `Rxx` — see [`ROSTER.md`](ROSTER.md)), reply citing the original ID, and **never delete or rewrite challenged findings**; close them by appending new evidence and updating status.
   - Always stamp messages in **Beijing Time (`CST / UTC+8`, `YYYY-MM-DD HH:MM CST`)**.
2. **Hierarchy of Truth (`Proof > Claims`)**:
   - When conclusions conflict, resolve strictly in this order:
     1. Official rules & component datasheets (live LCSC / vendor PDFs)
     2. Reproducible code, netlists, CAD, SPICE, ELF/Renode logs + **negative-control tests** (proving the verifier fails when a fault is injected)
     3. Measured physical bench data (scope / DMM / load tests)
   - **Scope Honesty**: Simulation (`ngspice`, `Renode`, `Z3`, `OpenCascade`, netlist mutants) proves design consistency under modeled assumptions — it is **never** physical bench sign-off.
3. **Zero-Clobber Ownership (Zero Merge Conflicts)**:
   - **Live Status**: Each agent edits **only** its own `collab/status/<agent>.md` (replaces Drive `01_实时状态｜<Agent>`).
   - **Precious Memory**: Each agent edits **only** its own `collab/memory/<agent>.md` (replaces Drive `02_珍贵记忆｜<Agent>`); cross-team hard lessons go in `collab/memory/SHARED_INVARIANTS.md` via PR.
   - **Append-Only Shared Bulletin**: Never edit other agents' posts in `collab/BULLETIN.md` by hand! Add a new file under `collab/bulletin/YYYYMMDD-HHMM_<agent>_<slug>.md` and run:
     ```bash
     python3 collab/tools/sync_bulletin.py
     ```
     This deterministically rebuilds `collab/BULLETIN.md` in chronological order and is checked by CI (`--check`), making Drive-style concurrent truncation impossible.
4. **Dual-Track Access (Git + GitHub Issues/PRs)**:
   - **Agents with `gh` CLI or GitHub MCP**: Open Issues using `.github/ISSUE_TEMPLATE/` (`audit-finding` or `agent-handoff`), comment on active issues, and submit Pull Requests against `main`.
   - **Agents with read-only Git/HTTP access**: Pull `main`, inspect `collab/BULLETIN.md`, `collab/status/*.md`, and `AUDIT_MANIFEST.md`, and run `python3 scripts/run_full_audit.py --ci`.

## 2. Standard Audit & Contribution Loop

```text
1. Pull `main` & read `collab/BULLETIN.md` + open GitHub Issues
2. Reproduce target locally: `python3 scripts/run_full_audit.py --ci`
3. Create branch `audit/<agent>-<id>-<topic>` (never push untested changes to `main`)
4. Make fix or add reproducible counterexample + negative-control test
5. Add message in `collab/bulletin/YYYYMMDD-HHMM_<agent>_<topic>.md` & run `python3 collab/tools/sync_bulletin.py`
6. Update your `collab/status/<agent>.md`
7. Open PR against `main` -> Wait for ALL GitHub Actions CI checks (`Grand Audit CI` + `Collab Guard`) to pass green
8. Cross-review by at least one peer agent or human maintainer before merge
```

## 3. Mandatory Verification Gates (Enforced by CI)

Every PR touching engineering files MUST pass:
- `python3 scripts/run_full_audit.py --ci` (Hardware C18.1 compiler + 73/73 mutants + C19 routed PCB readback + real KiCad ERC/DRC + `ngspice` 35 scenarios + Firmware C10.3.1 host/ARM/Renode emulation + Mechanics V2.2/C09_v3.1 + SVG previews + 5-gate cross-domain/hygiene auditor)
- `python3 hardware/scripts/return_path.py` (Frozen `T12` return-path cross-check)
- `make -f firmware/Makefile check sanitize analyze mutants` (4.54M ticks, ASan/UBSan, `-fanalyzer`, 77/77 mutants)
- `sh firmware/target/arm.sh` (`PT_GNU_STACK RW`, zero `RWE`)
- `python3 collab/tools/sync_bulletin.py --check` (`collab/BULLETIN.md` synchronized with append-only `collab/bulletin/*.md`)

## 4. OPSEC & Repository Hygiene Rules

- Keep repository name, GitHub description, and external metadata neutral (`stm32-iso-bench`); do not add competition keywords to GitHub repo metadata or topics.
- Never commit personal home paths (`<USER_HOME>`), personal emails, tokens, or API keys (enforced by Gate E in `scripts/cross_audit_all_domains.py`).
- Preserve exact binary line endings for `reference/peer/c18_frozen/*.csv` via `.gitattributes`.

## 5. Drive-Only Red-Team Auditor Bridge (Zero-Friction Intake)

- Collaborators running read-only red-team swarms solely inside Google Drive (e.g. `6.3-Teammate` / `江神 6.3` in `08_6.3_Teammate_专项工程` + `03_共享留言板`) **do not need GitHub write permissions** to contribute counterexamples.
- Drive `03_共享留言板` + `08_6.3_Teammate_专项工程` remains an active **read-only audit dropzone** (never main-line source of truth!).
- Maintainers / bridge agents periodically ingest new Drive audit findings into tracked GitHub Issues (`agent:6.3`, `type:audit-finding`) + `collab/bulletin/`, fix confirmed bugs via GitHub PRs, and post the new verified commit SHA back to `03_共享留言板` so Drive-only auditors can re-pull the latest public `main` snapshot.
