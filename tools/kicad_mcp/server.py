"""kicad-collab MCP server, phase 1 (read-only).

Tools: status, board, sch, drc, parts.  No tool can create tracks or vias.
Run:  .venv/Scripts/python.exe tools/kicad_mcp/server.py   (stdio)
Env:  KICAD_PROJECT=path/to/x.kicad_pro   KICAD_CLI=path/to/kicad-cli
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402

from model import Board, Schematic, diff_states, f2, natural, parse_netlist, size_code  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CACHE = HERE / ".cache"


def _project() -> Path:
    env = os.environ.get("KICAD_PROJECT")
    if env:
        return Path(env).resolve()
    found = sorted((REPO / "hardware" / "kicad").glob("*.kicad_pro"))
    if not found:
        raise SystemExit("no .kicad_pro found; set KICAD_PROJECT")
    return found[0]


PRO = _project()
PDIR, STEM = PRO.parent, PRO.stem
PCB, SCH = PDIR / f"{STEM}.kicad_pcb", PDIR / f"{STEM}.kicad_sch"


def _kicad_cli():
    sys.path.insert(0, str(REPO / "tools" / "kicad"))
    from kicad_common import find_kicad_cli
    try:
        return find_kicad_cli()
    except SystemExit:
        return None


CLI = _kicad_cli()
NOWIN = 0x08000000 if os.name == "nt" else 0   # CREATE_NO_WINDOW


def run_cli(args, timeout=120):
    if not CLI:
        raise RuntimeError("kicad-cli not found; set KICAD_CLI")
    r = subprocess.run([CLI, *args], capture_output=True, timeout=timeout, creationflags=NOWIN)
    if r.returncode not in (0, 5):   # 5 = DRC/ERC found violations
        raise RuntimeError(f"kicad-cli {args[0]} {args[1]} failed: "
                           f"{r.stderr.decode('utf-8', 'replace')[-300:]}")
    return r


# ---- live KiCad connection ------------------------------------------------
class Live:
    def __init__(self):
        self.kicad = None
        self.err = ""

    def board(self):
        """Live kipy Board or None (sets self.err)."""
        if os.environ.get("KICAD_MCP_NO_LIVE"):
            self.err = "live mode disabled (KICAD_MCP_NO_LIVE)"
            return None
        try:
            from kipy import KiCad
            if self.kicad is None:
                self.kicad = KiCad(timeout_ms=4000)
            self.kicad.ping()
            return self.kicad.get_board()
        except Exception as e:   # KiCad closed, no board open, API disabled
            self.kicad = None
            msg = str(e)
            self.err = ("KiCad not running or API server disabled" if "connect" in msg.lower()
                        or "timed out" in msg.lower() else msg[:160])
            return None


LIVE = Live()


class State:
    board: Board | None = None
    board_live = False
    board_name = ""
    sch: Schematic | None = None
    sch_mtime = 0.0
    nets: dict | None = None
    nets_mtime = 0.0
    seen: dict | None = None        # footprint_state at last status/board call
    drc_last: dict | None = None    # {"t": time, "keys": set, "counts": Counter, "unconnected": n}
    jlc: dict = {}


S = State()


def get_board(prefer_live=True) -> Board:
    kb = LIVE.board() if prefer_live else None
    if kb is not None:
        txt = kb.get_as_string()
        S.board_live, S.board_name = True, kb.name
        if S.board is None or S.board.hash != _h(txt):
            S.board = Board(txt, "live")
        return S.board
    S.board_live = False
    txt = PCB.read_text(encoding="utf-8")
    if S.board is None or S.board.hash != _h(txt) or S.board.source != "file":
        S.board = Board(txt, "file")
    return S.board


def _h(txt):
    import hashlib
    return hashlib.sha1(txt.encode("utf-8")).hexdigest()


def get_sch() -> Schematic:
    m = SCH.stat().st_mtime
    if S.sch is None or m != S.sch_mtime:
        S.sch, S.sch_mtime = Schematic(SCH), m
    return S.sch


def get_sch_nets() -> dict:
    m = SCH.stat().st_mtime
    if S.nets is None or m != S.nets_mtime:
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "n.net"
            run_cli(["sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(SCH)])
            S.nets = parse_netlist(out.read_text(encoding="utf-8"))
        S.nets_mtime = m
    return S.nets


def page(lines, limit, offset=0, unit="rows"):
    tot = len(lines)
    body = lines[offset:offset + limit]
    if offset + limit < tot:
        body.append(f"…{tot - offset - limit} more {unit} (offset={offset + limit})")
    return "\n".join(body) if body else "(none)"


def parse_at(at: str, b: Board):
    """'x,y' or a reference designator -> (x, y)."""
    if at in b.parts:
        p = b.parts[at]
        return p.x, p.y
    try:
        x, y = (float(v) for v in at.replace(" ", "").split(","))
        return x, y
    except ValueError:
        raise ValueError(f"at='{at}': use 'x,y' in mm or a reference like U2")


mcp = MCPServer("kicad", instructions=(
    "Read-only access to the KiCad project (phase 1). Units mm, KiCad board coords "
    "(y grows downward), angles in degrees. Parts are identified by reference (U2). "
    "Call status first; it reports what the user changed in KiCad since your last look. "
    "There is intentionally no routing tool: never try to create tracks or vias."))


# Plain-text results only (no duplicated structured output); all phase-1 tools are read-only.
read_tool = mcp.tool(structured_output=False, annotations=ToolAnnotations(readOnlyHint=True))


# ---- tools ----------------------------------------------------------------
@read_tool
def status() -> str:
    """Connection, board summary, user's selection, edits since last look, unsaved edits, last DRC."""
    out = []
    b = get_board()
    if S.board_live:
        v = LIVE.kicad.get_version()
        match = "" if S.board_name == PCB.name else f"  WARNING open board is {S.board_name}, project is {PCB.name}"
        out.append(f"live: KiCad {v} PCB editor, board {S.board_name}{match}")
    else:
        out.append(f"file mode ({LIVE.err}); reading {PCB.name} from disk")
    bb = b.edge.bounds()
    shape = ""
    if b.edge.circles and not b.edge.segs:
        shape = f"round Ø{2 * b.edge.circles[0][2]:.2f}"
    elif bb:
        shape = f"{bb[2] - bb[0]:.2f}x{bb[3] - bb[1]:.2f}"
    sides = Counter(p.side for p in b.parts.values())
    out.append(f"board {shape} mm, {b.thickness} mm thick, {len(b.copper)} Cu layers; parts {len(b.parts)} "
               f"(F {sides['F']}, B {sides['B']}); tracks {b.tracks}, vias {b.vias}, zones {len(b.zones)}")
    if S.board_live:
        try:
            sel = LIVE.kicad.get_board().get_selection()
            refs = sorted({it.reference_field.text.value for it in sel if hasattr(it, "reference_field")},
                          key=natural)
            out.append(f"selection: {', '.join(refs) if refs else ('none' if not sel else f'{len(sel)} non-footprint items')}")
        except Exception:
            pass
        disk = Board(PCB.read_text(encoding="utf-8"), "file")
        d = diff_states(disk.footprint_state(), b.footprint_state())
        extra = "" if (disk.tracks, disk.vias, len(disk.zones)) == (b.tracks, b.vias, len(b.zones)) else " +other items"
        out.append(f"unsaved vs disk: {d or 'no footprint changes'}{extra}")
    cur = b.footprint_state()
    if S.seen is not None:
        d = diff_states(S.seen, cur)
        out.append(f"changed since your last look: {d or 'nothing'}")
    S.seen = cur
    if S.drc_last:
        c = S.drc_last["counts"]
        age = int(time.time() - S.drc_last["t"])
        out.append(f"last drc ({age}s ago): {c['error']} errors, {c['warning']} warnings, "
                   f"{S.drc_last['unconnected']} unconnected")
    return "\n".join(out)


BOARD_WHAT = "summary|parts|part|pads|nets|net|near|edge|overlap|zones"


@read_tool
def board(what: str = "summary", refs: str = "", net: str = "", at: str = "", r: float = 5.0,
          side: str = "", limit: int = 30, offset: int = 0) -> str:
    """PCB queries (live board incl. unsaved edits). what: summary|parts|part|pads|nets|net|near|edge|overlap|zones.
    refs='U2,AE1' (part,pads); net='GND' (net); at='x,y' or ref, r mm (near); side F|B filter (parts,edge)."""
    b = get_board()
    S.seen = b.footprint_state()
    want = [s.strip() for s in refs.replace(" ", ",").split(",") if s.strip()]
    for w in want:
        if w not in b.parts:
            return f"ERR unknown ref {w}. board(what='parts') lists refs."
    ps = [p for p in b.sorted_parts() if not side or p.side == side.upper()]

    if what == "summary":
        return status()
    if what == "parts":
        lines = [f"{p.ref} {p.side} {f2(p.x)},{f2(p.y)} {p.rot:g}° {p.value} {p.fp_name}"
                 + (" L" if p.locked else "") + (" DNP" if p.dnp else "") for p in ps]
        return "ref side x,y rot value footprint (L=locked)\n" + page(lines, limit, offset)
    if what == "part":
        if not want:
            return "ERR refs required"
        out = []
        for ref in want:
            p = b.parts[ref]
            bbx, real = p.bbox()
            d, pn = b.part_edge_dist(p)
            near = sorted(((math.hypot(q.x - p.x, q.y - p.y), q.ref) for q in b.parts.values() if q is not p))[:4]
            out.append(f"{p.ref} {p.value} | {p.footprint} | {p.side} {f2(p.x)},{f2(p.y)} {p.rot:g}°"
                       + (" locked" if p.locked else "") + (" DNP" if p.dnp else ""))
            if p.fields:
                out.append("  fields: " + "; ".join(f"{k}={v}" for k, v in p.fields.items()
                                                    if k not in ("Datasheet", "Description"))[:300])
            out.append(f"  {'courtyard' if real else 'pad bbox (no courtyard)'} "
                       f"{f2(bbx[2] - bbx[0])}x{f2(bbx[3] - bbx[1])} at {f2(bbx[0])},{f2(bbx[1])}..{f2(bbx[2])},{f2(bbx[3])}")
            if pn is not None:
                out.append(f"  closest pad to edge: {pn} {f2(d)} mm")
            out.append("  nearest: " + ", ".join(f"{q} {f2(dd)}" for dd, q in near))
            nets = sorted({pd.net for pd in p.pads if pd.net})
            out.append(f"  nets: {', '.join(nets)}")
        return "\n".join(out)
    if what == "pads":
        if not want:
            return "ERR refs required"
        lines = []
        for ref in want:
            for pd in b.parts[ref].pads:
                lines.append(f"{ref}.{pd.num or '-'} {pd.kind} {f2(pd.x)},{f2(pd.y)} {pd.w:g}x{pd.h:g}"
                             + (f" {pd.angle:g}°" if pd.angle else "") + f" {pd.net or '-'}")
        return "pad type x,y size [angle] net\n" + page(lines, limit, offset)
    if what == "nets":
        nets = b.nets()
        rows = sorted(nets.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        lines = [f"{n} {len(v)}: " + " ".join(sorted({f'{p.ref}.{p.num}' for p in v}, key=natural)[:8])
                 + (" …" if len(v) > 8 else "") for n, v in rows]
        return "net pads: members\n" + page(lines, limit, offset)
    if what == "net":
        if not net:
            return "ERR net required"
        pads = b.nets().get(net)
        if pads is None:
            cand = [n for n in b.nets() if net.lower() in n.lower()]
            return f"ERR no net '{net}'. Similar: {', '.join(cand[:10]) or 'none'}"
        lines = [f"{p.ref}.{p.num} {b.parts[p.ref].side} {f2(p.x)},{f2(p.y)}" for p in
                 sorted(pads, key=lambda p: natural(p.ref))]
        return f"{net}: {len(pads)} pads\n" + page(lines, limit, offset)
    if what == "near":
        if not at:
            return "ERR at required ('x,y' or ref)"
        x, y = parse_at(at, b)
        rows = sorted((math.hypot(p.x - x, p.y - y), p) for p in ps if p.ref != at)
        lines = [f"{p.ref} {p.side} {f2(d)} mm @ {f2(p.x)},{f2(p.y)} {p.value}" for d, p in rows if d <= r]
        return f"within {r:g} mm of {at}:\n" + page(lines, limit, offset)
    if what == "edge":
        rows = []
        for p in ps:
            d, pn = b.part_edge_dist(p)
            if pn is not None:
                rows.append((d, p, pn))
        rows.sort(key=lambda t: t[0])
        lines = [f"{p.ref}.{pn} {p.side} {f2(d)} mm" + ("  <0.30 JLC" if d < 0.3 else "") for d, p, pn in rows]
        return "closest copper pad to board edge, ascending\n" + page(lines, limit, offset)
    if what == "overlap":
        ov = b.overlaps()
        lines = [f"{a.ref} x {c.ref} ({a.side}) {f2(ox)}x{f2(oy)} mm" + ("" if real else " [pad bbox, no courtyard]")
                 for a, c, ox, oy, real in ov]
        return "same-side footprint overlaps\n" + page(lines, limit, offset)
    if what == "zones":
        if not b.zones:
            return "(no zones / rule areas)"
        return "\n".join(f"{'keepout' if z['keepout'] else 'zone'} {z['name'] or '-'} net={z['net'] or '-'} "
                         f"layers={','.join(z['layers'])}"
                         + (f" {z['keepout']}" if z["keepout"] else "") for z in b.zones)
    return f"ERR what must be one of {BOARD_WHAT}"


@read_tool
def sch(what: str = "parts", refs: str = "", net: str = "", query: str = "",
        limit: int = 40, offset: int = 0) -> str:
    """Schematic queries (file on disk). what: parts|part|nets|net|labels|notes|issues.
    query filters parts/nets by substring; refs='C9,R3' (part); net='VBAT' (net).
    issues: missing LCSC, footprint size vs LCSC package (looks parts up at JLCPCB, cached)."""
    s = get_sch()
    want = [v.strip() for v in refs.replace(" ", ",").split(",") if v.strip()]
    q = query.lower()
    if what == "parts":
        rows = [p for p in s.parts if not q or q in json.dumps(p, ensure_ascii=False).lower()]
        lines = [f"{p['ref']} {p['value']} {p['lcsc'] or '-'} {p['footprint'].split(':')[-1]}"
                 + (" DNP" if p["dnp"] else "") for p in rows]
        return "ref value LCSC footprint\n" + page(lines, limit, offset)
    if what == "part":
        out = []
        for ref in want:
            p = next((x for x in s.parts if x["ref"] == ref), None)
            if not p:
                out.append(f"ERR unknown ref {ref}")
                continue
            f = {k: v for k, v in p["fields"].items() if v and k not in ("Reference",)}
            out.append(f"{ref} lib={p['lib']}" + (" DNP" if p["dnp"] else "") + "\n  "
                       + "\n  ".join(f"{k}: {v[:160]}" for k, v in f.items()))
        try:
            nets = get_sch_nets()
            for ref in want:
                pins = sorted(((pin, fn, n) for n, nodes in nets.items() for r_, pin, fn in nodes if r_ == ref),
                              key=lambda t: natural("P" + t[0]))
                out.append(f"  pins {ref}: " + ", ".join(f"{pin}{_fn(pin, fn)}={_net(n)}" for pin, fn, n in pins))
        except Exception as e:
            out.append(f"  (pins unavailable: {e})")
        return "\n".join(out) or "ERR refs required"
    if what in ("nets", "net"):
        nets = get_sch_nets()
        if what == "net":
            nodes = nets.get(net)
            if nodes is None:
                cand = [n for n in nets if net.lower() in n.lower()]
                return f"ERR no net '{net}'. Similar: {', '.join(cand[:10]) or 'none'}"
            return f"{net}: " + ", ".join(f"{r_}.{pin}" + (f"({_fn(pin, fn)[1:]})" if _fn(pin, fn) else "")
                                          for r_, pin, fn in sorted(nodes, key=lambda t: natural(t[0])))
        rows = sorted(((n, v) for n, v in nets.items() if not q or q in n.lower()),
                      key=lambda kv: (-len(kv[1]), kv[0]))
        lines = [f"{n} {len(v)}: " + " ".join(f"{a}.{b_}" for a, b_, _ in sorted(v, key=lambda t: natural(t[0]))[:8])
                 + (" …" if len(v) > 8 else "") for n, v in rows]
        return "net nodes: members\n" + page(lines, limit, offset)
    if what == "labels":
        return ", ".join(f"{k}({v[0]})" for k, v in sorted(s.labels.items()))
    if what == "notes":
        return page([f"- {t[:300]}" for t in s.notes], limit, offset, "notes")
    if what == "issues":
        out = []
        bom = [p for p in s.parts if p["in_bom"] and not p["dnp"]]
        miss = [p["ref"] for p in bom if not p["lcsc"]]
        if miss:
            out.append(f"no LCSC (in BOM, not DNP): {', '.join(miss)}")
        # Economic PCBA assembles one side only: back-side parts must be excluded (hand-soldered).
        try:
            b = get_board()
            back = [p for p in b.sorted_parts() if p.side == "B"]
            bad = [p.ref for p in back if p.fields.get("LCSC") and not (p.no_bom and p.no_pos)]
            hand = [p.ref for p in back if p.fields.get("LCSC") and p.no_bom and p.no_pos]
            if bad:
                out.append(f"back side, still in BOM/CPL: {', '.join(bad)} (economic PCBA is one side; "
                           "move to front, or exclude from BOM and position files and hand-solder)")
            if hand:
                out.append(f"back side, excluded from BOM/CPL (hand-solder): {', '.join(hand)}")
        except Exception as e:
            out.append(f"(board check skipped: {e})")
        codes = sorted({p["lcsc"] for p in bom if p["lcsc"]})
        info, err = jlc_lookup(codes)
        if err:
            out.append(f"JLCPCB lookup unavailable for {len([c for c in codes if c not in info])} codes: {err}; "
                       "package/stock/MPN checks skipped for those")
        mism = {}
        for p in bom:
            if not p["lcsc"]:
                continue
            i = info.get(p["lcsc"])
            if not i:
                if not err:
                    out.append(f"{p['ref']} {p['lcsc']}: not found at JLCPCB")
                continue
            fs, ls = size_code(p["footprint"]), size_code(i["pkg"])
            if fs and ls and fs != ls:
                out.append(f"{p['ref']} footprint {fs} but {p['lcsc']} is {ls} ({i['mpn']})")
            if i["stock"] == 0:
                out.append(f"{p['ref']} {p['lcsc']} out of stock")
            mpn = p["fields"].get("Manufacturer Part", "").strip()
            if mpn and i["mpn"] and _norm(mpn) != _norm(i["mpn"]):
                mism.setdefault((p["lcsc"], mpn, i["mpn"], i["pkg"]), []).append(p["ref"])
        for (code, mpn, real, pkg), rs in mism.items():
            out.append(f"{','.join(rs)} {code}: field MPN {mpn} but JLC part is {real} ({pkg}); JLC builds by LCSC code")
        known = [c for c in codes if c in info]
        ext = [c for c in known if info[c].get("lib") == "extended"]
        out.append(f"extended parts ({len(ext)} of {len(known)} checked, setup fee each): {', '.join(ext) or 'none'}")
        return "\n".join(out)
    return "ERR what must be parts|part|nets|net|labels|notes|issues"


def _norm(s):
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def _fn(pin, fn):
    """Pin function suffix, dropping noise like '2_2' or a trailing '_<pin>'."""
    if not fn or fn == pin or re.fullmatch(r"\d+_\d+", fn):
        return ""
    if fn.endswith("_" + pin):
        fn = fn[: -len(pin) - 1]
    return "/" + fn


def _net(n):
    return "NC" if n.startswith("unconnected-") else n


def _short_drc(desc: str):
    """Pull 'required/actual' numbers out of a (possibly localized) DRC description."""
    nums = re.findall(r"(\d+\.\d+)\s*mm", desc)
    if len(nums) >= 2:
        return f"need {float(nums[0]):g} got {float(nums[-1]):g}"
    return desc[:70]


@read_tool
def drc(mode: str = "summary", types: str = "", refs: str = "", severity: str = "error",
        limit: int = 25, offset: int = 0) -> str:
    """Run DRC on the live board (unsaved edits included) with the project's rules.
    mode: summary (counts + change since last run) | list (one line per violation) | new (only new since last run).
    types='clearance,edge_clearance' filter; refs='U2' filter; severity error|warning|all (list/new)."""
    b = get_board()
    with tempfile.TemporaryDirectory() as t:
        tp = Path(t)
        snap = tp / f"{STEM}.kicad_pcb"
        if S.board_live:
            snap.write_text(LIVE.kicad.get_board().get_as_string(), encoding="utf-8")
        else:
            shutil.copy(PCB, snap)
        for ext in (".kicad_pro", ".kicad_dru", ".kicad_sch", ".kicad_prl"):
            if (PDIR / f"{STEM}{ext}").exists():
                shutil.copy(PDIR / f"{STEM}{ext}", tp / f"{STEM}{ext}")
        for tbl in ("fp-lib-table", "sym-lib-table"):
            if (PDIR / tbl).exists():
                txt = (PDIR / tbl).read_text(encoding="utf-8").replace("${KIPRJMOD}", PDIR.as_posix())
                (tp / tbl).write_text(txt, encoding="utf-8")
        rpt = tp / "drc.json"
        run_cli(["pcb", "drc", "--format", "json", "--units", "mm", "--severity-all",
                 "--schematic-parity", "-o", str(rpt), str(snap)], timeout=300)
        d = json.loads(rpt.read_text(encoding="utf-8"))

    def label(item):
        return b.uuid_map.get(item.get("uuid", ""), item.get("description", "?")[:30])

    vs = []
    for v in d.get("violations", []) + d.get("schematic_parity", []):
        items = [label(i) for i in v.get("items", [])]
        its = v.get("items", [])
        pi = next((i for i in its if b.uuid_map.get(i.get("uuid", ""), "Edge") != "Edge"), its[0] if its else {})
        pos = pi.get("pos", {})
        key = (v["type"], tuple(sorted(items)))
        vs.append({"type": v["type"], "sev": v["severity"], "items": items, "key": key,
                   "pos": (pos.get("x", 0), pos.get("y", 0)), "msg": _short_drc(v.get("description", ""))})
    unconn = len(d.get("unconnected_items", []))
    counts = Counter(v["sev"] for v in vs)
    keys = {v["key"] for v in vs}
    prev = S.drc_last
    S.drc_last = {"t": time.time(), "keys": keys, "counts": counts, "unconnected": unconn}

    src = "live board" if S.board_live else "file"
    if mode == "summary":
        by = Counter((v["sev"], v["type"]) for v in vs)
        out = [f"DRC ({src}): {counts['error']} errors, {counts['warning']} warnings, {unconn} unconnected"]
        if prev:
            new, gone = len(keys - prev["keys"]), len(prev["keys"] - keys)
            out.append(f"since last run: +{new} new, -{gone} fixed")
        out += [f"  {sev} {typ} {n}" for (sev, typ), n in sorted(by.items(), key=lambda kv: (kv[0][0], -kv[1]))]
        out.append("next: drc(mode='list', types=...) for locations")
        return "\n".join(out)
    if mode not in ("list", "new"):
        return "ERR mode must be summary|list|new"
    tset = {x.strip() for x in types.split(",") if x.strip()}
    rset = {x.strip() for x in refs.replace(" ", ",").split(",") if x.strip()}
    sel = []
    for v in vs:
        if mode == "new" and prev and v["key"] in prev["keys"]:
            continue
        if severity != "all" and v["sev"] != severity:
            continue
        if tset and v["type"] not in tset:
            continue
        if rset and not any(i.split(".")[0] in rset for i in v["items"]):
            continue
        sel.append(v)
    lines = [f"{v['type']} {' / '.join(v['items'])} @{f2(v['pos'][0])},{f2(v['pos'][1])} {v['msg']}" for v in sel]
    return f"{len(sel)} {severity} violations ({src})\n" + page(lines, limit, offset, "violations")


# ---- JLCPCB parts ----------------------------------------------------------
JLC_URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"


def _jlc_search(keyword: str, size: int = 25):
    body = json.dumps({"keyword": keyword, "currentPage": 1, "pageSize": size}).encode()
    req = urllib.request.Request(JLC_URL, data=body, headers={
        "Content-Type": "application/json", "User-Agent": "kicad-collab-mcp"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.load(r)
    out = []
    for c in (d.get("data") or {}).get("componentPageInfo", {}).get("list") or []:
        desc = (c.get("describe") or "").replace(c.get("firstSortName") or "\0", "").replace("ROHS", "").strip()
        lib = c.get("componentLibraryType")
        out.append({
            "code": c.get("componentCode"), "mpn": c.get("componentModelEn") or "",
            "brand": c.get("componentBrandEn") or "", "pkg": c.get("componentSpecificationEn") or "",
            "lib": "basic" if lib == "base" else ("preferred" if c.get("preferredComponentFlag") else "extended"),
            "stock": c.get("stockCount") or 0, "price": c.get("initialPrice"),
            "desc": re.sub(r"\s+", " ", desc), "cat": c.get("firstSortName") or "",
        })
    return out


def jlc_lookup(codes):
    """LCSC code -> part info, cached on disk for 7 days.
    Returns (info, error). error is '' or a short reason when JLCPCB could not be reached;
    codes missing from info are then 'unknown', not 'not found'.
    KICAD_MCP_OFFLINE=1 skips the network and uses the cache only."""
    CACHE.mkdir(exist_ok=True)
    cf = CACHE / "jlc_parts.json"
    cache = json.loads(cf.read_text(encoding="utf-8")) if cf.exists() else {}
    now = time.time()
    todo = [c for c in codes if c not in cache or now - cache[c].get("_t", 0) > 7 * 86400]
    err = ""
    if todo and os.environ.get("KICAD_MCP_OFFLINE"):
        err = "offline mode (KICAD_MCP_OFFLINE)"
        todo = []

    def one(code):
        try:
            hit = next((x for x in _jlc_search(code, 5) if x["code"] == code), None)
            return code, hit, ""
        except Exception as e:
            return code, None, f"{type(e).__name__}: {str(e)[:80]}"
    if todo:
        fails = 0
        with ThreadPoolExecutor(8) as ex:
            for code, hit, e in ex.map(one, todo):
                if hit:
                    cache[code] = {**hit, "_t": now}
                if e:
                    fails, err = fails + 1, e
        if fails < len(todo):
            err = "" if not fails else f"{fails} lookups failed ({err})"
        cf.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return {c: cache[c] for c in codes if c in cache}, err


def _stock(n):
    return f"{n / 1e6:.1f}M" if n >= 1e6 else (f"{n / 1e3:.0f}k" if n >= 1e3 else str(n))


@read_tool
def parts(query: str, package: str = "", basic_only: bool = False, min_stock: int = 100, limit: int = 8) -> str:
    """Search JLCPCB assembly parts. query: keywords ('100nF 16V X7R', 'TPS7A02 3.3') or an LCSC code ('C1525').
    package='0402' filters; basic_only skips extended parts (extended = setup fee each). Prices USD @1pc."""
    try:
        kw = query if not package or package.lower() in query.lower() else f"{query} {package}"
        rows = _jlc_search(kw, 50 if (package or basic_only) else max(limit * 2, 10))
    except Exception as e:
        return f"ERR JLCPCB search failed: {e}"
    if package:
        rows = [x for x in rows if package.lower() in x["pkg"].lower()]
    if basic_only:
        rows = [x for x in rows if x["lib"] in ("basic", "preferred")]
    rows = [x for x in rows if x["stock"] >= min_stock or x["code"] == query.strip().upper()]
    rank = {"basic": 0, "preferred": 1, "extended": 2}
    rows.sort(key=lambda x: (rank[x["lib"]], -x["stock"]))
    lines = [f"{x['code']} {x['lib']} stock {_stock(x['stock'])} ${x['price']} {x['pkg']} | {x['mpn']} "
             f"({x['brand']}) | {x['desc'][:90]}" for x in rows[:limit]]
    return "LCSC lib stock price pkg | MPN (brand) | description\n" + ("\n".join(lines) or "(no match)")


if __name__ == "__main__":
    mcp.run()
