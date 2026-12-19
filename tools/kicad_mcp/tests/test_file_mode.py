"""File-mode tests for the KiCad MCP server (no KiCad GUI, no network).

Run from the repository root:
    .venv/bin/python -m unittest discover -s tools/kicad_mcp/tests -v      (macOS / Linux)
    .venv\\Scripts\\python.exe -m unittest discover -s tools/kicad_mcp/tests -v  (Windows)

The tests read the project board and schematic on disk. KICAD_MCP_OFFLINE=1 keeps the
JLCPCB part lookup off the network. Tests that need kicad-cli are skipped when it is missing.
"""
import os
import sys
import unittest
from pathlib import Path

os.environ["KICAD_MCP_OFFLINE"] = "1"
os.environ.setdefault("KICAD_MCP_NO_LIVE", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402


class FileMode(unittest.TestCase):
    def test_status_reports_file_mode(self):
        out = server.status()
        self.assertIn("file mode", out)
        self.assertRegex(out, r"parts \d+")

    def test_board_parts_and_part(self):
        self.assertIn("U2", server.board("parts", limit=200))
        out = server.board("part", refs="U2")
        self.assertIn("nets:", out)

    def test_unknown_ref_is_short_error(self):
        self.assertTrue(server.board("part", refs="NOPE").startswith("ERR"))

    def test_edge_lists_pads(self):
        out = server.board("edge", limit=3)
        self.assertIn("closest copper pad to board edge", out)

    def test_round_pad_edge_distance_uses_radius(self):
        b = server.get_board(prefer_live=False)
        for p in b.parts.values():
            for pd in p.pads:
                if pd.shape == "circle":
                    exact = b.edge.dist(pd.x, pd.y) - min(pd.w, pd.h) / 2
                    self.assertAlmostEqual(b.pad_edge_dist(pd), exact, places=6)

    def test_zones(self):
        out = server.board("zones")
        self.assertTrue(out.startswith(("keepout", "zone", "(no zones")))

    def test_issues_offline_does_not_claim_not_found(self):
        out = server.sch("issues")
        self.assertNotIn("not found at JLCPCB", out)
        self.assertIn("extended parts", out)

    def test_no_routing_tool_exposed(self):
        names = {n for n in dir(server) if not n.startswith("_")}
        for bad in ("route", "add_track", "add_via", "autoroute"):
            self.assertNotIn(bad, names)


@unittest.skipUnless(server.CLI, "kicad-cli not found")
class WithKicadCli(unittest.TestCase):
    def test_drc_summary(self):
        out = server.drc()
        self.assertRegex(out, r"DRC \(file\): \d+ errors")

    def test_sch_nets(self):
        self.assertIn("GND", server.sch("nets", limit=200))


if __name__ == "__main__":
    unittest.main()
