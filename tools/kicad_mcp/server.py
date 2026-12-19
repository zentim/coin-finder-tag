"""kicad-collab MCP server, phases 1 and 2.

Read tools: status, board, sch, drc, parts.  Write tools: place, keepout, rules, undo.
No tool can create tracks or vias: every board write is checked against the copper
signature (all tracks, arcs and vias) and refused if it changed.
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

from model import Board, Schematic, diff_states, f2, natural, parse_netlist, point_in_poly, size_code  # noqa: E402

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
    "Access to the KiCad project. Read tools: status, board, sch, drc, parts. Write tools "
    "(phase 2): place, keepout, rules, undo; always preview first, apply only what the user "
    "asked for. Units mm, KiCad board coords "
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


def _project_copy(tp: Path, pcb_text: str) -> Path:
    """Write pcb_text plus the project's side files into tp; return the board path."""
    snap = tp / f"{STEM}.kicad_pcb"
    snap.write_text(pcb_text, encoding="utf-8")
    for ext in (".kicad_pro", ".kicad_dru", ".kicad_sch", ".kicad_prl"):
        if (PDIR / f"{STEM}{ext}").exists():
            shutil.copy(PDIR / f"{STEM}{ext}", tp / f"{STEM}{ext}")
    for tbl in ("fp-lib-table", "sym-lib-table"):
        if (PDIR / tbl).exists():
            txt = (PDIR / tbl).read_text(encoding="utf-8").replace("${KIPRJMOD}", PDIR.as_posix())
            (tp / tbl).write_text(txt, encoding="utf-8")
    return snap


def _drc_run(pcb_text: str, b: Board):
    """Run kicad-cli DRC on pcb_text; return (violations, unconnected count)."""
    with tempfile.TemporaryDirectory() as t:
        tp = Path(t)
        snap = _project_copy(tp, pcb_text)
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
    return vs, len(d.get("unconnected_items", []))


def _vline(v):
    return f"{v['type']} {' / '.join(v['items'])} @{f2(v['pos'][0])},{f2(v['pos'][1])} {v['msg']}"


def _board_text():
    """Current board text: live editor (unsaved edits included) or the file."""
    get_board()
    return LIVE.kicad.get_board().get_as_string() if S.board_live else PCB.read_text(encoding="utf-8")


@read_tool
def drc(mode: str = "summary", types: str = "", refs: str = "", severity: str = "error",
        limit: int = 25, offset: int = 0) -> str:
    """Run DRC on the live board (unsaved edits included) with the project's rules.
    mode: summary (counts + change since last run) | list (one line per violation) | new (only new since last run).
    types='clearance,edge_clearance' filter; refs='U2' filter; severity error|warning|all (list/new)."""
    b = get_board()
    vs, unconn = _drc_run(_board_text(), b)
    counts = Counter(v["sev"] for v in vs)
    keys = {v["key"] for v in vs}
    prev = S.drc_last
    S.drc_last = {"t": time.time(), "keys": keys, "counts": counts, "unconnected": unconn,
                  "hash": b.hash, "vs": vs}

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
    lines = [_vline(v) for v in sel]
    return f"{len(sel)} {severity} violations ({src})\n" + page(lines, limit, offset, "violations")


# ---- JLCPCB parts ----------------------------------------------------------
JLC_URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"


def _jlc_search(keyword: str, size: int = 25, basic: bool = False):
    q = {"keyword": keyword, "currentPage": 1, "pageSize": size}
    if basic:
        q["componentLibraryType"] = "base"   # filter at JLCPCB; relevance ranking buries basic parts otherwise
    body = json.dumps(q).encode()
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
        rows = _jlc_search(kw, 50 if (package or basic_only) else max(limit * 2, 10), basic=basic_only)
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


# ---- phase 2: safe write tools ---------------------------------------------
# Every write goes through the same gate: the edit is first applied to a copy,
# the copper signature (all tracks, arcs and vias) must be unchanged, checks and
# a DRC delta are reported, and only mode='apply' touches the real board.
# There is no operation that creates copper: the MCP never routes.
write_tool = mcp.tool(structured_output=False,
                      annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
JOURNAL = PDIR / "ai-journal.md"
HISTORY = CACHE / "history.json"
BACKUPS = CACHE / "backups"
KO_KEYS = {"tracks": "tracks", "vias": "vias", "pads": "pads", "zone_fills": "copperpour",
           "footprints": "footprints"}


def _kicad_python():
    """KiCad's bundled Python (has pcbnew).  Override with KICAD_PYTHON."""
    if getattr(_kicad_python, "found", None) is not None:
        return _kicad_python.found
    cands = [os.environ.get("KICAD_PYTHON")]
    if CLI:
        d = Path(CLI).parent
        cands += [d / "python.exe", d / "python3",
                  d.parent / "Frameworks/Python.framework/Versions/Current/bin/python3"]
    cands += [r"C:\Program Files\KiCad\10.0\bin\python.exe",
              "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3",
              "/usr/bin/python3", shutil.which("python3")]
    _kicad_python.found = ""
    for c in cands:
        if not c or not Path(c).exists():
            continue
        r = subprocess.run([str(c), "-c", "import pcbnew"], capture_output=True, timeout=60,
                           creationflags=NOWIN)
        if r.returncode == 0:
            _kicad_python.found = str(c)
            break
    return _kicad_python.found


def _run_edit(pcb_text: str, ops: list):
    """Apply ops to a copy of pcb_text with KiCad's pcbnew; return (new_text, result)."""
    py = _kicad_python()
    if not py:
        return None, {"ok": False, "errors": ["KiCad Python with pcbnew not found; set KICAD_PYTHON"]}
    with tempfile.TemporaryDirectory() as t:
        tp = Path(t)
        src, dst, opf = tp / "in.kicad_pcb", tp / "out.kicad_pcb", tp / "ops.json"
        src.write_text(pcb_text, encoding="utf-8")
        opf.write_text(json.dumps(ops), encoding="utf-8")
        r = subprocess.run([py, str(HERE / "pcb_edit.py"), str(src), str(opf), str(dst)],
                           capture_output=True, timeout=180, creationflags=NOWIN)
        out = r.stdout.decode("utf-8", "replace").strip().splitlines()
        try:
            res = json.loads(out[-1])
        except (IndexError, ValueError):
            return None, {"ok": False, "errors": [f"edit helper failed: "
                                                  f"{r.stderr.decode('utf-8', 'replace')[-300:]}"]}
        if not res.get("ok"):
            return None, res
        return dst.read_text(encoding="utf-8"), res


def invariant_error(before: Board, after: Board):
    """Non-empty message if the edit touched any track, arc or via."""
    if before.copper_sig != after.copper_sig:
        return (f"REFUSED: copper changed (tracks {before.tracks}->{after.tracks}, "
                f"vias {before.vias}->{after.vias}). This MCP never routes; nothing was written.")
    return ""


def _pad_in_poly(pd, pts):
    """Pad touches the polygon: centre or a corner inside it, or a polygon vertex inside the pad."""
    if any(point_in_poly(x, y, pts) for x, y in [(pd.x, pd.y)] + pd.corners()):
        return True
    return any(point_in_poly(x, y, pd.corners()) for x, y in pts)


def _checks(after: Board, refs: set):
    """Edge, overlap and keep-out findings for the given parts in the edited board."""
    out = []
    for ref in sorted(refs, key=natural):
        p = after.parts.get(ref)
        if p is None:
            continue
        outside = [pd.num for pd in p.pads if pd.kind != "np_thru_hole"
                   and not all(after.edge.inside(*c) for c in pd.corners())]
        d, pn = after.part_edge_dist(p)
        if outside:
            out.append(f"  {ref}: pads {','.join(outside)} outside the board edge")
        elif pn is not None and d < 0.3:
            out.append(f"  {ref}.{pn}: {f2(d)} mm to edge (<0.30 JLC)")
    for a, c, ox, oy, real in after.overlaps():
        if a.ref in refs or c.ref in refs:
            out.append(f"  overlap {a.ref} x {c.ref} ({a.side}) {f2(ox)}x{f2(oy)} mm"
                       + ("" if real else " [pad bbox, no courtyard]"))
    for z in after.zones:
        ko = z.get("keepout")
        if not ko or len(z["pts"]) < 3:
            continue
        no_pads = ko.get("pads") == "not_allowed"
        no_fp = ko.get("footprints") == "not_allowed"
        if not (no_pads or no_fp):
            continue
        for ref in sorted(refs, key=natural):
            p = after.parts.get(ref)
            if p is None or not any(lay.startswith(p.side) or lay.startswith("*") for lay in z["layers"]):
                continue
            hit = [pd.num for pd in p.pads if _pad_in_poly(pd, z["pts"])]
            if hit:
                what = "footprints" if no_fp else "pads"
                out.append(f"  {ref}: pads {','.join(hit)} inside keep-out {z['name']} ({what} not allowed)")
    return out


def _drc_delta(before_txt, before: Board, after_txt, after: Board):
    if not CLI:
        return ["DRC: skipped (kicad-cli not found)"]
    if S.drc_last and S.drc_last.get("hash") == before.hash:
        vb, ub = S.drc_last["vs"], S.drc_last["unconnected"]
    else:
        vb, ub = _drc_run(before_txt, before)
    va, ua = _drc_run(after_txt, after)
    kb, ka = {v["key"] for v in vb}, {v["key"] for v in va}
    eb = sum(v["sev"] == "error" for v in vb)
    ea = sum(v["sev"] == "error" for v in va)
    new = [v for v in va if v["key"] not in kb]
    out = [f"DRC: errors {eb}->{ea}, warnings {len(vb) - eb}->{len(va) - ea}, unconnected {ub}->{ua} "
           f"(+{len(new)} new, -{len(kb - ka)} fixed)"]
    new.sort(key=lambda v: v["sev"] != "error")
    out += [f"  new {v['sev']}: {_vline(v)}" for v in new[:10]]
    if len(new) > 10:
        out.append(f"  …{len(new) - 10} more new")
    return out


def _journal(tool: str, summary: str, undo_hint: str):
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    if not JOURNAL.exists():
        JOURNAL.write_text("# AI 修改日誌\n\n由 kicad MCP 的寫入工具自動記錄。每筆含時間、工具、內容與還原方式。\n\n"
                           "| 時間 | 工具 | 內容 | 還原 |\n|---|---|---|---|\n", encoding="utf-8")
    cell = lambda t: t.replace("|", "/").replace("\n", " ")  # noqa: E731
    with JOURNAL.open("a", encoding="utf-8") as f:
        f.write(f"| {stamp} | {tool} | {cell(summary)} | {cell(undo_hint)} |\n")


def _write_file(new_txt: str, tool: str, summary: str):
    """Back up the board, write new_txt, record history for undo, journal it."""
    BACKUPS.mkdir(parents=True, exist_ok=True)
    old_txt = PCB.read_text(encoding="utf-8")
    bk = BACKUPS / f"{time.strftime('%Y%m%d-%H%M%S')}-{tool}.kicad_pcb"
    bk.write_text(old_txt, encoding="utf-8")
    PCB.write_text(new_txt, encoding="utf-8")
    hist = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
    hist.append({"backup": bk.name, "after": _h(new_txt), "tool": tool, "summary": summary})
    HISTORY.write_text(json.dumps(hist[-50:], indent=1), encoding="utf-8")
    _journal(tool, summary, f"undo() restores {bk.name}")
    S.board = None


def _file_blocked():
    """Reason file writes are unsafe now (KiCad has this board open), or ''."""
    get_board()
    if S.board_live and S.board_name == PCB.name:
        return "KiCad has this board open; writing the file would be overwritten by the editor"
    return ""


def _norm_moves(moves, b: Board):
    ops, errs, refs = [], [], set()
    for m in moves:
        ref = str(m.get("ref", ""))
        p = b.parts.get(ref)
        if p is None:
            errs.append(f"ERR place {ref}: no such part")
            continue
        if p.locked and m.get("lock") is not False:
            errs.append(f"ERR place {ref}: locked. Pass lock=false only if the user agreed.")
            continue
        op = {"op": "place", "ref": ref}
        if "x" in m or "dx" in m:
            op["x"] = float(m["x"]) if "x" in m else p.x + float(m["dx"])
        if "y" in m or "dy" in m:
            op["y"] = float(m["y"]) if "y" in m else p.y + float(m["dy"])
        if "rot" in m:
            op["rot"] = float(m["rot"]) % 360
        if "side" in m:
            if m["side"] not in ("F", "B"):
                errs.append(f"ERR place {ref}: side must be F or B")
                continue
            op["side"] = m["side"]
        if "lock" in m:
            op["lock"] = bool(m["lock"])
        if len(op) == 2:
            errs.append(f"ERR place {ref}: nothing to change (give x/y, dx/dy, rot, side or lock)")
            continue
        ops.append(op)
        refs.add(ref)
    return ops, errs, refs


def _live_place(ops):
    """Apply place ops in the running PCB editor as one undo step (kipy)."""
    from kipy.geometry import Angle, Vector2
    from kipy.proto.board.board_types_pb2 import BoardLayer
    kb = LIVE.kicad.get_board()
    fps = {f.reference_field.text.value: f for f in kb.get_footprints()}
    commit = kb.begin_commit()
    try:
        flips = [fps[o["ref"]] for o in ops if "side" in o
                 and (o["side"] == "B") != (fps[o["ref"]].layer == BoardLayer.BL_B_Cu)]
        if flips:
            kb.flip_items(flips)
            fps = {f.reference_field.text.value: f for f in kb.get_footprints()}
        items = []
        for o in ops:
            f = fps[o["ref"]]
            if "x" in o or "y" in o:
                p = f.position
                f.position = Vector2.from_xy_mm(o.get("x", p.x / 1e6), o.get("y", p.y / 1e6))
            if "rot" in o:
                f.orientation = Angle.from_degrees(o["rot"])
            if "lock" in o:
                f.locked = o["lock"]
            items.append(f)
        kb.update_items(items)
        kb.push_commit(commit, "AI place " + ", ".join(o["ref"] for o in ops))
    except Exception:
        kb.drop_commit(commit)
        raise


@write_tool
def place(moves: list[dict], mode: str = "preview") -> str:
    """Move, rotate, flip or lock footprints. Never routes.
    moves: [{"ref": "C4", "x": 124.3, "y": 150.6, "rot": 90, "side": "F", "lock": false}];
    use dx/dy for relative moves; omit a key to keep it. Locked parts need lock=false (ask the user first).
    mode: preview (default; nothing is written: shows edge/overlap/keep-out checks and the DRC delta)
    | apply (writes; live KiCad: one Ctrl+Z step; file mode: backup + undo())."""
    if mode not in ("preview", "apply"):
        return "ERR mode must be preview|apply"
    before = get_board()
    ops, errs, refs = _norm_moves(moves, before)
    if errs:
        return "\n".join(errs + ["nothing written"])
    before_txt = _board_text()
    new_txt, res = _run_edit(before_txt, ops)
    if new_txt is None:
        return "ERR " + "; ".join(res["errors"])
    after = Board(new_txt, "preview")
    bad = invariant_error(before, after)
    if bad:
        return bad
    summary = diff_states(before.footprint_state(), after.footprint_state()) or "no change"
    lines = [f"{'PREVIEW' if mode == 'preview' else 'APPLIED'} place: {summary}",
             f"copper unchanged ({after.tracks} tracks, {after.vias} vias)"]
    chk = _checks(after, refs)
    lines += ["checks:"] + chk if chk else ["checks: edge, overlap and keep-out OK for moved parts"]
    lines += _drc_delta(before_txt, before, new_txt, after)
    if mode == "preview":
        lines.append("nothing written; call again with mode='apply' to commit")
        return "\n".join(lines)
    if S.board_live and S.board_name == PCB.name:
        try:
            _live_place(ops)
        except Exception as e:
            return f"ERR live apply failed, nothing changed: {str(e)[:200]}"
        _journal("place", summary, "Ctrl+Z in KiCad (one step)")
        S.board = None
        lines.append("pushed to KiCad as one undo step (Ctrl+Z); not saved to disk yet")
    else:
        _write_file(new_txt, "place", summary)
        lines.append(f"written to {PCB.name}; undo() reverts it")
    return "\n".join(lines)


def _shape_pts(rect: str, circle: str, points: str):
    def nums(t):
        return [float(v) for v in t.replace(";", ",").replace(" ", ",").split(",") if v]
    if rect:
        x0, y0, x1, y1 = nums(rect)
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if circle:
        cx, cy, r = nums(circle)
        return [(cx + r * math.cos(2 * math.pi * i / 32), cy + r * math.sin(2 * math.pi * i / 32))
                for i in range(32)]
    v = nums(points)
    if len(v) < 6 or len(v) % 2:
        raise ValueError("points needs x,y pairs, at least 3")
    return list(zip(v[::2], v[1::2]))


@write_tool
def keepout(action: str, name: str, rect: str = "", circle: str = "", points: str = "",
            layers: str = "F.Cu,B.Cu", forbid: str = "vias,zone_fills", mode: str = "preview") -> str:
    """Add or remove a keep-out (KiCad rule area), e.g. antenna clearance. Never routes.
    action: add|remove. Shape (add): rect='x0,y0,x1,y1' | circle='cx,cy,r' | points='x1,y1,x2,y2,...' (mm).
    forbid: any of tracks,vias,pads,zone_fills,footprints. mode: preview (default) | apply.
    File mode only: with this board open in KiCad, apply is refused (draw it in KiCad instead)."""
    if action not in ("add", "remove") or mode not in ("preview", "apply"):
        return "ERR action must be add|remove, mode preview|apply"
    before = get_board()
    if action == "add":
        if any(z["name"] == name for z in before.zones):
            return f"ERR keepout {name}: a zone with this name exists; remove it first or pick another name"
        fb = [x.strip() for x in forbid.split(",") if x.strip()]
        if set(fb) - set(KO_KEYS):
            return f"ERR forbid must be from {','.join(KO_KEYS)}"
        try:
            pts = _shape_pts(rect, circle, points)
        except ValueError as e:
            return f"ERR keepout shape: {e}"
        op = {"op": "keepout_add", "name": name, "pts": pts, "forbid": fb,
              "layers": [x.strip() for x in layers.split(",") if x.strip()]}
    else:
        op = {"op": "keepout_remove", "name": name}
    before_txt = _board_text()
    new_txt, res = _run_edit(before_txt, [op])
    if new_txt is None:
        return "ERR " + "; ".join(res["errors"])
    after = Board(new_txt, "preview")
    bad = invariant_error(before, after)
    if bad:
        return bad
    summary = f"{action} {name}" + (f" on {layers}, forbid {forbid}" if action == "add" else "")
    lines = [f"{'PREVIEW' if mode == 'preview' else 'APPLIED'} keepout {summary}",
             f"copper unchanged ({after.tracks} tracks, {after.vias} vias)"]
    if action == "add":
        chk = _checks(after, set(after.parts))
        inside = [c for c in chk if "keep-out " + name in c]
        lines += ["parts inside it:"] + inside if inside else ["no pads inside it (for the forbidden items)"]
    lines += _drc_delta(before_txt, before, new_txt, after)
    if mode == "preview":
        lines.append("nothing written; call again with mode='apply' to commit")
        return "\n".join(lines)
    why = _file_blocked()
    if why:
        return "\n".join(lines + [f"ERR not applied: {why}. Draw it in KiCad (Place > Rule Area) "
                                  "or save and close the board, then apply again."])
    _write_file(new_txt, "keepout", summary)
    lines.append(f"written to {PCB.name}; undo() reverts it")
    return "\n".join(lines)


DRU = PDIR / f"{STEM}.kicad_dru"
AI_BEGIN = "# ---- ai-managed begin (kicad MCP rules tool; edit by hand above or below) ----"
AI_END = "# ---- ai-managed end ----"
CONSTRAINTS = {"clearance", "hole_clearance", "edge_clearance", "track_width", "via_diameter",
               "hole_size", "hole_to_hole", "annular_width", "disallow", "courtyard_clearance",
               "silk_clearance", "physical_clearance", "physical_hole_clearance", "text_height",
               "text_thickness", "length", "skew", "diff_pair_gap", "diff_pair_uncoupled",
               "zone_connection", "thermal_relief_gap", "thermal_spoke_width", "min_resolved_spokes",
               "via_count", "connection_width", "bridged_mask", "solder_mask_expansion",
               "solder_paste_abs_margin", "solder_paste_rel_margin", "creepage", "assertion"}


def _dru_split():
    txt = DRU.read_text(encoding="utf-8") if DRU.exists() else "(version 1)\n"
    if AI_BEGIN in txt and AI_END in txt:
        head, rest = txt.split(AI_BEGIN, 1)
        body, tail = rest.split(AI_END, 1)
    else:
        head, body, tail = txt.rstrip() + "\n\n", "\n", "\n"
    return head, body, tail


def _dru_rules(body: str):
    """{name: rule text} for the (rule "ai:...") blocks in the managed section."""
    out, depth, start, name = {}, 0, None, None
    for i, ch in enumerate(body):
        if ch == "(":
            if depth == 0:
                start = i
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0 and start is not None:
                blk = body[start:i + 1]
                m = re.match(r'\(rule\s+"([^"]+)"', blk)
                if m:
                    out[m.group(1)] = blk
    return out


def _dru_accepted(dru_text: str):
    """Does KiCad load this rules file?  kicad-cli silently drops the whole file on a
    syntax error, so a canary rule that always fires is appended and must show up."""
    canary = '\n(rule "ai_canary"\n  (constraint edge_clearance (min 1000mm)))\n'
    try:
        with tempfile.TemporaryDirectory() as t:
            tp = Path(t)
            snap = _project_copy(tp, _board_text())
            (tp / f"{STEM}.kicad_dru").write_text(dru_text + canary, encoding="utf-8")
            run_cli(["pcb", "drc", "--format", "json", "-o", str(tp / "d.json"), str(snap)], timeout=300)
            d = json.loads((tp / "d.json").read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"DRC run failed: {str(e)[:120]}"
    hit = any("ai_canary" in v.get("description", "") for v in d.get("violations", []))
    return hit, "" if hit else "syntax error in the rules file"


@write_tool
def rules(action: str = "show", name: str = "", constraint: str = "", condition: str = "",
          layer: str = "") -> str:
    """Custom DRC rules in the project's .kicad_dru. The MCP only edits its own block (names start 'ai:');
    rules the user wrote are shown but never changed.
    action: show | add (replaces a same-name ai: rule) | remove.
    constraint: '(constraint clearance (min 0.5mm))'; condition: "A.NetName == '/RF'" (KiCad DRC syntax);
    layer: optional 'outer'|'F.Cu'... KiCad re-reads the file on the next DRC run."""
    head, body, tail = _dru_split()
    ai = _dru_rules(body)
    if action == "show":
        user = _dru_rules(head + tail)
        out = [f"{DRU.name}: {len(user)} user rules (read-only), {len(ai)} ai rules"]
        out += [f"  user {n}" for n in user] + [f"  {t}" for t in ai.values()]
        return "\n".join(out)
    if action not in ("add", "remove"):
        return "ERR action must be show|add|remove"
    if not name:
        return "ERR name required"
    rn = name if name.startswith("ai:") else f"ai:{name}"
    if action == "remove":
        if rn not in ai:
            return f"ERR no rule {rn} in the ai-managed block"
        del ai[rn]
        summary = f"remove {rn}"
    else:
        m = re.match(r"\(constraint\s+([a-z_]+)", constraint.strip())
        if not m or m.group(1) not in CONSTRAINTS:
            return "ERR constraint like '(constraint clearance (min 0.5mm))'; type must be a KiCad constraint"
        if constraint.count("(") != constraint.count(")") or '"' in constraint:
            return "ERR constraint: unbalanced parentheses or quotes"
        if '"' in condition:
            return "ERR condition: use single quotes inside, e.g. A.NetName == '/RF'"
        parts = [f'(rule "{rn}"']
        if layer:
            if not re.fullmatch(r"[A-Za-z0-9_.]+", layer):
                return "ERR layer: a layer name like outer or F.Cu"
            parts.append(f'  (layer "{layer}")' if "." in layer else f"  (layer {layer})")
        if condition:
            parts.append(f'  (condition "{condition}")')
        parts.append(f"  {constraint.strip()})")
        ai[rn] = "\n".join(parts)
        summary = f"add {rn}: {constraint.strip()}" + (f" if {condition}" if condition else "")
    new = head.rstrip() + "\n\n" + AI_BEGIN + "\n" + "\n\n".join(ai.values()) + ("\n" if ai else "") + AI_END + "\n"
    new += tail.lstrip("\n")
    if CLI:
        ok, why = _dru_accepted(new)
        if not ok:
            return f"ERR KiCad would ignore the whole rules file with this rule ({why}); nothing written"
    DRU.write_text(new, encoding="utf-8")
    _journal("rules", summary, f"rules(action='remove', name='{rn}')" if action == "add" else "add it again")
    S.drc_last = None
    return f"OK {summary}\nnext: drc() to see the effect"


@write_tool
def undo() -> str:
    """Revert the last file write made by place/keepout (file mode), if the board was not changed since.
    In live mode use Ctrl+Z in KiCad instead."""
    hist = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
    if not hist:
        return "ERR nothing to undo"
    last = hist[-1]
    cur = PCB.read_text(encoding="utf-8")
    if _h(cur) != last["after"]:
        return ("ERR the board changed after that AI write (saved from KiCad or edited); "
                f"not reverting. Backup kept at tools/kicad_mcp/.cache/backups/{last['backup']}")
    why = _file_blocked()
    if why:
        return f"ERR {why}; use Ctrl+Z in KiCad"
    PCB.write_text((BACKUPS / last["backup"]).read_text(encoding="utf-8"), encoding="utf-8")
    HISTORY.write_text(json.dumps(hist[:-1], indent=1), encoding="utf-8")
    _journal("undo", f"reverted {last['tool']}: {last['summary']}", "-")
    S.board = None
    return f"OK reverted {last['tool']}: {last['summary']}"



if __name__ == "__main__":
    mcp.run()
