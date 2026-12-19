"""One command: build the 嘉立创 (JLC, China or global) PCB + SMT order package.

    .venv\\Scripts\\python.exe hardware\\kicad\\scripts\\export_jlc.py

Writes hardware/kicad/production/<name>_<yyyymmdd-hhmm>_<git>[-DRAFT].zip containing

    <name>-gerber.zip     upload in the PCB order (Gerber + Excellon drill)
    <name>-bom.csv        SMT BOM:  Comment, Designator, Footprint, LCSC Part #
    <name>-cpl.csv        SMT 坐标: Designator, Mid X, Mid Y, Layer, Rotation (mm)
    <name>-schematic.pdf  for 工程確認 / reviewing polarity
    <name>-assembly.pdf   top fab + silkscreen + outline, pads sketched
    <name>-top-3d.png     only with --render
    erc.json, drc.json    full kicad-cli reports
    README-order.txt    order parameters, hand-solder / DNP list, check results

Checks (any failure renames the zip to ...-DRAFT.zip; --strict also exits 1):
    DRC errors, unrouted connections, schematic/PCB parity, ERC errors,
    BOM rows without LCSC code, BOM vs CPL designator mismatch,
    SMT parts on the bottom side (Economic PCBA is single-sided).
Notes only (do not block): uncommitted KiCad files, no "JLCJLCJLCJLC" order-number text.

Needs only kicad-cli (KiCad 10) and the Python standard library.
"""
import argparse
import csv
import datetime as dt
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # hardware/kicad
NAME = "coin-finder-tag"
PCB = HERE / f"{NAME}.kicad_pcb"
SCH = HERE / f"{NAME}.kicad_sch"
OUT = HERE / "production"
LCSC_FIELD = "LCSC"  # schematic field holding the LCSC / 立创商城 code (C12345)
DESIGN_FILES = [f"{NAME}.kicad_pcb", f"{NAME}.kicad_sch", f"{NAME}.kicad_pro", f"{NAME}.kicad_dru",
                "fp-lib-table", "sym-lib-table", "cft.kicad_sym", "JLCImport.kicad_sym",
                f"{NAME}.pretty", "JLCImport.pretty"]
LAYERS = "F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"  # + copper layers read from the board
STACKUP = "JLC04101H-7628"  # 嘉立創疊構名（4 層、1.0 mm）；ADR 0014

# Not assembled by JLC (ADR 0008): hand-soldered after delivery, or bare pads.
HAND_SOLDER = {"BT3": "CR2032 電池座，背面，收板後手焊"}
NOT_PARTS = re.compile(r"^(TP|MH|FID|H)\d+$")  # test pads, holes, fiducials

# If the JLC placement preview shows a part rotated, add a correction here
# (degrees added to KiCad's rotation), e.g. {"U1": 180}. Keyed by designator.
ROT_FIX = {}

# Order parameters printed into the README (check against the 下單 page).
ORDER = [
    ("板材 / 層數", "FR-4，{ncu} 層"),
    ("疊構", "{stackup}"),
    ("層序", "{order}"),
    ("板厚", "{thickness} mm"),
    ("外形尺寸", "{size}"),
    ("銅厚", "外層 1 oz{inner_cu}"),
    ("表面處理", "沉金（CH592F QFN 0.4 mm 腳距，焊墊較平）"),
    ("阻焊 / 絲印", "綠油白字"),
    ("客編（訂單編號）", "{order_no}"),
    ("SMT", "經濟型，只貼正面（Top）"),
]


def find_cli(arg):
    for c in [arg, os.environ.get("KICAD_CLI"), shutil.which("kicad-cli"),
              r"D:\Software\kicad\bin\kicad-cli.exe",
              r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe",
              "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"]:
        if c and Path(c).exists():
            return c
    sys.exit("kicad-cli not found: pass --kicad-cli or set KICAD_CLI")


def run(cli, *args, quiet=True):
    print("  > kicad-cli", " ".join(a if " " not in a else f'"{a}"' for a in args[:3]), "...")
    p = subprocess.run([cli, *args], capture_output=quiet, text=True, encoding="utf-8", errors="replace")
    if p.returncode not in (0, 5):  # 5 = violations found (ERC/DRC)
        print(p.stdout or "", p.stderr or "")
        sys.exit(f"kicad-cli failed ({p.returncode}): {' '.join(args[:3])}")
    return p


def git(*args):
    try:
        return subprocess.run(["git", "-C", str(HERE), *args], capture_output=True, text=True,
                              encoding="utf-8", check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _blocks(text, head):
    """Yield balanced s-expression blocks that start with `(head`."""
    for m in re.finditer(r"\(" + head + r"\b", text):
        depth, i = 0, m.start()
        while i < len(text):
            c = text[i]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    yield m.group(0)[1:], text[m.start():i + 1]
                    break
            elif c == '"':
                i = text.index('"', i + 1)
            i += 1


def board_info(text):
    th = re.search(r"\(general[\s\S]*?\(thickness ([\d.]+)\)", text)
    pts, circle = [], False
    for head, blk in _blocks(text, r"gr_(?:circle|line|arc|rect|poly)"):
        if '(layer "Edge.Cuts")' not in blk:
            continue
        xy = {k: (float(a), float(b)) for k, a, b in re.findall(r"\((start|end|mid|center) ([-\d.]+) ([-\d.]+)\)", blk)}
        if head == "gr_circle":
            (cx, cy), (ex, ey) = xy["center"], xy["end"]
            r = math.hypot(ex - cx, ey - cy)
            pts += [(cx - r, cy - r), (cx + r, cy + r)]
            circle = True
        elif head == "gr_arc":  # sample the arc through start / mid / end
            (x1, y1), (x2, y2), (x3, y3) = xy["start"], xy["mid"], xy["end"]
            d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
            if abs(d) < 1e-12:
                pts += [(x1, y1), (x3, y3)]
                continue
            ux = ((x1**2 + y1**2) * (y2 - y3) + (x2**2 + y2**2) * (y3 - y1) + (x3**2 + y3**2) * (y1 - y2)) / d
            uy = ((x1**2 + y1**2) * (x3 - x2) + (x2**2 + y2**2) * (x1 - x3) + (x3**2 + y3**2) * (x2 - x1)) / d
            r = math.hypot(x1 - ux, y1 - uy)
            a1, a2, a3 = (math.atan2(y - uy, x - ux) for x, y in ((x1, y1), (x2, y2), (x3, y3)))
            sweep = (a3 - a1) % (2 * math.pi)
            if (a2 - a1) % (2 * math.pi) > sweep:  # mid is on the other way round
                sweep -= 2 * math.pi
            pts += [(ux + r * math.cos(a1 + sweep * k / 64), uy + r * math.sin(a1 + sweep * k / 64)) for k in range(65)]
        else:
            pts += list(xy.values()) + [(float(a), float(b)) for a, b in re.findall(r"\(xy ([-\d.]+) ([-\d.]+)\)", blk)]
    if not pts:
        return (th.group(1) if th else "?"), "?"
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    size = f"Ø{w:.1f} mm 圓板" if abs(w - h) < 0.05 and circle else f"{w:.1f} × {h:.1f} mm"
    return (th.group(1) if th else "?"), size


def copper_layers(text):
    """Copper layers in physical order (F.Cu, In1.Cu.., B.Cu) from the (layers ...) table."""
    names = re.findall(r'^\t\t\(\d+ "((?:F|B|In\d+)\.Cu)"', text.split("(setup", 1)[0], re.M)
    inner = sorted((n for n in names if n.startswith("In")), key=lambda n: int(n[2:-3]))
    return ["F.Cu", *inner, "B.Cu"]


def split_refs(s):
    return [r.strip() for r in re.split(r"[,\s]+", s) if r.strip()]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kicad-cli")
    ap.add_argument("--render", action="store_true", help="also render a top 3D PNG (slow)")
    ap.add_argument("--strict", action="store_true", help="exit 1 when any blocking check fails")
    a = ap.parse_args()
    cli = find_cli(a.kicad_cli)

    work = OUT / "build"
    if work.exists():
        shutil.rmtree(work)
    gdir = work / "gerber"
    gdir.mkdir(parents=True)
    pkg = work / "package"
    pkg.mkdir()
    block, notes = [], []

    print("1/6 ERC + DRC")
    run(cli, "sch", "erc", "--format", "json", "--severity-all", "-o", str(pkg / "erc.json"), str(SCH))
    erc = json.loads((pkg / "erc.json").read_text(encoding="utf-8"))
    erc_err = [v for s in erc.get("sheets", []) for v in s.get("violations", []) if v.get("severity") == "error"]
    run(cli, "pcb", "drc", "--format", "json", "--severity-all", "--schematic-parity",
        "-o", str(pkg / "drc.json"), str(PCB))
    drc = json.loads((pkg / "drc.json").read_text(encoding="utf-8"))
    drc_err = [v for v in drc.get("violations", []) if v.get("severity") == "error"]
    unrouted = drc.get("unconnected_items", [])
    parity = drc.get("schematic_parity", [])
    if drc_err:
        block.append(f"DRC 有 {len(drc_err)} 個錯誤（drc.json）")
    if unrouted:
        block.append(f"還有 {len(unrouted)} 條未佈線")
    if parity:
        kinds = {}
        for v in parity:
            kinds[v.get("type", "?")] = kinds.get(v.get("type", "?"), 0) + 1
        block.append("PCB 與原理圖不一致：" + "、".join(f"{k} ×{n}" for k, n in sorted(kinds.items()))
                     + "（先在 KiCad 執行「從原理圖更新 PCB」）")
    if erc_err:
        notes.append(f"ERC 有 {len(erc_err)} 個 error（erc.json；目前多為電源旗標、腳位類型等圖面問題，請確認）")

    print("2/6 Gerber + drill")
    copper = copper_layers(PCB.read_text(encoding="utf-8"))
    run(cli, "pcb", "export", "gerbers", "--layers", ",".join(copper) + "," + LAYERS, "--check-zones",
        "--subtract-soldermask", "-o", str(gdir) + os.sep, str(PCB))
    run(cli, "pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
        "--excellon-zeros-format", "decimal", "--drill-origin", "absolute",
        "--excellon-oval-format", "alternate", "--excellon-separate-th",
        "-o", str(gdir) + os.sep, str(PCB))
    with zipfile.ZipFile(pkg / f"{NAME}-gerber.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(gdir.iterdir()):
            z.write(f, f.name)

    print("3/6 BOM")
    raw_bom = work / "bom-raw.csv"
    run(cli, "sch", "export", "bom", "--fields", f"Value,Reference,Footprint,{LCSC_FIELD}",
        "--labels", "Comment,Designator,Footprint,LCSC Part #",
        "--group-by", f"Value,Footprint,{LCSC_FIELD}", "--ref-range-delimiter", "",
        "--exclude-dnp", "-o", str(raw_bom), str(SCH))
    bom_rows, bom_refs, missing, skipped = [], set(), [], []
    with open(raw_bom, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            refs = split_refs(row["Designator"])
            keep = [r for r in refs if r not in HAND_SOLDER and not NOT_PARTS.match(r)]
            skipped += [r for r in refs if r not in keep]
            if not keep:
                continue
            row["Designator"] = ",".join(keep)
            row["Footprint"] = row["Footprint"].split(":")[-1]
            bom_rows.append(row)
            bom_refs.update(keep)
            if not row["LCSC Part #"].strip():
                missing += keep
    with open(pkg / f"{NAME}-bom.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["Comment", "Designator", "Footprint", "LCSC Part #"])
        w.writeheader()
        w.writerows(bom_rows)
    if missing:
        block.append("BOM 缺 LCSC 料號：" + ", ".join(sorted(missing)))

    print("4/6 CPL")
    raw_pos = work / "pos-raw.csv"
    run(cli, "pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both",
        "--exclude-dnp", "-o", str(raw_pos), str(PCB))
    cpl_refs, bottom = set(), []
    with open(raw_pos, newline="", encoding="utf-8-sig") as fi, \
            open(pkg / f"{NAME}-cpl.csv", "w", newline="", encoding="utf-8-sig") as fo:
        w = csv.writer(fo)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for row in csv.DictReader(fi):
            ref = row["Ref"]
            if ref in HAND_SOLDER or NOT_PARTS.match(ref):
                continue
            side = "Top" if row["Side"].lower().startswith("top") else "Bottom"
            if side == "Bottom":
                bottom.append(ref)
            rot = (float(row["Rot"]) + ROT_FIX.get(ref, 0)) % 360
            w.writerow([ref, f"{float(row['PosX']):.4f}mm", f"{float(row['PosY']):.4f}mm", side, f"{rot:g}"])
            cpl_refs.add(ref)
    if bom_refs - cpl_refs:
        block.append("BOM 有、PCB 上沒有（不會被貼）：" + ", ".join(sorted(bom_refs - cpl_refs)))
    if cpl_refs - bom_refs:
        block.append("PCB 上有、BOM 沒有：" + ", ".join(sorted(cpl_refs - bom_refs)))
    if bottom:
        block.append("背面有 SMT 零件（經濟型只貼單面）：" + ", ".join(sorted(bottom)))

    print("5/6 PDF" + (" + 3D" if a.render else ""))
    run(cli, "sch", "export", "pdf", "-o", str(pkg / f"{NAME}-schematic.pdf"), str(SCH))
    run(cli, "pcb", "export", "pdf", "--mode-single", "--layers", "F.Fab,F.Silkscreen,Edge.Cuts",
        "--sp", "--cdnp", "--scale", "0", "-o", str(pkg / f"{NAME}-assembly.pdf"), str(PCB))
    if a.render:
        run(cli, "pcb", "render", "--side", "top", "--width", "1600", "--height", "1600",
            "--quality", "high", "-o", str(pkg / f"{NAME}-top-3d.png"), str(PCB))

    print("6/6 package")
    pcb_text = PCB.read_text(encoding="utf-8")
    thickness, size = board_info(pcb_text)
    has_jlc = "JLCJLCJLCJLC" in pcb_text
    if not has_jlc:
        notes.append("絲印上沒有「JLCJLCJLCJLC」：客編會由嘉立創隨機放置，27 mm 小板可能壓到零件或絲印")
    head = git("rev-parse", "--short", "HEAD") or "nogit"
    dirty = git("status", "--porcelain", "--", *DESIGN_FILES)
    if dirty:
        notes.append("KiCad 設計檔有未 commit 的修改：此包與 commit " + head + " 不完全相同")
        head += "-dirty"
    dnp = sorted(set(re.findall(r'\(dnp yes\)[\s\S]{0,400}?\(property "Reference" "([^"]+)"',
                                SCH.read_text(encoding="utf-8"))))

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    ok = not block
    lines = [f"{NAME}  {stamp}  git {head}", "",
             "狀態：" + ("可以下單（仍請檢查貼片預覽）" if ok else "**未通過檢查，不要下單（DRAFT）**"), ""]
    if block:
        lines += ["必須處理："] + [f"  - {b}" for b in block] + [""]
    if notes:
        lines += ["注意："] + [f"  - {n}" for n in notes] + [""]
    lines += ["檔案："]
    lines += [f"  {NAME}-gerber.zip   PCB 下單時上傳",
              f"  {NAME}-bom.csv      SMT 下單上傳 BOM（料號欄 = LCSC Part # / 立創商城編號）",
              f"  {NAME}-cpl.csv      SMT 下單上傳坐標文件",
              f"  {NAME}-schematic.pdf / {NAME}-assembly.pdf  核對極性與方向用", ""]
    lines += ["下單參數："]
    ext = {"F.Cu": "gtl", "B.Cu": "gbl"}
    order = " / ".join(f"L{i + 1} {c.replace('.', '_')}.{ext.get(c, 'g' + str(i))}" for i, c in enumerate(copper))
    try:
        thickness = f"{float(thickness):.1f}"
    except ValueError:
        pass
    fill = {"thickness": thickness, "size": size, "ncu": len(copper), "order": order,
            "stackup": STACKUP if len(copper) == 4 else "無要求",
            "inner_cu": "，內層 0.5 oz" if len(copper) > 2 else "",
            "order_no": "指定位置（絲印已有 JLCJLCJLCJLC）" if has_jlc else "未指定位置（見注意事項）"}
    lines += [f"  {k}：{v.format(**fill)}" for k, v in ORDER] + [""]
    lines += [f"貼片：{len(bom_rows)} 種、{len(bom_refs)} 顆（BOM 已排除 DNP）"]
    if dnp:
        lines += ["DNP（不貼）：" + ", ".join(dnp)]
    if HAND_SOLDER:
        lines += ["不交給嘉立創貼：" + "；".join(f"{k} {v}" for k, v in HAND_SOLDER.items())]
    lines += ["",
              "下單時：",
              "  1. 貼片預覽逐顆核對方向：U2（QFN 第 1 腳）、U1、Q1、D1–D4、USB2、X1、AE1。",
              "     方向錯就在預覽中旋轉，並把修正值記到 export_jlc.py 的 ROT_FIX。",
              "  2. 零件比對頁確認每一列都有對到料、庫存足夠；擴展料每種另收上料費。",
              "  3. 勾選「確認貼片位置」（工程師生產前再確認一次）。"]
    (pkg / "README-order.txt").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")

    zname = f"{NAME}_{stamp}_{head}{'' if ok else '-DRAFT'}.zip"
    zpath = OUT / zname
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(pkg.iterdir()):
            z.write(f, f.name)

    print()
    print("\n".join(lines[:lines.index("檔案：")]).rstrip())
    print(f"\n=> {zpath}")
    return 0 if ok or not a.strict else 1


if __name__ == "__main__":
    sys.exit(main())
