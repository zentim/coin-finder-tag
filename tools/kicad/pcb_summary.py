"""Read a KiCad PCB without opening KiCad.

  python tools/kicad/pcb_summary.py info              # outline, thickness, layers, counts, zones
  python tools/kicad/pcb_summary.py parts             # every footprint: ref, position, rotation, side
  python tools/kicad/pcb_summary.py pads AE1 U2       # pad positions (board coords) and nets
  python tools/kicad/pcb_summary.py near 124.5 132.3 5  # footprints within 5 mm of a point
  python tools/kicad/pcb_summary.py json out.json     # pads + courtyard boxes as JSON (for drawings)

Coordinates are KiCad board coordinates in mm (y grows downward).
Add --pcb path/to/board.kicad_pcb to read another board.
"""
import argparse
import json
import math
from collections import Counter

from kicad_common import DEFAULT_PCB, child, children, is_node, load, prop, sym, to_board


def footprints(d):
    out = []
    for fp in children(d, "footprint"):
        at = child(fp, "at")
        x, y = at[1], at[2]
        deg = at[3] if len(at) > 3 else 0
        pads = []
        for p in children(fp, "pad"):
            pa = child(p, "at")
            px, py = to_board(x, y, deg, pa[1], pa[2])
            size = child(p, "size")
            net = child(p, "net")
            drill = child(p, "drill")
            pads.append({
                "num": str(p[1]), "type": sym(p[2]), "shape": sym(p[3]),
                "x": round(px, 3), "y": round(py, 3), "w": size[1], "h": size[2],
                "angle": pa[3] if len(pa) > 3 else 0,
                "net": str(net[-1]) if net else "",
                "drill": next((v for v in (drill or [])[1:] if isinstance(v, (int, float))), 0),
            })
        crt = []
        for g in fp:
            lay = child(g, "layer") if isinstance(g, list) else None
            if lay and "CrtYd" in str(lay[1]):
                for k in ("start", "end", "center"):
                    q = child(g, k)
                    if q:
                        crt.append(to_board(x, y, deg, q[1], q[2]))
                pts = child(g, "pts")
                if pts:
                    crt += [to_board(x, y, deg, q[1], q[2]) for q in pts if is_node(q, "xy")]
        bbox = [round(min(p[0] for p in crt), 2), round(min(p[1] for p in crt), 2),
                round(max(p[0] for p in crt), 2), round(max(p[1] for p in crt), 2)] if crt else None
        out.append({
            "ref": prop(fp, "Reference"), "value": prop(fp, "Value"),
            "footprint": str(fp[1]), "x": x, "y": y, "rot": deg,
            "side": "B" if str(child(fp, "layer")[1]) == "B.Cu" else "F",
            "pads": pads, "courtyard_bbox": bbox,
        })
    return out


def outline(d):
    """Edge.Cuts extents; circles reported with center/radius."""
    xs, ys, circles = [], [], []
    for g in d:
        if not isinstance(g, list) or not g or not str(g[0]).startswith("gr_"):
            continue
        lay = child(g, "layer")
        if not lay or str(lay[1]) != "Edge.Cuts":
            continue
        if is_node(g, "gr_circle"):
            c, e = child(g, "center"), child(g, "end")
            r = math.hypot(e[1] - c[1], e[2] - c[2])
            circles.append((c[1], c[2], r))
            xs += [c[1] - r, c[1] + r]
            ys += [c[2] - r, c[2] + r]
        for k in ("start", "end", "mid"):
            q = child(g, k)
            if q and not is_node(g, "gr_circle"):
                xs.append(q[1])
                ys.append(q[2])
        pts = child(g, "pts")
        if pts:
            for q in pts:
                if is_node(q, "xy"):
                    xs.append(q[1])
                    ys.append(q[2])
    return xs, ys, circles


def cmd_info(d, fps):
    gen = child(d, "general")
    th = child(gen, "thickness")[1] if gen and child(gen, "thickness") else "?"
    layers = [str(l[1]) for l in child(d, "layers")[1:] if isinstance(l, list) and str(l[2]) == "signal"]
    xs, ys, circles = outline(d)
    print(f"Thickness: {th} mm   Copper layers: {', '.join(layers)}")
    if xs:
        print(f"Outline: x {min(xs):.2f}..{max(xs):.2f}  y {min(ys):.2f}..{max(ys):.2f}  "
              f"size {max(xs) - min(xs):.2f} x {max(ys) - min(ys):.2f} mm")
    for cx, cy, r in circles:
        print(f"  circle: center ({cx:.3f}, {cy:.3f})  diameter {2 * r:.2f} mm")
    sides = Counter(f["side"] for f in fps)
    print(f"Footprints: {len(fps)} (front {sides['F']}, back {sides['B']})   "
          f"Pads: {sum(len(f['pads']) for f in fps)}")
    print(f"Tracks: {len(children(d, 'segment')) + len(children(d, 'arc'))}   "
          f"Vias: {len(children(d, 'via'))}   Zones: {len(children(d, 'zone'))}")
    for z in children(d, "zone"):
        lay = child(z, "layer") or child(z, "layers")
        net = child(z, "net_name")
        keep = "keepout" if child(z, "keepout") else ""
        print(f"  zone {[str(v) for v in lay[1:]]} net={net[1] if net else ''} {keep}")
    no_crt = [f["ref"] for f in fps if not f["courtyard_bbox"]]
    if no_crt:
        print(f"No courtyard (DRC cannot check overlap): {', '.join(no_crt)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pcb", default=str(DEFAULT_PCB))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info")
    sub.add_parser("parts")
    sp = sub.add_parser("pads")
    sp.add_argument("refs", nargs="+")
    sn = sub.add_parser("near")
    sn.add_argument("x", type=float)
    sn.add_argument("y", type=float)
    sn.add_argument("r", type=float)
    sj = sub.add_parser("json")
    sj.add_argument("out")
    a = ap.parse_args()

    d = load(a.pcb)
    fps = footprints(d)
    if a.cmd == "info":
        cmd_info(d, fps)
    elif a.cmd == "parts":
        for f in sorted(fps, key=lambda f: f["ref"]):
            print(f"{f['ref']:8} {f['side']}  ({f['x']:8.3f}, {f['y']:8.3f})  rot {f['rot']:7.1f}  "
                  f"{f['footprint'].split(':')[-1]}")
    elif a.cmd == "pads":
        want = set(a.refs)
        for f in fps:
            if f["ref"] in want:
                for p in f["pads"]:
                    print(f"{f['ref']:8} pad {p['num']:5} {p['type']:12} ({p['x']:8.3f}, {p['y']:8.3f})  "
                          f"{p['w']}x{p['h']}  {p['net']}")
    elif a.cmd == "near":
        for f in fps:
            dist = math.hypot(f["x"] - a.x, f["y"] - a.y)
            if dist <= a.r:
                print(f"{f['ref']:8} {f['side']}  {dist:5.2f} mm  ({f['x']:.2f}, {f['y']:.2f})")
    elif a.cmd == "json":
        with open(a.out, "w", encoding="utf-8") as fo:
            json.dump(fps, fo, ensure_ascii=False)
        print(f"wrote {a.out}: {len(fps)} footprints")


if __name__ == "__main__":
    main()
