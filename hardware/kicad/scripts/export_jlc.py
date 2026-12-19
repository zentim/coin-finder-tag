"""Export JLCPCB fabrication + assembly files with kicad-cli.

Output (hardware/kicad/production/):
  gerbers/        Gerber + Excellon drill files
  <name>-gerbers.zip   upload to JLCPCB "Add gerber file"
  <name>-bom.csv       JLCPCB BOM: Comment, Designator, Footprint, LCSC Part #
  <name>-cpl.csv       JLCPCB CPL: Designator, Mid X, Mid Y, Rotation, Layer

Usage:
  python scripts/export_jlc.py [--kicad-cli PATH]
Run from anywhere; paths are resolved relative to this file.
"""
import argparse
import csv
import os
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
LAYERS = "F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"
LCSC_FIELD = "LCSC"  # schematic field holding the LCSC part number (C12345)


def find_cli(arg):
    for c in [arg, os.environ.get("KICAD_CLI"), shutil.which("kicad-cli"),
              r"D:\Software\kicad\bin\kicad-cli.exe",
              r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"]:
        if c and Path(c).exists():
            return c
    sys.exit("kicad-cli not found: pass --kicad-cli or set KICAD_CLI")


def run(cli, *args):
    print(">", "kicad-cli", " ".join(args))
    subprocess.run([cli, *args], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kicad-cli")
    cli = find_cli(ap.parse_args().kicad_cli)

    gdir = OUT / "gerbers"
    if gdir.exists():
        shutil.rmtree(gdir)
    gdir.mkdir(parents=True)

    # 1. DRC must be clean before ordering (report only; does not stop the export)
    run(cli, "pcb", "drc", "--severity-error", "-o", str(OUT / "drc.rpt"), str(PCB))

    # 2. Gerbers: Protel extensions (default), X2, netlist attributes, 4.6 precision
    run(cli, "pcb", "export", "gerbers", "--layers", LAYERS, "--check-zones",
        "--subtract-soldermask", "-o", str(gdir) + os.sep, str(PCB))

    # 3. Drill: Excellon, mm, decimal, absolute origin, oval = alternate, PTH/NPTH separate
    run(cli, "pcb", "export", "drill", "--format", "excellon", "--excellon-units", "mm",
        "--excellon-zeros-format", "decimal", "--drill-origin", "absolute",
        "--excellon-oval-format", "alternate", "--excellon-separate-th",
        "-o", str(gdir) + os.sep, str(PCB))

    zpath = OUT / f"{NAME}-gerbers.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(gdir.iterdir()):
            z.write(f, f.name)

    # 4. BOM grouped by value + footprint + LCSC, DNP excluded
    bom = OUT / f"{NAME}-bom.csv"
    run(cli, "sch", "export", "bom", "--fields", f"Value,Reference,Footprint,{LCSC_FIELD}",
        "--labels", "Comment,Designator,Footprint,LCSC Part #",
        "--group-by", f"Value,Footprint,{LCSC_FIELD}", "--ref-range-delimiter", "",
        "--exclude-dnp", "-o", str(bom), str(SCH))

    # 5. CPL: csv in mm, then rename headers to JLCPCB names
    raw = OUT / "pos-raw.csv"
    run(cli, "pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both",
        "--exclude-dnp", "-o", str(raw), str(PCB))
    cpl = OUT / f"{NAME}-cpl.csv"
    with open(raw, newline="", encoding="utf-8") as fi, open(cpl, "w", newline="", encoding="utf-8") as fo:
        r = csv.DictReader(fi)
        w = csv.writer(fo)
        w.writerow(["Designator", "Mid X", "Mid Y", "Rotation", "Layer"])
        for row in r:
            side = "Top" if row["Side"].lower().startswith("top") else "Bottom"
            w.writerow([row["Ref"], row["PosX"] + "mm", row["PosY"] + "mm", row["Rot"], side])
    raw.unlink()

    # 6. Quick checks
    missing = []
    with open(bom, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if not row["LCSC Part #"].strip():
                missing.append(row["Designator"])
    bottom = []
    with open(cpl, newline="", encoding="utf-8") as f:
        bottom = [row["Designator"] for row in csv.DictReader(f) if row["Layer"] == "Bottom"]
    print("\nDone:", zpath.name, bom.name, cpl.name)
    if missing:
        print("WARNING  no LCSC part number:", ", ".join(missing))
    if bottom:
        print("NOTE     bottom-side parts (Economic PCBA is single-sided):", ", ".join(bottom))


if __name__ == "__main__":
    main()
