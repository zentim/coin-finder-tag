"""Run KiCad DRC from the command line and summarize the result.

  python tools/kicad/drc_summary.py            # summary by type + every error
  python tools/kicad/drc_summary.py --all      # also list warnings
  python tools/kicad/drc_summary.py --kicad-cli "D:/Software/kicad/bin/kicad-cli.exe"

Uses the rules stored in hardware/kicad/coin-finder-tag.kicad_pro.
Close the board in KiCad first if you changed rules there and have not saved.
"""
import argparse
import json
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from kicad_common import DEFAULT_PCB, find_kicad_cli


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pcb", default=str(DEFAULT_PCB))
    ap.add_argument("--kicad-cli")
    ap.add_argument("--all", action="store_true", help="list warnings too")
    a = ap.parse_args()
    cli = find_kicad_cli(a.kicad_cli)

    with tempfile.TemporaryDirectory() as tmp:
        rpt = Path(tmp) / "drc.json"
        subprocess.run([cli, "pcb", "drc", "--format", "json", "--severity-all",
                        "--schematic-parity", "-o", str(rpt), a.pcb],
                       check=True, capture_output=True)
        d = json.loads(rpt.read_text(encoding="utf-8"))

    for key in ("violations", "unconnected_items", "schematic_parity"):
        items = d.get(key, [])
        c = Counter((x["severity"], x["type"]) for x in items)
        print(f"{key}: {len(items)}")
        for (sev, typ), n in sorted(c.items()):
            print(f"  {sev:8} {typ:28} {n}")

    print()
    for x in d.get("violations", []):
        if x["severity"] != "error" and not a.all:
            continue
        print(f"[{x['severity']}] {x['type']}: {x['description']}")
        for i in x["items"]:
            p = i.get("pos", {})
            print(f"      {i['description']}  ({p.get('x', 0):.2f}, {p.get('y', 0):.2f})")


if __name__ == "__main__":
    main()
