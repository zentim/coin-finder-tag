"""Board / schematic model shared by the MCP tools.

Everything is parsed from KiCad S-expressions: the live board comes from the
running PCB editor (IPC API, get_as_string) so unsaved edits are included;
without a running KiCad the .kicad_pcb file on disk is used.
"""
from __future__ import annotations

import hashlib
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kicad"))
import sexpdata  # noqa: E402
from kicad_common import child, children, is_node, prop, sym, to_board  # noqa: E402

SIZE_RE = re.compile(r"(?<!\d)(01005|0201|0402|0603|0805|1206|1210|2010|2512)(?!\d)")


def natural(ref: str):
    m = re.match(r"([A-Za-z_#]+)(\d*)", ref)
    return (m.group(1), int(m.group(2) or 0)) if m else (ref, 0)


def f2(v: float) -> str:
    return f"{v:.2f}"


@dataclass
class Pad:
    ref: str
    num: str
    kind: str          # smd / thru_hole / np_thru_hole / connect
    x: float
    y: float
    w: float
    h: float
    angle: float
    net: str
    uuid: str
    layers: list[str]
    shape: str = ""

    def corners(self):
        a = math.radians(self.angle)
        c, s = math.cos(a), math.sin(a)
        out = []
        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            lx, ly = dx * self.w / 2, dy * self.h / 2
            out.append((self.x + lx * c + ly * s, self.y - lx * s + ly * c))
        return out


@dataclass
class Part:
    ref: str
    value: str
    footprint: str
    x: float
    y: float
    rot: float
    side: str          # F / B
    locked: bool
    dnp: bool
    uuid: str
    fields: dict
    pads: list[Pad] = field(default_factory=list)
    crt: tuple | None = None   # courtyard bbox (x0, y0, x1, y1)
    no_bom: bool = False       # attr exclude_from_bom
    no_pos: bool = False       # attr exclude_from_pos_files

    @property
    def fp_name(self):
        return self.footprint.split(":")[-1]

    def bbox(self):
        """Courtyard bbox, or pad bbox + 0.25 mm when the footprint has no courtyard."""
        if self.crt:
            return self.crt, True
        pts = [c for p in self.pads for c in p.corners()]
        if not pts:
            return (self.x, self.y, self.x, self.y), False
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return (min(xs) - .25, min(ys) - .25, max(xs) + .25, max(ys) + .25), False


class Edge:
    """Board outline as segments and circles, for distance queries."""

    def __init__(self):
        self.segs: list[tuple] = []
        self.circles: list[tuple] = []

    def dist(self, x, y):
        best = math.inf
        for cx, cy, r in self.circles:
            best = min(best, abs(r - math.hypot(x - cx, y - cy)))
        for x1, y1, x2, y2 in self.segs:
            dx, dy = x2 - x1, y2 - y1
            L = dx * dx + dy * dy
            t = 0 if L == 0 else max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / L))
            best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
        return best

    def inside(self, x, y):
        """True if (x, y) is inside the outline (circles, or a closed segment loop)."""
        if self.circles and not self.segs:
            return any(math.hypot(x - cx, y - cy) < r for cx, cy, r in self.circles)
        hit = False
        for x1, y1, x2, y2 in self.segs:
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                hit = not hit
        return hit

    def bounds(self):
        xs, ys = [], []
        for cx, cy, r in self.circles:
            xs += [cx - r, cx + r]
            ys += [cy - r, cy + r]
        for s in self.segs:
            xs += [s[0], s[2]]
            ys += [s[1], s[3]]
        return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def _arc_points(s, m, e, n=16):
    (x1, y1), (x2, y2), (x3, y3) = s, m, e
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-9:
        return [s, e]
    ux = ((x1**2 + y1**2) * (y2 - y3) + (x2**2 + y2**2) * (y3 - y1) + (x3**2 + y3**2) * (y1 - y2)) / d
    uy = ((x1**2 + y1**2) * (x3 - x2) + (x2**2 + y2**2) * (x1 - x3) + (x3**2 + y3**2) * (x2 - x1)) / d
    r = math.hypot(x1 - ux, y1 - uy)
    a1, a2, a3 = (math.atan2(p[1] - uy, p[0] - ux) for p in (s, m, e))

    def span(a, b):
        return (b - a) % (2 * math.pi)
    sweep = span(a1, a3) if span(a1, a2) < span(a1, a3) else -span(a3, a1)
    return [(ux + r * math.cos(a1 + sweep * i / n), uy + r * math.sin(a1 + sweep * i / n)) for i in range(n + 1)]


def _uuid(node):
    u = child(node, "uuid") or child(node, "tstamp")
    return str(u[1]) if u else ""


class Board:
    def __init__(self, text: str, source: str):
        self.source = source
        self.hash = hashlib.sha1(text.encode("utf-8")).hexdigest()
        d = sexpdata.loads(text)
        gen = child(d, "general")
        self.thickness = child(gen, "thickness")[1] if gen and child(gen, "thickness") else None
        self.copper = [str(l[1]) for l in child(d, "layers")[1:]
                       if isinstance(l, list) and str(l[2]) in ("signal", "power", "mixed")]
        self.parts: dict[str, Part] = {}
        self.uuid_map: dict[str, str] = {}   # item uuid -> "REF" or "REF.pad"
        for fp in children(d, "footprint"):
            p = self._part(fp)
            self.parts[p.ref] = p
        self.tracks = len(children(d, "segment")) + len(children(d, "arc"))
        self.vias = len(children(d, "via"))
        self.copper_sig = copper_signature(d)
        self.zones = []
        for z in children(d, "zone"):
            lay = child(z, "layers") or child(z, "layer")
            net = child(z, "net_name")
            name = child(z, "name")
            ko = child(z, "keepout")
            poly = child(z, "polygon")
            pts = child(poly, "pts") if poly else None
            self.zones.append({
                "name": str(name[1]) if name else "", "net": str(net[1]) if net else "",
                "layers": [str(v) for v in lay[1:]] if lay else [],
                "keepout": {str(k[0]): str(k[1]) for k in ko[1:] if isinstance(k, list)} if ko else None,
                "pts": [(float(q[1]), float(q[2])) for q in (pts[1:] if pts else []) if is_node(q, "xy")],
            })
        self.edge = Edge()
        for g in d:
            if not (isinstance(g, list) and g and str(g[0]).startswith("gr_")):
                continue
            lay = child(g, "layer")
            if not lay or str(lay[1]) != "Edge.Cuts":
                continue
            kind = str(g[0])
            self.uuid_map[_uuid(g)] = "Edge"
            pt = lambda k: (child(g, k)[1], child(g, k)[2])  # noqa: E731
            if kind == "gr_circle":
                c, e = pt("center"), pt("end")
                self.edge.circles.append((c[0], c[1], math.hypot(e[0] - c[0], e[1] - c[1])))
            elif kind == "gr_line":
                self.edge.segs.append((*pt("start"), *pt("end")))
            elif kind == "gr_arc":
                ps = _arc_points(pt("start"), pt("mid"), pt("end"))
                self.edge.segs += [(*a, *b) for a, b in zip(ps, ps[1:])]
            elif kind == "gr_rect":
                (x0, y0), (x1, y1) = pt("start"), pt("end")
                ps = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
                self.edge.segs += [(*a, *b) for a, b in zip(ps, ps[1:])]
            elif kind == "gr_poly":
                ps = [(q[1], q[2]) for q in child(g, "pts") if is_node(q, "xy")]
                ps.append(ps[0])
                self.edge.segs += [(*a, *b) for a, b in zip(ps, ps[1:])]

    def _part(self, fp) -> Part:
        at = child(fp, "at")
        x, y, deg = at[1], at[2], (at[3] if len(at) > 3 else 0)
        attr = child(fp, "attr")
        attrs = [sym(a) for a in attr[1:]] if attr else []
        locked = any(sym(v) == "locked" for v in fp[1:3]) or (
            child(fp, "locked") is not None and sym(child(fp, "locked")[1]) == "yes")
        fields = {str(p[1]): str(p[2]) for p in children(fp, "property")
                  if str(p[1]) not in ("Reference", "Value", "Footprint") and str(p[2])}
        part = Part(ref=prop(fp, "Reference"), value=prop(fp, "Value"), footprint=str(fp[1]),
                    x=x, y=y, rot=deg, side="B" if str(child(fp, "layer")[1]) == "B.Cu" else "F",
                    locked=locked, dnp="dnp" in attrs, uuid=_uuid(fp), fields=fields,
                    no_bom="exclude_from_bom" in attrs, no_pos="exclude_from_pos_files" in attrs)
        self.uuid_map[part.uuid] = part.ref
        for p in children(fp, "pad"):
            pa = child(p, "at")
            px, py = to_board(x, y, deg, pa[1], pa[2])
            size = child(p, "size")
            net = child(p, "net")
            lay = child(p, "layers")
            pad = Pad(ref=part.ref, num=str(p[1]), kind=sym(p[2]), x=px, y=py, w=size[1], h=size[2],
                      angle=pa[3] if len(pa) > 3 else 0,
                      net=str(net[-1]) if net else "", uuid=_uuid(p),
                      layers=[str(v) for v in lay[1:]] if lay else [], shape=sym(p[3]) if len(p) > 3 else "")
            part.pads.append(pad)
            self.uuid_map[pad.uuid] = f"{part.ref}.{pad.num or '(hole)'}"
        crt = []
        for g in fp:
            lay = child(g, "layer") if isinstance(g, list) else None
            if lay and "CrtYd" in str(lay[1]):
                for k in ("start", "end", "center", "mid"):
                    q = child(g, k)
                    if q:
                        crt.append(to_board(x, y, deg, q[1], q[2]))
                pts = child(g, "pts")
                if pts:
                    crt += [to_board(x, y, deg, q[1], q[2]) for q in pts if is_node(q, "xy")]
        if crt:
            xs, ys = [c[0] for c in crt], [c[1] for c in crt]
            part.crt = (min(xs), min(ys), max(xs), max(ys))
        return part

    # ---- derived geometry -------------------------------------------------
    def sorted_parts(self):
        return sorted(self.parts.values(), key=lambda p: natural(p.ref))

    def pad_edge_dist(self, pad: Pad):
        if pad.shape == "circle":   # exact for round pads (bbox corners would under-report)
            return self.edge.dist(pad.x, pad.y) - min(pad.w, pad.h) / 2
        return min(self.edge.dist(*c) for c in pad.corners())

    def part_edge_dist(self, part: Part):
        """Smallest copper-pad-to-board-edge distance of a part (pads only)."""
        best = (math.inf, None)
        for pad in part.pads:
            if pad.kind == "np_thru_hole":
                continue
            d = self.pad_edge_dist(pad)
            if d < best[0]:
                best = (d, pad.num)
        return best

    def nets(self):
        out: dict[str, list[Pad]] = {}
        for part in self.parts.values():
            for pad in part.pads:
                if pad.net:
                    out.setdefault(pad.net, []).append(pad)
        return out

    def overlaps(self):
        res = []
        ps = self.sorted_parts()
        for i, a in enumerate(ps):
            ba, ca = a.bbox()
            for b in ps[i + 1:]:
                if a.side != b.side:
                    continue
                bb, cb = b.bbox()
                ox = min(ba[2], bb[2]) - max(ba[0], bb[0])
                oy = min(ba[3], bb[3]) - max(ba[1], bb[1])
                if ox > 0 and oy > 0:
                    res.append((a, b, ox, oy, ca and cb))
        return res

    def footprint_state(self):
        return {r: (round(p.x, 3), round(p.y, 3), round(p.rot, 1), p.side, p.locked)
                for r, p in self.parts.items()}


def copper_signature(d) -> str:
    """Hash of every track, arc and via (geometry, width, layer, net).

    The phase-2 write tools compare this before and after an edit and refuse the
    result if it changed: the MCP may move parts and add keep-outs, never route.
    """
    rows = []
    for kind in ("segment", "arc", "via"):
        for n in children(d, kind):
            row = [kind]
            for k in ("start", "mid", "end", "at"):
                v = child(n, k)
                if v:
                    row.append(f"{k}{round(float(v[1]), 4)},{round(float(v[2]), 4)}")
            for k in ("width", "size", "drill", "net"):
                v = child(n, k)
                if v:
                    row.append(f"{k}{v[1]}")
            for k in ("layer", "layers"):
                v = child(n, k)
                if v:
                    row.append(k + "|".join(str(x) for x in v[1:]))
            rows.append(" ".join(row))
    rows.sort()
    return hashlib.sha1("\n".join(rows).encode()).hexdigest()[:16] + f":{len(rows)}"


def point_in_poly(x, y, pts) -> bool:
    inside = False
    n = len(pts)
    for i in range(n):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def diff_states(old: dict, new: dict, limit=12):
    """One line describing what changed between two footprint_state() dicts."""
    out = []
    for r in sorted(set(old) | set(new), key=natural):
        if r not in old:
            out.append(f"+{r}")
        elif r not in new:
            out.append(f"-{r}")
        elif old[r] != new[r]:
            (x0, y0, a0, s0, l0), (x1, y1, a1, s1, l1) = old[r], new[r]
            bits = []
            if (x0, y0) != (x1, y1):
                bits.append(f"{f2(x1)},{f2(y1)}")
            if a0 != a1:
                bits.append(f"{a1:g}°")
            if s0 != s1:
                bits.append(f"side {s1}")
            if l0 != l1:
                bits.append("locked" if l1 else "unlocked")
            out.append(f"{r}→{' '.join(bits)}")
    if len(out) > limit:
        out = out[:limit] + [f"…+{len(out) - limit}"]
    return ", ".join(out)


# ---- schematic -----------------------------------------------------------
class Schematic:
    def __init__(self, path: Path):
        self.path = path
        d = sexpdata.loads(path.read_text(encoding="utf-8"))
        self.parts = []
        for s in children(d, "symbol"):
            ref = prop(s, "Reference")
            if ref.startswith("#"):
                continue
            dnp = child(s, "dnp")
            in_bom = child(s, "in_bom")
            fields = {str(p[1]): str(p[2]) for p in children(s, "property")}
            self.parts.append({
                "ref": ref, "value": fields.get("Value", ""), "footprint": fields.get("Footprint", ""),
                "lcsc": fields.get("LCSC", ""), "dnp": dnp is not None and sym(dnp[1]) == "yes",
                "in_bom": in_bom is None or sym(in_bom[1]) == "yes",
                "lib": sym(child(s, "lib_id")[1]), "fields": fields,
            })
        self.parts.sort(key=lambda p: natural(p["ref"]))
        self.labels = {}
        for kind in ("label", "global_label", "hierarchical_label"):
            for n in children(d, kind):
                self.labels.setdefault(str(n[1]), kind.replace("_label", "").replace("label", "local"))
        self.notes = [str(t[1]).replace("\n", " / ") for t in d if is_node(t, "text")]


def parse_netlist(text: str):
    """kicadsexpr netlist -> {net: [(ref, pin, pinfunction)]}"""
    d = sexpdata.loads(text)
    nets = {}
    for n in children(child(d, "nets"), "net"):
        name = str(child(n, "name")[1])
        nodes = []
        for nd in children(n, "node"):
            pf = child(nd, "pinfunction")
            nodes.append((str(child(nd, "ref")[1]), str(child(nd, "pin")[1]), str(pf[1]) if pf else ""))
        nets[name] = nodes
    return nets


def size_code(text: str):
    m = SIZE_RE.search(text or "")
    return m.group(1) if m else None
