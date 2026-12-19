"""Phase-2 write tool tests (place, keepout, rules, undo) on a temporary copy of the project.

The real board in hardware/kicad is never touched: the server's paths are pointed at a
copy for the duration of the tests. Tests that need KiCad's Python (pcbnew) or kicad-cli
are skipped when those are missing.
"""
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["KICAD_MCP_OFFLINE"] = "1"
os.environ.setdefault("KICAD_MCP_NO_LIVE", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402
from model import Board  # noqa: E402

PATHS = ("PDIR", "PCB", "SCH", "DRU", "JOURNAL", "HISTORY", "BACKUPS")
HAVE_PCBNEW = bool(server._kicad_python())
HAVE_CLI = bool(server.CLI)


def first_free_part(b: Board):
    """An unlocked front-side part that is safe to nudge in tests."""
    for ref in ("C4", "R7", "C13"):
        p = b.parts.get(ref)
        if p and not p.locked:
            return p
    return next(p for p in b.sorted_parts() if not p.locked and p.side == "F")


class WriteTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = {k: getattr(server, k) for k in PATHS}
        cls.tmp = Path(tempfile.mkdtemp(prefix="kicad-mcp-test-"))
        proj = cls.tmp / "kicad"
        shutil.copytree(server.PDIR, proj, ignore=shutil.ignore_patterns("*-backups", "*.lck"))
        server.PDIR = proj
        server.PCB = proj / server.PCB.name
        server.SCH = proj / server.SCH.name
        server.DRU = proj / server.DRU.name
        server.JOURNAL = proj / "ai-journal.md"
        server.HISTORY = cls.tmp / "history.json"
        server.BACKUPS = cls.tmp / "backups"
        server.S.board = None
        server.S.drc_last = None

    @classmethod
    def tearDownClass(cls):
        for k, v in cls.saved.items():
            setattr(server, k, v)
        server.S.board = None
        server.S.drc_last = None
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def board(self):
        return server.get_board(prefer_live=False)

    # ---- no-routing guarantee (pure Python, always runs) ----
    def test_invariant_refuses_any_new_track(self):
        txt = server.PCB.read_text(encoding="utf-8")
        before = Board(txt, "file")
        seg = ('\n\t(segment (start 130 140) (end 131 140) (width 0.2) (layer "F.Cu") (net 0)'
               ' (uuid "00000000-0000-0000-0000-00000000abcd"))\n')
        cut = txt.rstrip().rstrip(")")
        after = Board(cut + seg + ")\n", "test")
        self.assertTrue(server.invariant_error(before, after).startswith("REFUSED"))

    def test_invariant_refuses_a_moved_via(self):
        txt = server.PCB.read_text(encoding="utf-8")
        before = Board(txt, "file")
        if before.vias == 0:
            self.skipTest("board has no vias")
        m = re.search(r"\(via\s*\n?\s*\(at ([\d.]+) ([\d.]+)\)", txt)
        moved = txt[:m.start(1)] + str(float(m.group(1)) + 0.5) + txt[m.end(1):]
        self.assertTrue(server.invariant_error(before, Board(moved, "test")).startswith("REFUSED"))

    def test_invariant_accepts_identical_copper(self):
        txt = server.PCB.read_text(encoding="utf-8")
        self.assertEqual(server.invariant_error(Board(txt, "a"), Board(txt, "b")), "")

    def test_place_input_errors_write_nothing(self):
        h = server._h(server.PCB.read_text(encoding="utf-8"))
        self.assertIn("no such part", server.place([{"ref": "NOPE", "dx": 1}]))
        p = first_free_part(self.board())
        self.assertIn("nothing to change", server.place([{"ref": p.ref}]))
        self.assertIn("side must be", server.place([{"ref": p.ref, "side": "X"}]))
        self.assertEqual(server._h(server.PCB.read_text(encoding="utf-8")), h)

    def test_locked_part_needs_explicit_unlock(self):
        b = self.board()
        p = first_free_part(b)
        p.locked = True            # simulate a locked footprint in the cached model
        try:
            self.assertIn("locked", server._norm_moves([{"ref": p.ref, "dx": 1}], b)[1][0])
            self.assertEqual(server._norm_moves([{"ref": p.ref, "dx": 1, "lock": False}], b)[1], [])
        finally:
            server.S.board = None

    def test_rules_reject_bad_syntax_without_writing(self):
        existed = server.DRU.exists()
        out = server.rules("add", "x", constraint="(constraint clearance (min 0.5mm)")
        self.assertTrue(out.startswith("ERR"))
        self.assertIn("ERR", server.rules("add", "x", constraint="(constraint nonsense (min 1mm))"))
        self.assertIn("ERR", server.rules("add", "x", constraint="(constraint clearance (min 1mm))",
                                          condition='A.NetName == "/RF"'))
        self.assertEqual(server.DRU.exists(), existed)

    # ---- need KiCad ----
    @unittest.skipUnless(HAVE_PCBNEW and HAVE_CLI, "needs KiCad Python (pcbnew) and kicad-cli")
    def test_place_preview_then_apply_then_undo(self):
        orig = server.PCB.read_text(encoding="utf-8")
        p = first_free_part(self.board())
        out = server.place([{"ref": p.ref, "dx": 0.25}])
        self.assertIn("PREVIEW", out)
        self.assertIn("copper unchanged", out)
        self.assertIn("DRC:", out)
        self.assertEqual(server.PCB.read_text(encoding="utf-8"), orig)   # preview writes nothing

        out = server.place([{"ref": p.ref, "dx": 0.25}], mode="apply")
        self.assertIn("written to", out)
        moved = self.board().parts[p.ref]
        self.assertAlmostEqual(moved.x, p.x + 0.25, places=3)
        self.assertIn(p.ref, server.JOURNAL.read_text(encoding="utf-8"))

        self.assertTrue(server.undo().startswith("OK"))
        self.assertEqual(server.PCB.read_text(encoding="utf-8"), orig)

    @unittest.skipUnless(HAVE_PCBNEW and HAVE_CLI, "needs KiCad Python (pcbnew) and kicad-cli")
    def test_place_off_board_is_flagged(self):
        p = first_free_part(self.board())
        out = server.place([{"ref": p.ref, "x": p.x + 100, "y": p.y}])
        self.assertIn("outside the board edge", out)

    @unittest.skipUnless(HAVE_PCBNEW and HAVE_CLI, "needs KiCad Python (pcbnew) and kicad-cli")
    def test_keepout_add_remove_roundtrip(self):
        orig = server.PCB.read_text(encoding="utf-8")
        b = self.board()
        cx, cy = b.edge.circles[0][:2] if b.edge.circles else (b.parts["U2"].x, b.parts["U2"].y)
        rect = f"{cx - 1},{cy - 1},{cx + 1},{cy + 1}"
        self.assertIn("PREVIEW", server.keepout("add", "T_KO", rect=rect))
        out = server.keepout("add", "T_KO", rect=rect, mode="apply")
        self.assertIn("written to", out)
        self.assertIn("T_KO", server.board("zones"))
        self.assertIn("exists", server.keepout("add", "T_KO", rect=rect))
        self.assertIn("written to", server.keepout("remove", "T_KO", mode="apply"))
        self.assertTrue(server.undo().startswith("OK"))
        self.assertTrue(server.undo().startswith("OK"))
        self.assertEqual(server.PCB.read_text(encoding="utf-8"), orig)

    @unittest.skipUnless(HAVE_CLI, "needs kicad-cli")
    def test_rules_add_show_remove(self):
        self.assertTrue(server.rules("add", "rf", constraint="(constraint clearance (min 0.3mm))",
                                     condition="A.NetName == '/RF'").startswith("OK"))
        self.assertIn('(rule "ai:rf"', server.rules("show"))
        self.assertIn("ERR", server.rules("add", "bad", constraint="(constraint clearance (min 1mm))",
                                          condition="A.Foo ==="))   # KiCad would drop the whole file
        self.assertTrue(server.rules("remove", "rf").startswith("OK"))
        self.assertIn("0 ai rules", server.rules("show"))

    @unittest.skipUnless(HAVE_CLI, "needs kicad-cli")
    def test_rules_never_touch_user_rules(self):
        user = '(version 1)\n(rule "mine"\n  (constraint edge_clearance (min 0.3mm)))\n'
        server.DRU.write_text(user, encoding="utf-8")
        try:
            server.rules("add", "w", constraint="(constraint track_width (min 0.15mm))")
            txt = server.DRU.read_text(encoding="utf-8")
            self.assertTrue(txt.startswith(user.rstrip()))
            self.assertIn("1 user rules", server.rules("show"))
            self.assertIn("ERR", server.rules("remove", "mine"))
        finally:
            server.DRU.unlink()


if __name__ == "__main__":
    unittest.main()
