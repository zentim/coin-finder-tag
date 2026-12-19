"""Board edit helper for the kicad MCP server (phase 2, file backend).

Runs under KiCad's own Python (it needs the pcbnew module), never inside the
MCP server's venv.  The server writes a JSON list of operations, this script
applies them to a copy of the board and saves it, and the server checks the
result before anything reaches the real file.

    python pcb_edit.py IN.kicad_pcb OPS.json OUT.kicad_pcb

Allowed operations (anything else is refused):
    {"op": "place", "ref": "U2", "x": 130.1, "y": 141.9, "rot": 90, "side": "F", "lock": false}
    {"op": "keepout_add", "name": "ANT_KEEPOUT", "pts": [[x, y], ...],
     "layers": ["F.Cu", "B.Cu"], "forbid": ["vias", "zone_fills"]}
    {"op": "keepout_remove", "name": "ANT_KEEPOUT"}

There is deliberately no operation that creates tracks, arcs or vias.
Prints one JSON object: {"ok": bool, "errors": [...], "done": [...]}.
"""
import json
import os
import sys

_KEEP = []   # removed pcbnew objects must stay alive until exit (else segfault)
FORBID = {"tracks", "vias", "pads", "zone_fills", "footprints"}


def main():
    import pcbnew

    src, ops_path, dst = sys.argv[1:4]
    ops = json.load(open(ops_path, encoding="utf-8"))
    b = pcbnew.LoadBoard(src)
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    mm = pcbnew.FromMM
    errors, done = [], []

    for o in ops:
        kind = o.get("op")
        if kind == "place":
            f = fps.get(o.get("ref"))
            if f is None:
                errors.append(f"place {o.get('ref')}: no such part")
                continue
            if "side" in o and (o["side"] == "B") != f.IsFlipped():
                f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
            if "rot" in o:
                f.SetOrientationDegrees(float(o["rot"]))
            if "x" in o or "y" in o:
                p = f.GetPosition()
                x = mm(float(o["x"])) if "x" in o else p.x
                y = mm(float(o["y"])) if "y" in o else p.y
                f.SetPosition(pcbnew.VECTOR2I(x, y))
            if "lock" in o:
                f.SetLocked(bool(o["lock"]))
            done.append(f"place {o['ref']}")
        elif kind == "keepout_add":
            name, pts = o.get("name", ""), o.get("pts") or []
            bad = set(o.get("forbid", [])) - FORBID
            if not name or len(pts) < 3 or bad:
                errors.append(f"keepout_add {name}: need name, >=3 points, forbid in {sorted(FORBID)}")
                continue
            z = pcbnew.ZONE(b)
            z.SetIsRuleArea(True)
            z.SetZoneName(name)
            ls = pcbnew.LSET()
            for lay in o.get("layers", ["F.Cu", "B.Cu"]):
                lid = b.GetLayerID(lay)
                if lid < 0:
                    errors.append(f"keepout_add {name}: unknown layer {lay}")
                    break
                ls.AddLayer(lid)
            else:
                fb = set(o.get("forbid", ["vias", "zone_fills"]))
                z.SetLayerSet(ls)
                z.SetDoNotAllowTracks("tracks" in fb)
                z.SetDoNotAllowVias("vias" in fb)
                z.SetDoNotAllowPads("pads" in fb)
                z.SetDoNotAllowZoneFills("zone_fills" in fb)
                z.SetDoNotAllowFootprints("footprints" in fb)
                ol = z.Outline()
                ol.NewOutline()
                for x, y in pts:
                    ol.Append(mm(float(x)), mm(float(y)))
                b.Add(z)
                done.append(f"keepout_add {name}")
        elif kind == "keepout_remove":
            name = o.get("name", "")
            hit = [z for z in b.Zones() if z.GetIsRuleArea() and z.GetZoneName() == name]
            if not hit:
                errors.append(f"keepout_remove {name}: no rule area with that name")
                continue
            for z in hit:
                b.Remove(z)
                _KEEP.append(z)
            done.append(f"keepout_remove {name} ({len(hit)})")
        else:
            errors.append(f"refused op {kind!r}: only place, keepout_add, keepout_remove")

    if not errors:
        pcbnew.SaveBoard(dst, b)
    print(json.dumps({"ok": not errors, "errors": errors, "done": done}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:   # report, never hang the server
        print(json.dumps({"ok": False, "errors": [f"{type(e).__name__}: {e}"], "done": []}))
    sys.stdout.flush()
    os._exit(0)   # skip pcbnew teardown (it can segfault)
