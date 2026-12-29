"""Audit the actual KiCad plots and assemble a bookmarked, vector A3 review copy."""
import hashlib
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET

import pymupdf as pdf

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / 'build/eda'
PLOTS = WORK / 'plots'
OUT = WORK / 'C19_review.pdf'
CFG = json.loads((ROOT / 'config/rev_c18.json').read_bytes())
POLICY = json.loads((ROOT / 'config/safety.json').read_bytes())
SHEETS = {
    'B1': ('拾取车主控', ['主控与时钟', '逻辑供电', '急停与接触器', '采样与通信', '执行器信号',
                     '编码器与驱动接口', '重启锁存与诊断', '方向选择与断线保护']),
    'B2': ('四路隔离驱动', ['配电与隔离侧供电', '控制侧隔离与使能', '前轴电桥', '后轴电桥']),
    'B3': ('固定发射架主控', ['主控与时钟', '逻辑供电', '急停与接触器', '采样与通信', '执行器信号',
                        '供弹与传感器', '重启锁存与诊断']),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expected(bid):
    base = ROOT / 'hardware/boards' / bid
    files = [f'RM27_{bid}.kicad_sch'] + sorted(f.name for f in base.glob('[0-9][0-9]_*.kicad_sch'))
    require(len(files) == 1 + len(SHEETS[bid][1]), f'{bid} missing schematic')
    refs = {}
    netlist = ET.parse(WORK / (bid + '.xml'))
    for part in netlist.findall('.//components/comp'):
        ref = part.get('ref')
        sheet = part.find('sheetpath').get('names')
        match = re.match(r'^/(\d{2})\s+-', sheet)
        require(match and ref not in refs, f'{bid} bad XML sheet {ref}')
        refs[ref] = int(match[1]) + 1
    devices = json.loads((ROOT / f'hardware/reports/{bid}.json').read_bytes())['devices']
    require(set(refs) == set(devices), f'{bid} XML/device reference mismatch')
    return files, refs


def inspect_plot(doc, bid, files, refs):
    require(len(doc) == len(files), f'{bid} page count')
    entries = [(ref, n) for level, ref, n in doc.get_toc() if level == 4]
    require(len(entries) == len(refs) and dict(entries) == refs, f'{bid} symbol bookmarks vs XML')
    text = []
    for n, page in enumerate(doc, 1):
        info = f'{bid} sheet {n}'
        require(abs(page.rect.width - 1190.55) < .3 and abs(page.rect.height - 841.89) < .3,
                info + ' page size')
        line = ' '.join(page.get_text().split())
        for word in (f'Id: {n}/{len(doc)}', f'Title: {bid} /', 'File: ' + files[n - 1],
                     'Rev: ' + CFG['release'], 'Date: ' + CFG['local_design_date'],
                     'DESIGN HOLD - NOT FOR FABRICATION'):
            require(word in line, f'{info} missing {word}')
        # Require visible marks, not just the hidden text layer used by KiCad.
        pix = page.get_pixmap(matrix=pdf.Matrix(.5, .5), colorspace=pdf.csGRAY)
        require(sum(v < 225 for v in pix.samples) > 1200, info + ' missing artwork')
        text.append(line)
    tokens = [set(s.split()) for s in text]
    for ref, n in refs.items():
        require(1 < n <= len(doc) and ref in tokens[n - 1], f'{bid} missing plotted {ref}')
    return text


def negative_controls(doc, files, refs):
    # Use the shortest board. No changes to the original PDF, XML or PCB.
    def reject(document, index, expected_message):
        try:
            inspect_plot(document, 'B2', files, index)
        except ValueError as exc:
            require(expected_message in str(exc), 'unrelated PDF fault ' + str(exc))
            return
        raise RuntimeError('PDF accepted ' + expected_message)
    reject(doc, dict(refs, U1=1), 'symbol bookmarks')
    with pdf.open(stream=doc.tobytes(), filetype='pdf') as broken:
        broken[1].set_cropbox(pdf.Rect(0, 0, 800, 600))
        reject(broken, refs, 'page size')
        broken.delete_page(1)
        reject(broken, refs, 'page count')


def rgb(hexcode):
    return tuple(v / 255 for v in bytes.fromhex(hexcode))


def cover(doc, kicad, reports):
    p = doc.new_page(width=1190.52, height=841.896)
    cjk = pdf.Font('china-s')
    p.insert_font(fontname='CJK', fontbuffer=cjk.buffer)
    dark, teal, muted, hot = '12303E', '006D64', '496573', '9B3619'
    links = []

    def box(x, y, w, h, colour):
        p.draw_rect(pdf.Rect(x, y, x+w, y+h), color=None, fill=rgb(colour))

    def label(x, y, s, sz, colour=dark, end=1142, font='CJK'):
        if font == 'CJK':
            require(all(cjk.has_glyph(ord(ch)) for ch in s), 'missing glyph in ' + s)
        width = cjk.text_length(s, fontsize=sz) if font == 'CJK' else pdf.get_text_length(s, font, sz)
        require(x+width <= end+.1, f'cover overflow {x+width:.1f}>{end}: {s}')
        p.insert_text((x, y), s, fontsize=sz, fontname=font, color=rgb(colour))

    box(0, 0, 1191, 8, teal)
    label(48, 48, 'ROBOMINI    /    2027        +        C20.1   TAPE-OUT HARDENING REVIEW', 14, teal, font='hebo')
    label(884, 48, 'ROUTE A     /     '+CFG['release']+'     /     '+CFG['local_design_date'], 13, muted, font='hebo')
    label(46, 105, '三板原理图与断电审查', 36)
    label(728, 99, '仅供审查     禁止投产、上电或刷入测试程序', 19, hot)
    box(48, 126, 1094, 1.5, dark)
    label(48, 160, '01    点击板名进入目录，点击分图直接跳转', 18, teal)
    label(516, 160, f'KiCad {kicad}  /  22 张原生 A3 图纸  /  489 个位号  /  1,384 个编号引脚，含 34 个 NC', 15, muted)
    start = 1
    for i, (bid, (name, sheets)) in enumerate(SHEETS.items()):
        x = 48 + i*373
        row = reports[bid]
        box(x, 180, 348, 47, dark if i != 1 else teal)
        label(x+14, 211, bid, 20, 'FFFFFF', font='hebo')
        label(x+61, 210, name, 18, 'FFFFFF')
        label(x+281, 209, f'P.{start+1:02d}  >', 14, 'FFFFFF', font='hebo')
        links.append((pdf.Rect(x, 180, x+348, 227), start))
        for j, title in enumerate(sheets, 1):
            y = 228 + 26*(j-1)
            label(x+14, y+19, f'{j:02d}', 13, teal, font='hebo')
            label(x+53, y+19, title, 14, end=x+270)
            label(x+296, y+19, f'{start+j+1:02d}', 13, muted, font='helv')
            box(x, y+25, 348, .65, 'CEDADB')
            links.append((pdf.Rect(x, y, x+348, y+25), start+j))
        if bid == 'B2':
            label(x+13, 375, 'PHD14    /    2 × ISO7740F    /    LTV-356T-B', 14, dark, end=x+343)
            label(x+13, 401, '四层禁铜带 3.00 mm，铜边投影间距 3.10 mm。', 13.5, muted, x+348)
            label(x+13, 425, '装配后须排查机架、编码器和仪器的跨地连接。', 13.5, muted, x+348)
        label(x+12, 462, f'{row["refs"]} 位号      /      {row["pins_including_nc"]} 引脚      /      {row["nets"]} 个网络',
              14, teal, x+348)
        start += len(sheets)+1
    box(48, 487, 1094, 1, 'B4C7CD')
    t = CFG['safety_contract']
    keys = ['frame_to_use_ms', 'last_fresh_to_inhibit_ms', 'max_control_gap_ms',
            'watchdog_max_ms', 'coil_plus_discharge_ms']
    values = [t[k] for k in keys]
    limit = POLICY['rules']['loss_max_ms']
    total = sum(values)
    require(0 < total < limit and all(v > 0 for v in values), 'invalid power removal budget')
    label(48, 523, '02    失联断电时间预算', 18, teal)
    label(356, 523, f'分项要求合计 {total} ms，规则上限 {limit} ms。以下均为设计目标，缺少实测波形。', 16, dark)
    x = 48
    widths = [1094*ms/limit for ms in values + [limit-total]]
    for j, (width, col, tag, val) in enumerate(zip(widths,
            [dark, '38637A', 'DB6836', '255287', teal, 'D9EAE8'],
            ['帧龄', '控制有效期', '', '独立看门狗', '接触器释放与放电', '余量'],
            values + [limit-total])):
        box(x, 544, width, 38, col)
        if tag:
            label(x+10, 569, f'{tag}  {val} ms', 14, 'FFFFFF' if j < 5 else teal, x+width)
        else:
            box(x+width/2, 582, 1, 11, col)
            label(x-28, 610, f'调度 {val} ms', 13, hot)
        x += width
    label(48, 652, '03    C20.1 硬件整改闭环与台架门禁', 18, hot)
    label(356, 652, 'C20.1 已在图纸层闭环外设隔离、浪涌与时序隐患，仍须完成实物台架示波器验证。', 16, dark)
    box(48, 675, 533, 92, 'FFF3E9')
    box(608, 675, 534, 92, 'FFF3E9')
    label(63, 702, '外设分域隔离   /   B1 J15/J18 与 B3 J15-J18 已独立隔离', 16, hot, 577)
    label(63, 729, '6V 舵机采用 LTV-356T-B 浅饱和 (680R/470R/1k -> 3.82V)，电调用 ISO6720F。', 14, dark, 577)
    label(63, 752, '断地倒灌 <1.3 nA，每路副边 >=1.6 mm 禁铜；B3 D19 换低漏电 BAV99。', 14, dark, 577)
    label(623, 702, '供弹软启动与时序预算   /   须实测波形放行', 16, hot)
    label(623, 729, 'B3 Q5 Opt C (100n/1u) 浪涌后 V5M>=4.76V；R46=82k 压失联总预算至 437 ms。', 14)
    label(623, 752, 'C33=10nF、R28=22k、B2 D1=SMBJ18A、R10=3.3k、Q2=AP50P20K；须限流验机。', 14)
    label(48, 809, '核查路径     /     hardware/boards     +     hardware/spice     +     docs/02_BRINGUP_AND_BENCH_GATES.md', 13, muted)
    label(1080, 809, '01  /  23', 13, teal, font='hebo')
    return links, total


def book():
    OUT.unlink(missing_ok=True)
    report = WORK / 'pdf_summary.json'
    report.unlink(missing_ok=True)
    qa = json.loads((WORK / 'C18_verification.json').read_bytes())
    by_board = {r['board']: r for r in qa['boards']}
    require(list(by_board) == list(SHEETS) and len(qa['damaged_copies']) == 9, 'incomplete KiCad QA')
    totals = [sum(row[k] for row in by_board.values())
              for k in ('pages', 'refs', 'pins_including_nc', 'connected_pins', 'erc')]
    require(totals == [22, 489, 1384, 1350, 0], 'unexpected schematic totals')
    doc = pdf.open()
    tabs, budget = cover(doc, qa['kicad'], by_board)
    links = {0: tabs}
    toc = [[1, 'C20.1  三板原理图与断电审查', 1]]
    text = []
    source = {}
    for bid, (title, sheets) in SHEETS.items():
        path = PLOTS / f'{bid}_C18.pdf'
        source[bid] = digest(path)
        require(source[bid] == by_board[bid]['sha256_pdf'], f'{bid} stale plot')
        files, refs = expected(bid)
        with pdf.open(path) as src:
            text.extend(inspect_plot(src, bid, files, refs))
            if bid == 'B2':
                negative_controls(src, files, refs)
            start = len(doc)
            doc.insert_pdf(src, links=False, annots=False)
        toc.append([1, bid + '  ' + title, start+1])
        links[start] = [(pdf.Rect(56, 37, 518, 90), 0)]
        for j, heading in enumerate(sheets, 1):
            toc.append([2, f'{j:02d}  {heading}', start+j+1])
            col, row = (j-1) % 2, (j-1) // 2
            x, y = 60+540*col, 114+140.4*row
            links[start].append((pdf.Rect(x, y, x+524, y+123), start+j))
            links[start+j] = [(pdf.Rect(55, 34, 540, 88), start)]
    for page, targets in links.items():
        for rect, target in targets:
            doc[page].insert_link(dict(kind=pdf.LINK_GOTO, **{'from': rect},
                                       page=target, to=pdf.Point(0, 0)))
    doc.set_toc(toc)
    doc.set_metadata({'title': 'C19 三板原理图与断电审查', 'author': 'ROBOMINI 2027',
                      'subject': 'Route A / HOLD / engineering review only'})
    doc.save(OUT, garbage=4, deflate=True)
    doc.close()
    with pdf.open(OUT) as result:
        require(len(result) == 23 and result.get_toc() == toc, 'page count or bookmarks')
        require(f'{budget} ms' in result[0].get_text(), 'timing budget missing')
        for i, page in enumerate(result):
            expected_pages = sorted(t for _, t in links[i])
            actual = page.get_links()
            require(all(item['kind'] == pdf.LINK_GOTO for item in actual)
                    and sorted(item['page'] for item in actual) == expected_pages, f'p{i+1} bad links')
            if i:
                require(' '.join(page.get_text().split()) == text[i-1], f'p{i+1} changed schematic')
        result[0].get_pixmap().save(WORK / 'cover.png')
    summary = dict(pages=len(toc), bookmarks=len(toc), links=sum(map(len, links.values())),
                   refs=totals[1], pins=totals[2], budget_ms=budget, release='HOLD',
                   negative_controls=3, sources=source, sha256=digest(OUT))
    report.write_bytes((json.dumps(summary, indent=2)+'\n').encode('utf-8'))
    print(OUT.name, json.dumps(summary))


if __name__ == '__main__':
    book()
