"""Summarize a KiCad schematic: parts, LCSC numbers, DNP, net labels and text notes.

  python tools/kicad/sch_summary.py                 # default project schematic
  python tools/kicad/sch_summary.py --csv parts.csv # also write the part list as CSV
  python tools/kicad/sch_summary.py path/to/x.kicad_sch
"""
import argparse
import csv
import re
import sys

from kicad_common import DEFAULT_SCH, child, children, is_node, load, prop, sym


def natural(ref):
    m = re.match(r"([A-Za-z_#]+)(\d*)", ref)
    return (m.group(1), int(m.group(2) or 0)) if m else (ref, 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sch", nargs="?", default=str(DEFAULT_SCH))
    ap.add_argument("--csv", help="write part list to this CSV file")
    ap.add_argument("--power", action="store_true", help="include #PWR / #FLG symbols")
    a = ap.parse_args()

    d = load(a.sch)
    parts = []
    for s in children(d, "symbol"):  # top-level symbol instances (lib definitions live in lib_symbols)
        ref = prop(s, "Reference")
        if ref.startswith("#") and not a.power:
            continue
        dnp = child(s, "dnp")
        parts.append({
            "Reference": ref,
            "Value": prop(s, "Value"),
            "Footprint": prop(s, "Footprint"),
            "LCSC": prop(s, "LCSC"),
            "Manufacturer Part": prop(s, "Manufacturer Part"),
            "DNP": "yes" if dnp is not None and sym(dnp[1]) == "yes" else "",
            "Lib": sym(child(s, "lib_id")[1]),
        })
    parts.sort(key=lambda p: natural(p["Reference"]))

    w = sys.stdout.write
    w(f"# {a.sch}\n\n## Parts ({len(parts)})\n")
    for p in parts:
        flags = " [DNP]" if p["DNP"] else ""
        w(f"{p['Reference']:8} {p['Value']:22} LCSC={p['LCSC'] or '-':10} {p['Footprint']}{flags}\n")

    missing = [p["Reference"] for p in parts if not p["LCSC"] and not p["DNP"]]
    if missing:
        w(f"\nNo LCSC number (not DNP): {', '.join(missing)}\n")

    labels = set()
    for kind in ("label", "global_label", "hierarchical_label"):
        labels.update(str(n[1]) for n in children(d, kind))
    w(f"\n## Net labels ({len(labels)})\n{', '.join(sorted(labels))}\n")

    notes = [str(t[1]).replace("\n", " / ") for t in d if is_node(t, "text")]
    w(f"\n## Text notes ({len(notes)})\n")
    for t in notes:
        w(f"* {t}\n")

    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            cw = csv.DictWriter(f, fieldnames=list(parts[0].keys()))
            cw.writeheader()
            cw.writerows(parts)
        w(f"\nCSV written: {a.csv}\n")


if __name__ == "__main__":
    main()
