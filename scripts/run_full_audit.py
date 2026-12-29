#!/usr/bin/env python3
"""
ROBOMINI 2027 — Unified One-Command Grand Audit Runner (`scripts/run_full_audit.py`).
Verifies EVERY engineering layer from scratch (hard-fails if any required toolchain is missing):
  1. Hardware C18.1: draw.py -> reports.py (73/73 negative mutations + BFS galvanic isolation) -> c18_checks.py -> tracked boards (checked in KiCad, never replaced by placement templates)
  2. Hardware SPICE: 35 ngspice regression cases including known hazards. Device and release tests are separate.
  3. Firmware C10.3.1 Host (GCC -Werror): selftest (44k), test_safe (4.54M ticks / 40.9M assertions), test_wire.py (45k), test_c10_3_1_modules (100k fuzz + ESP32 wrapper)
  4. Firmware C10.3.1 Cortex-M3 (GNU Arm + Renode):
       - arm.sh exact build (PT_GNU_STACK RW!) -> Renode PASS (0xC010600D / 0x00000000)
       - Negative control (selftest causes[1] mutated) -> Renode FAIL CAUGHT (0xC010BAAD / 0x00000029)
       - B1 & B3 C18.1 STM32F103RC bare-metal BSP -> Renode GPIO model and RCC/AFIO write checks (0xB501600D / 0x00000000)
  5. Mechanics V2.2 + C09_v3.1: OpenCascade STEP/STL, DXF contours and board mounts, feeder stroke, gantry samples.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from audit_contracts import check_mutants, check_result, verify_files

if not __debug__:
    raise RuntimeError("Verification requires assertions. Remove -O and PYTHONOPTIMIZE.")


ROOT = Path(__file__).resolve().parents[1]
TOOLS_LOCAL = Path(os.environ["ROBOMINI_TOOLS_DIR"]) if "ROBOMINI_TOOLS_DIR" in os.environ else None

def find_tool(names, local_glob=None):
    for n in names:
        p = shutil.which(n)
        if p: return Path(p)
    if local_glob and TOOLS_LOCAL and TOOLS_LOCAL.exists():
        found = list(TOOLS_LOCAL.rglob(local_glob))
        if found: return found[0]
    return None

def run(cmd, cwd=ROOT, timeout=240, env=None, label=""):
    p = subprocess.run([str(x) for x in cmd], cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"[{label}] FAILED rc={p.returncode}\nSTDOUT:\n{p.stdout[-1500:]}\nSTDERR:\n{p.stderr[-1500:]}")
    return p.stdout

def check_host(py, gcc, env, core):
    # === 3. FIRMWARE C10.3.1 HOST ===
    print(">>> [3/6] Firmware C10.3.1 host suite (GCC -Werror: selftest, 4.54M test_safe, 45k test_wire, 100k modules)...")
    bld = ROOT / "build" / "fw"
    bld.mkdir(parents=True, exist_ok=True)
    ext = ".exe" if os.name == "nt" else ""

    run([gcc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-DRM_TEST_HOST",
         "-Ifirmware/include", "-Ifirmware/tests", "firmware/tests/selftest.c", *core, "-o", bld / f"selftest{ext}"], label="cc_selftest")
    st_out = run([bld / f"selftest{ext}"], label="run_selftest")

    run([gcc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
         "-Ifirmware/include", "-Ifirmware/tests", "firmware/tests/test_safe.c", *core, "-o", bld / f"test_safe{ext}"], label="cc_test_safe")
    ts_out = run([bld / f"test_safe{ext}"], label="run_test_safe")


    run([gcc, "-shared", "-fPIC" if os.name != "nt" else "-O2", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
         "-Ifirmware/include", "firmware/src/rm_frame.c", "-o", bld / "librm.so"], label="cc_librm")
    tw_out = run([py, "firmware/tests/test_wire.py"], env=env, label="test_wire.py")


    run([gcc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
         "-Ifirmware/include", "-Ifirmware/modules", "firmware/tests/test_c10_3_1_modules.c", *core,
         "-o", bld / f"test_modules{ext}", "-lm"], label="cc_modules")
    tm_out = run([bld / f"test_modules{ext}"], label="run_modules")
    for test in ('test_diag', 'test_capture', 'test_lut', 'test_host_tools'):
        interpreter = os.environ.get("ROBOMINI_SCI_PYTHON", py) if test == 'test_host_tools' else py
        print(run([interpreter, f"firmware/tests/{test}.py"], label=test).strip())
    mm = run([py, 'firmware/tests/mutate_modules.py'], label='module boundaries and mutations')
    if mm.splitlines()[-1:] != ['Module mutations caught: 38/38']:
        raise RuntimeError('Incomplete module mutation evidence')
    (bld / 'module_mutations.log').write_text(mm, encoding='utf-8', newline='\n')
    print(mm.splitlines()[-1])
    return {key: check_result(key, raw) for key, raw in
            [('selftest', st_out), ('test_safe', ts_out), ('test_wire', tw_out), ('modules', tm_out)]}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ci", action="store_true", help="Strict CI mode (all toolchains including ngspice, GNU Arm, and Renode are mandatory)")
    ap.add_argument("--allow-skip-renode", action="store_true", help="Local-only escape hatch to skip Renode emulation (forbidden with --ci)")
    ap.add_argument("--host-only", action="store_true", help="Run deterministic host evidence only, no full-audit claim")
    args = ap.parse_args()
    if args.host_only and (args.ci or args.allow_skip_renode):
        ap.error("--host-only is a separate local check")
    if not args.host_only:
        (ROOT / "build/full_audit_summary.json").unlink(missing_ok=True)
        print("Input SHA256SUMS", verify_files())
    if args.ci and args.allow_skip_renode:
        ap.error("--allow-skip-renode cannot be combined with --ci")

    py = Path(sys.executable)
    gcc = find_tool(["gcc"], "w64devkit/bin/gcc.exe")
    arm_cc = find_tool(["arm-none-eabi-gcc"], "arm-none-eabi-gcc.exe")
    ngspice = find_tool(["ngspice", "ngspice_con"], "ngspice_con.exe")
    renode = find_tool(["renode", "Renode"], "Renode.exe")
    assert gcc is not None, "GCC not found!"

    env = os.environ.copy()
    env["PATH"] = str(gcc.parent) + os.pathsep + env.get("PATH", "")

    core = ["firmware/src/rm_safe.c", "firmware/src/rm_frame.c", "firmware/src/rm_bridge.c"]
    run([py, 'scripts/test_audit_contracts.py'], label='negative evidence controls')
    if args.host_only:
        print(json.dumps(check_host(py, gcc, env, core), indent=2))
        return
    summary = {"hardware": {}, "spice": {}, "firmware_host": {}, "firmware_arm_renode": {}, "mechanics": {}}

    # === 1. HARDWARE C20.1 ===
    print(">>> [1/6] Hardware C20.1 schematics, BOM, ERC, 97 mutants, 4-layer PCBs & geometric DRC...")
    run([py, ROOT / "hardware/src/draw.py"], label="draw.py")
    out_rep = run([py, ROOT / "hardware/src/reports.py"], label="reports.py")
    check_mutants(out_rep, ROOT / "hardware/reports/negative_net_tests.csv")
    run([py, ROOT / "hardware/src/c18_checks.py"], label="c18_checks.py")
    # No placement generator here. It would erase routed copper before review.
    summary["hardware"] = {"status": "PASS", "mutants": "97/97"}
    print("  [PASS] Hardware C20.1-AG-ISO7740 3-board compiler + 97/97 mutants")

    # === 2. SPICE C18.1, C19, C20 and C20.1 regression suite ===
    print(">>> [2/6] Reproducing 47 SPICE scenarios including hazards & C20.1 mitigations...")
    run([py, ROOT / "hardware/spice/run_c18_1_spice_suite.py"]
        + (["--ci"] if args.ci else []) + (["--exe", ngspice] if ngspice else []), label="ngspice_suite")
    run([py, ROOT / "hardware/spice/test_spice_results.py"], label="ngspice_controls")
    report = json.loads((ROOT / 'build/spice/report.json').read_bytes())
    if report['cases'] != 47 or report['metrics']['hardware_release'] != 'HOLD':
        raise RuntimeError("incomplete fault regression")
    summary['spice'] = {k:report[k] for k in ['cases','metrics','driver','ngspice']}
    print("  Reproduced", summary['spice'])

    summary["firmware_host"] = check_host(py, gcc, env, core)
    summary['module_checks'] = ['38/38', 'diag', 'capture', 'lut', 'host_tools']
    print("  [PASS] Host 4,540,819 ticks, 40,926,450 checks, 45k wire, 100k module inputs")
    ext = ".exe" if os.name == "nt" else ""

    # === 4. FIRMWARE ARM CORTEX-M3 + RENODE EMULATION + NEGATIVE CONTROL + B1/B3 BSP ===
    if arm_cc:
        print(">>> [4/6] Cortex-M3 GNU Arm build (GNU_STACK RW) + Renode emulation (PASS, NegCtrl, B1/B3 BSP)...")
        arm_rd = arm_cc.parent / ("arm-none-eabi-readelf" + (".exe" if os.name == "nt" else ""))
        arm_bld = ROOT / "build" / "arm"
        arm_bld.mkdir(parents=True, exist_ok=True)
        flags = ["-mcpu=cortex-m3", "-mthumb", "-mfloat-abi=soft", "-std=c11", "-Os",
                 "-ffreestanding", "-fno-builtin", "-fno-tree-loop-distribute-patterns",
                 "-Wall", "-Werror", "-Wextra", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
                 "-fdata-sections", "-ffunction-sections", "-I", "firmware/include"]

        # 4A. Clean selftest ELF
        elf_pos = arm_bld / "rmcheck_pos.elf"
        run([arm_cc, *flags, "firmware/target/boot.S", "firmware/target/test_main.c", "firmware/tests/selftest.c",
             *core, "-nostdlib", f"-Wl,--gc-sections,-z,noexecstack,-Map={(arm_bld/'rmcheck_pos.map').as_posix()}",
             "-T", "firmware/target/stm32f103rc.ld", "-lgcc", "-o", elf_pos], label="arm_pos")
        ph = run([arm_rd, "-l", elf_pos], label="readelf_pos")
        assert any("GNU_STACK" in l and "RW " in l and "RWE" not in l for l in ph.splitlines()), f"GNU_STACK not RW:\n{ph}"

        # 4B. Negative control ELF (isolated temp copy of selftest.c with causes[1] mutated)
        with tempfile.TemporaryDirectory() as td:
            mut_st = Path(td) / "selftest_neg.c"
            txt = (ROOT / "firmware/tests/selftest.c").read_text(encoding="utf-8")
            mut = txt.replace("static const uint32_t causes[]={0,RM_F_OVER,", "static const uint32_t causes[]={0,RM_F_STROKE,", 1)
            assert mut != txt
            mut_st.write_text(mut, encoding="utf-8", newline="\n")
            elf_neg = arm_bld / "rmcheck_neg.elf"
            run([arm_cc, *flags, "-I", "firmware/tests", "firmware/target/boot.S", "firmware/target/test_main.c", str(mut_st),
                 *core, "-nostdlib", "-Wl,--gc-sections,-z,noexecstack",
                 "-T", "firmware/target/stm32f103rc.ld", "-lgcc", "-o", elf_neg], label="arm_neg")

        # 4C. B1 & B3 C18.1 STM32F103RC bare-metal BSP ELFs
        bsp_elves = {}
        for bid, macro in [("B1", "RM_BOARD_B1"), ("B3", "RM_BOARD_B3")]:
            eb = arm_bld / f"bsp_{bid.lower()}_c18_1.elf"
            run([arm_cc, *flags, f"-D{macro}", "-I", "hardware/reports", "-I", "firmware/bsp_stm32f103rc",
                 "firmware/target/boot.S", "firmware/bsp_stm32f103rc/bsp_c18_1.c", "firmware/tests/test_bsp_renode.c",
                 "-nostdlib", "-Wl,--gc-sections,-z,noexecstack",
                 "-T", "firmware/target/stm32f103rc.ld", "-lgcc", "-o", eb], label=f"arm_bsp_{bid}")
            bsp_elves[bid] = (eb, 0xB501600D, 0)
            # Confirm that missing APB2ENR and SWJ/remap writes really fail.
            src = (ROOT / 'firmware/bsp_stm32f103rc/bsp_c18_1.c').read_text(encoding='utf-8')
            for defect, pattern, expected in (
                ('no_rcc', r'(?m)^    RM_RCC->APB2ENR \|= \(1UL << 0\).*?;', 1 << 14),
                ('no_remap', r'(?m)^    RM_AFIO->MAPR = mapr;', 7 | (1 << 16)),
            ):
                mutant, changed = re.subn(pattern, '    (void)mapr;' if defect == 'no_remap' else '', src)
                if changed != 1:
                    raise RuntimeError(f'Missing or ambiguous BSP mutation {defect}')
                source = arm_bld / f'{bid}_{defect}.c'
                source.write_text(mutant, encoding='utf-8', newline='\n')
                elf = source.with_suffix('.elf')
                run([arm_cc, *flags, f"-D{macro}", "-I", "hardware/reports", "-I", "firmware/bsp_stm32f103rc",
                     "firmware/target/boot.S", source, "firmware/tests/test_bsp_renode.c",
                     "-nostdlib", "-Wl,--gc-sections,-z,noexecstack",
                     "-T", "firmware/target/stm32f103rc.ld", "-lgcc", "-o", elf], label=f"{bid}_{defect}")
                bsp_elves[bid + '_' + defect] = (elf, 0xB501BAAD, expected)

        if renode:
            repl = (ROOT / "firmware/target/stm32f103rct6.repl").as_posix()
            def run_renode(name, elf_p, secs):
                resc = arm_bld / f"{name}.resc"
                resc.write_text(
                    f'mach create "{name}"\n'
                    f'machine LoadPlatformDescription @{repl}\n'
                    f'sysbus LoadELF @{elf_p.as_posix()}\n'
                    f'emulation RunFor "00:00:{secs:06.3f}"\n'
                    f'sysbus ReadDoubleWord 0x20000000\n'
                    f'sysbus ReadDoubleWord 0x20000004\n'
                    f'quit\n', encoding="utf-8", newline="\n")
                ro = run([renode, "--disable-xwt", "--console", "-e", f"include @{resc.as_posix()}"], label=f"renode_{name}")
                (arm_bld / f'{name}.log').write_text(ro, encoding='utf-8', newline='\n')
                vals = [int(x, 16) for x in re.findall(r"0x[0-9A-Fa-f]{8}", ro)]
                if len(vals) < 2:
                    raise RuntimeError(f'No mailbox evidence for {name}')
                return vals[-2], vals[-1]

            w0, w1 = run_renode("pos", elf_pos, 10.0)
            assert w0 == 0xC010600D and w1 == 0, f"Renode pos failed: {hex(w0)} {hex(w1)}"
            nw0, nw1 = run_renode("neg", elf_neg, 10.0)
            assert nw0 == 0xC010BAAD and nw1 == 41, f"Renode neg failed: {hex(nw0)} {hex(nw1)}"
            bsp_res = {}
            for bid, (eb, magic, reason) in bsp_elves.items():
                bw0, bw1 = run_renode(f"bsp_{bid}", eb, 0.2)
                assert bw0 == magic and bw1 == reason, f"Renode BSP {bid} failed: {hex(bw0)} {hex(bw1)}"
                bsp_res[bid] = f"{hex(bw0)}/{hex(bw1)}"
            summary["firmware_arm_renode"] = {
                "status": "PASS", "gnu_stack_rw": True,
                "pos": f"{hex(w0)}/{hex(w1)}", "neg_ctrl": f"{hex(nw0)}/{hex(nw1)}", "bsp_registers": bsp_res,
            }
            print(f"  [PASS] Renode Cortex-M3 emulation: pos={hex(w0)}/0, neg={hex(nw0)}/{nw1}, BSP={bsp_res}, GNU_STACK=RW!")
        elif args.allow_skip_renode:
            summary["firmware_arm_renode"] = {"status": "ARM_BUILD_PASS_RENODE_SKIPPED", "gnu_stack_rw": True}
            print("  [WARN] Renode not found; skipped HIL only because --allow-skip-renode was passed.")
        else:
            raise RuntimeError("Renode is required for full audit (install Renode 1.17.1 or pass --allow-skip-renode locally)")
    else:
        raise RuntimeError("arm-none-eabi-gcc required for full audit")

    # === 5. MECHANICS & 3-WAY CROSS-DOMAIN CONSISTENCY ===
    print(">>> [5/6] Mechanics V2.2 + C09_v3.1 + C18.1 PCB M3 mounting alignment...")
    run([py, ROOT / "mechanics/scripts/verify_mech_and_c18_1_mounts.py"], label="verify_mech")
    result = run([py, 'mechanics/scripts/cad_review.py'], timeout=900, label='CAD geometry')
    print(result.splitlines()[-1])
    summary['mechanics'] = json.loads((ROOT / 'build/mechanics/summary.json').read_bytes())
    if summary['mechanics']['release'] != 'HOLD':
        raise RuntimeError('The C19 mechanical variants require physical validation')

    print(">>> [6/6] Vector SVG PCB placement renderer, 5-gate cross-domain auditor & collab bulletin sync...")
    run([py, ROOT / 'hardware/src/pcb_gen_c18_1.py'], label='read PCB and compare CPL')
    run([py, ROOT / 'hardware/src/test_pcb_read.py'],label='PCB negative controls')
    run([py, ROOT / "hardware/src/render_pcb_previews.py"], label="render_svg")
    run([py, ROOT / "scripts/cross_audit_all_domains.py"], label="cross_audit")
    run([py, ROOT / "collab/tools/sync_bulletin.py", "--check"], label="collab_bulletin")
    summary["cross_audit"] = {"status": "PASS"}
    print("  [PASS] SVG placement previews + 5-gate cross-domain/hygiene + collab bulletin sync!")

    print(run([py, 'scripts/verify_kicad.py'], timeout=900, label='KiCad 9 ERC, netlist and PCB DRC'))
    summary["kicad"] = json.loads((ROOT / 'build/eda/kicad_summary.json').read_bytes())
    print(run([py, 'hardware/src/review_pdf.py'], label='A3 PDF index, references and damaged copies'))
    summary['pdf'] = json.loads((ROOT / 'build/eda/pdf_summary.json').read_bytes())
    summary["byte_identical_files"] = verify_files()
    (ROOT / "build" / "full_audit_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("\n============================================================")
    if summary["firmware_arm_renode"].get("status") != "PASS":
        print("LOCAL AUDIT PASSED WITH --allow-skip-renode (RENODE EMULATION NOT RUN)!")
    else:
        print("REPOSITORY CHECKS PASSED. Physical release HOLD. See docs/02.")
    print("============================================================")

if __name__ == "__main__":
    main()
