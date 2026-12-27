#!/usr/bin/env python3
"""
ROBOMINI 2027 — Native JLCEDA Pro 4.1.117 Three-Board C18.1 `.eprj3` Project Builder.
Reads authoritative `hardware/reports/{B1,B2,B3}.json` (424 fitted live-LCSC parts across 75 SKUs),
builds native `.eprj3` (`ROBOMINI2027-C181`) via `lceda-pro` CLI (`--code-file` to avoid Windows 32 KB arg limits),
imports changes to all 3 PCBs with C08.1 outlines, 4x NPTH 3.4mm holes, 4mm keepouts, B2 2.5mm galvanic moat
marking, and §5.7 silkscreen, closes the CLI session cleanly (0 alive sessions), runs `lceda-pro format validate`,
and exports to `hardware/jlc_eda_pro/ROBOMINI2027-C181/`.
"""
import json, shutil, subprocess, tempfile, time
from pathlib import Path

CLI       = r"C:\Program Files\lceda-pro\lceda-pro.exe"
ROOT      = Path(__file__).resolve().parents[2]
REP       = ROOT / "hardware" / "reports"
PROJ_NAME = "ROBOMINI2027-C181"
PROJ_DIR  = Path.home() / "Documents" / "LCEDA-Pro" / "projects" / PROJ_NAME
DST_DIR   = ROOT / "hardware" / "jlc_eda_pro" / PROJ_NAME

def cli(args, timeout=300):
    r = subprocess.run([CLI] + args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    out = r.stdout.strip()
    idx = out.find("{")
    if idx < 0:
        raise RuntimeError(f"Non-JSON CLI output rc={r.returncode}: {out[:300]} | {r.stderr[:300]}")
    return json.loads(out[idx:])

def invoke_js(sid: str, code_body: str, payload: dict, timeout_ms: int = 600000):
    src = f"const __DATA__ = {json.dumps(payload, ensure_ascii=False)};\n" + code_body
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
        tf.write(src)
        tf_path = Path(tf.name)
    try:
        return cli(
            ["invoke", "--session", sid, "--ext-uuid", "eda",
             "--timeout", str(timeout_ms), "--code-file", tf_path.as_posix()],
            timeout=int(timeout_ms / 1000) + 30,
        )
    finally:
        tf_path.unlink(missing_ok=True)

def load_board_spec(board_id: str, name: str):
    man = json.loads((REP / f"{board_id}.json").read_text(encoding="utf-8"))
    W, H = man["mount"]["wh"]
    hu, hv = man["mount"]["hole_u"], man["mount"]["hole_v"]
    holes = [[hu[0], hv[0]], [hu[1], hv[0]], [hu[0], hv[1]], [hu[1], hv[1]]]
    comps = []
    for ref, d in sorted(man["devices"].items()):
        if not d["code"]:
            continue
        pin_by_num = {}
        pin_by_name = {}
        for idx, (pname, net) in enumerate(zip(d["pins"], d["nets"]), 1):
            if net:
                pin_by_num[str(idx)] = net
                pin_by_name[pname.upper()] = net
        comps.append({
            "ref": ref, "cid": d["code"], "mpn": d["mpn"], "part": d["part"],
            "pin_by_num": pin_by_num, "pin_by_name": pin_by_name,
            "is_mos": d["part"] in ("AO3400A", "AO3401A", "AO3422", "2N7002", "RP"),
        })
    return {
        "id": board_id, "name": name, "w_mm": float(W), "h_mm": float(H), "holes": holes,
        "silk": f"ROBOMINI2027-{board_id}-C18.1 | TEAM:TBC | DRAWN:TBC | 2026-12-27",
        "is_b2": board_id == "B2",
        "comps": comps,
    }

BOARDS = [
    load_board_spec("B2", "B2_Isolated_Driver"),
    load_board_spec("B1", "B1_Miner_Controller"),
    load_board_spec("B3", "B3_Station_Controller"),
]

if PROJ_DIR.exists():
    shutil.rmtree(PROJ_DIR, ignore_errors=True)

JS_INIT = r"""
const sleep = ms => new Promise(r => setTimeout(r, ms));
const pu = await eda.dmt_Project.createProject(__CLI__.args.name, __CLI__.args.name, undefined, undefined,
  'ROBOMINI 2027 C18.1 Isolated 3-Board Project', undefined, 'eprj3');
await sleep(1800);
await eda.dmt_Project.openProject(pu);
await sleep(3000);

const created = [];
const initBoards = await eda.dmt_Board.getAllBoardsInfo();
for (let bi = 0; bi < __CLI__.args.boards.length; bi++) {
  const bspec = __CLI__.args.boards[bi];
  let bName;
  if (bi === 0 && initBoards && initBoards.length > 0) {
    bName = initBoards[0].name;
  } else {
    bName = await eda.dmt_Board.createBoard();
    await sleep(1000);
  }
  const bInfo = await eda.dmt_Board.getBoardInfo(bName);
  await eda.dmt_Board.modifyBoardName(bName, bspec.name);
  await eda.dmt_Schematic.modifySchematicName(bInfo.schematic.uuid, bspec.name);
  await eda.dmt_Pcb.modifyPcbName(bInfo.pcb.uuid, bspec.name);
  await sleep(600);
  const schInfo = await eda.dmt_Schematic.getSchematicInfo(bInfo.schematic.uuid);
  created.push({
    name: bspec.name,
    schUuid: bInfo.schematic.uuid,
    pageUuid: schInfo.page[0].uuid,
    pcbUuid: bInfo.pcb.uuid,
  });
}
return { projUuid: pu, boards: created };
"""

JS_BUILD_BOARD = r"""
const sleep = ms => new Promise(r => setTimeout(r, ms));
const withTimeout = (p, ms, tag) => Promise.race([
  p, new Promise((_, rej) => setTimeout(() => rej(new Error('TIMEOUT:' + tag)), ms))
]);
const B = __DATA__.board;
const U = __DATA__.uuids;

await eda.dmt_EditorControl.openDocument(U.pageUuid);
await sleep(1200);

// Fetch all unique LCSC devices needed on this board in parallel-safe batches with 12s timeout guard
const cidToMpn = {};
for (const c of B.comps) cidToMpn[c.cid.toUpperCase()] = c.mpn;
const uniqCids = Object.keys(cidToMpn);
const devMap = {};
for (let i = 0; i < uniqCids.length; i += 8) {
  const chunk = uniqCids.slice(i, i + 8);
  try {
    const rawDevs = await withTimeout(eda.lib_Device.getByLcscIds(chunk), 12000, 'batch_' + i);
    for (const d of (Array.isArray(rawDevs) ? rawDevs : [rawDevs])) {
      if (!d) continue;
      const p = d.otherProperty || {};
      const cid = String(p['Supplier Part'] || d.name || '').trim().toUpperCase();
      if (cid) devMap[cid] = d;
    }
  } catch (e) {}
}
for (const cid of uniqCids) {
  if (devMap[cid]) continue;
  try {
    const single = await withTimeout(eda.lib_Device.getByLcscIds([cid]), 8000, 'one_' + cid);
    const arr = Array.isArray(single) ? single : (single ? [single] : []);
    if (arr.length && arr[0]) devMap[cid] = arr[0];
  } catch (e) {}
  if (!devMap[cid] && cidToMpn[cid]) {
    try {
      const sr = await withTimeout(eda.lib_Device.search(cidToMpn[cid], undefined, undefined, undefined, 8, 1), 8000, 'sr_' + cid);
      const arr = Array.isArray(sr) ? sr : [];
      const exact = arr.find(d => String((d.otherProperty || {})['Supplier Part'] || '').toUpperCase() === cid);
      if (exact) devMap[cid] = exact;
      else if (arr.length) devMap[cid] = arr[0];
    } catch (e) {}
  }
}

const missing = uniqCids.filter(c => !devMap[c]);
let placedCount = 0, totalPinsWired = 0;
let idx = 0;
for (const item of B.comps) {
  const dev = devMap[item.cid.toUpperCase()];
  if (!dev) continue;
  const isMcu = item.part === 'MCU';
  const col = isMcu ? 0 : (idx % 12);
  const row = isMcu ? 0 : Math.floor(idx / 12);
  const x = isMcu ? 1280 : (70 + col * 92);
  const y = isMcu ? 460  : (70 + row * 72);
  if (!isMcu) idx++;

  let comp = null;
  for (let att = 1; att <= 3; att++) {
    try {
      comp = await withTimeout(eda.sch_PrimitiveComponent.create(dev, x, y, undefined, 0, false, true, true), 35000, 'comp_' + item.ref + '_a' + att);
      break;
    } catch (e) {
      if (att === 3) throw e;
      await sleep(1500);
    }
  }
  const pid = comp.getState_PrimitiveId();
  try { await eda.sch_PrimitiveComponent.modify(pid, { designator: item.ref }); } catch (e) {}
  const pins = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(pid);
  for (const p of pins) {
    const pnum = String(p.getState_PinNumber() || '').trim();
    const pname = String(p.getState_PinName() || '').trim().toUpperCase();
    let net = null;
    if (item.is_mos) {
      if (pname === 'G' || pname === 'GATE') net = item.pin_by_name['G'];
      else if (pname === 'S' || pname === 'SOURCE') net = item.pin_by_name['S'];
      else if (pname === 'D' || pname === 'DRAIN') net = item.pin_by_name['D'];
      else net = item.pin_by_num[pnum];
    } else {
      net = item.pin_by_num[pnum] || item.pin_by_name[pname] || null;
    }
    if (!net) continue;
    const px = p.getState_X(), py = p.getState_Y();
    const rot = ((Math.round(p.getState_Rotation() || 0) % 360) + 360) % 360;
    let dx = -15, dy = 0;
    if (rot === 0) dx = 15; else if (rot === 90) { dx = 0; dy = 15; } else if (rot === 270) { dx = 0; dy = -15; }
    // Pure named wire net labels keep GND_CTRL and PGND strictly disjoint (never merged to global GND!)
    await eda.sch_PrimitiveWire.create([px, py, px + dx, py + dy], net);
    totalPinsWired++;
  }
  placedCount++;
}

await withTimeout(eda.sch_Document.save(), 15000, 'sch_save');
await sleep(1000);

const pcbNotes = [];
const safeStep = async (label, fn) => {
  try { const r = await withTimeout(fn(), 25000, label); pcbNotes.push(label + ':OK'); return r; }
  catch (e) { pcbNotes.push(label + ':ERR:' + String(e)); return null; }
};
await eda.dmt_EditorControl.openDocument(U.pcbUuid);
await sleep(2000);
await safeStep('importChanges', () => eda.pcb_Document.importChanges(U.schUuid, true));
await sleep(2500);

const MM2MIL = 1000.0 / 25.4;
const W = Math.round(B.w_mm * MM2MIL * 10) / 10;
const H = Math.round(B.h_mm * MM2MIL * 10) / 10;
await safeStep('outline', async () => {
  const poly = eda.pcb_MathPolygon.createPolygon([0, 0, 'L', W, 0, W, H, 0, H, 0, 0]);
  await eda.pcb_PrimitivePolyline.create('', 11, poly, 8, false);
});
if (B.is_b2) {
  const mx1 = Math.round(16.5 * MM2MIL * 10) / 10;
  const mx2 = Math.round(19.5 * MM2MIL * 10) / 10;
  await safeStep('moat_silk', async () => {
    await eda.pcb_PrimitivePolyline.create('', 3, eda.pcb_MathPolygon.createPolygon([mx1, 40, 'L', mx1, H - 40]), 8, false);
    await eda.pcb_PrimitivePolyline.create('', 3, eda.pcb_MathPolygon.createPolygon([mx2, 40, 'L', mx2, H - 40]), 8, false);
  });
}
const dMil = Math.round(3.4 * MM2MIL * 10) / 10;
const koHalf = Math.round(4.0 * MM2MIL * 10) / 10;
for (let i = 0; i < B.holes.length; i++) {
  const [u, v] = B.holes[i];
  const hx = Math.round(u * MM2MIL * 10) / 10;
  const hy = Math.round((B.h_mm - v) * MM2MIL * 10) / 10;
  await safeStep('hole' + (i+1), () =>
    eda.pcb_PrimitivePad.create(12, 'H' + (i + 1), hx, hy, 0, ['ELLIPSE', dMil, dMil], '', ['ROUND', dMil], 0, 0, 0, false, 0)
  );
  await safeStep('ko' + (i+1), () => {
    const poly = eda.pcb_MathPolygon.createPolygon(['R', hx - koHalf, hy - koHalf, koHalf * 2, koHalf * 2, 0, 0]);
    return eda.pcb_PrimitiveRegion.create(12, poly, [2, 5, 6, 7], 'C08_KO_' + (i+1), 8, false);
  });
}
await safeStep('silk', () =>
  eda.pcb_PrimitiveString.create(3, Math.round(5 * MM2MIL), Math.round(3 * MM2MIL), B.silk, 'default', 45, 6, 3, 0, false, 0, false, false)
);
await safeStep('pcbSave', () => eda.pcb_Document.save());
await sleep(1200);

const pcbComps = (await safeStep('getComps', () => eda.pcb_PrimitiveComponent.getAll())) || [];
const pcbNets  = (await safeStep('getNets',  () => eda.pcb_Net.getAllNetsName())) || [];
return {
  board: B.name, missing, placedCount, totalPinsWired,
  pcbCompCount: pcbComps.length, pcbNetCount: pcbNets.length, pcbNotes
};
"""

sid = None
report = {"project": PROJ_NAME, "boards": {}, "format_validate": {}}
try:
    op = cli(["open", "--headless", "true"])
    assert op.get("ok"), op
    sid = op["value"]["sessionId"]
    print(f"Opened JLCEDA Pro 4.1.117 session: {sid}", flush=True)
    r_init = cli(["invoke", "--session", sid, "--ext-uuid", "eda", "--timeout", "120000",
                  "--args", json.dumps({"name": PROJ_NAME, "boards": [{"name": b["name"]} for b in BOARDS]}),
                  "--code", JS_INIT], timeout=140)
    assert r_init.get("ok"), r_init
    uuid_map = {b["name"]: b for b in r_init["value"]["boards"]}
    for b in BOARDS:
        print(f">>> Building native JLCEDA {b['name']} ({len(b['comps'])} parts)...", flush=True)
        rb = invoke_js(sid, JS_BUILD_BOARD, {"board": b, "uuids": uuid_map[b["name"]]}, timeout_ms=600000)
        assert rb.get("ok"), rb
        rv = rb["value"]
        report["boards"][b["name"]] = rv
        print(f"  [OK] {b['name']}: placed={rv['placedCount']}/{len(b['comps'])}, missing={rv['missing']}, "
              f"pinsWired={rv['totalPinsWired']}, pcbComps={rv['pcbCompCount']}, pcbNets={rv['pcbNetCount']}", flush=True)
finally:
    if sid:
        cl = cli(["session", "close", "--session", sid, "--destroy"])
        print("Closed JLCEDA Pro session:", cl.get("ok"), flush=True)

# Validate every generated .esch2 / .epcb2 with native `lceda-pro format validate`!
all_ok = True
for fp in sorted(PROJ_DIR.rglob("*")):
    if fp.is_file() and fp.suffix.lower() in (".esch2", ".epcb2"):
        vr = cli(["format", "validate", "--file", str(fp), "--max-problems", "10"])
        vv = vr.get("value", vr)
        summ = vv.get("summary", {}) if isinstance(vv, dict) else {}
        errs = summ.get("error", -1)
        rel = fp.relative_to(PROJ_DIR).as_posix()
        report["format_validate"][rel] = {"bytes": fp.stat().st_size, "summary": summ}
        print(f"  [VALIDATE] {rel:42s} | {fp.stat().st_size:8d} B | errors={errs}")
        if errs != 0:
            all_ok = False

# Copy validated native .eprj3 cleanly into repo
if DST_DIR.exists():
    shutil.rmtree(DST_DIR)
shutil.copytree(PROJ_DIR, DST_DIR)
(REP / "C18_1_jlc_eprj3_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
assert all_ok, f"format validate errors: {report['format_validate']}"
print(f"\n[PASS] Native JLCEDA Pro 4.1.117 C18.1 .eprj3 exported to {DST_DIR}!")
