"""Shared helpers for reading KiCad files (S-expression) and finding kicad-cli."""
import math
import os
import shutil
from pathlib import Path

import sexpdata
from sexpdata import Symbol

REPO = Path(__file__).resolve().parents[2]
KICAD_DIR = REPO / "hardware" / "kicad"
DEFAULT_SCH = KICAD_DIR / "coin-finder-tag.kicad_sch"
DEFAULT_PCB = KICAD_DIR / "coin-finder-tag.kicad_pcb"


def load(path):
    """Parse a .kicad_sch / .kicad_pcb file into nested lists."""
    with open(path, encoding="utf-8") as f:
        return sexpdata.loads(f.read())


def is_node(x, name):
    return isinstance(x, list) and x and x[0] == Symbol(name)


def child(x, name):
    return next((c for c in x if is_node(c, name)), None)


def children(x, name):
    return [c for c in x if is_node(c, name)]


def prop(node, name, default=""):
    """Value of (property "name" "value" ...) inside a symbol or footprint."""
    for p in children(node, "property"):
        if p[1] == name:
            return p[2]
    return default


def sym(v):
    """Symbol -> str, other values unchanged."""
    return v.value() if isinstance(v, Symbol) else v


def to_board(fp_x, fp_y, fp_deg, lx, ly):
    """Footprint-local point -> board coordinates (KiCad: y down, angle CCW on screen)."""
    r = math.radians(fp_deg)
    return (fp_x + lx * math.cos(r) + ly * math.sin(r),
            fp_y - lx * math.sin(r) + ly * math.cos(r))


def find_kicad_cli(explicit=None):
    for c in [explicit, os.environ.get("KICAD_CLI"), shutil.which("kicad-cli"),
              r"D:\Software\kicad\bin\kicad-cli.exe",
              r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe",
              "/usr/bin/kicad-cli",
              "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"]:
        if c and Path(c).exists():
            return str(c)
    raise SystemExit("kicad-cli not found: pass --kicad-cli or set KICAD_CLI")
