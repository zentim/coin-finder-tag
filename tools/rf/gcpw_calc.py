"""50-ohm grounded coplanar waveguide (GCPW) width (2-layer board, or top layer over In1 GND).

  python tools/rf/gcpw_calc.py                       # 1.0 mm board, er 4.3/4.5/4.6, gaps 0.15/0.20/0.25
  python tools/rf/gcpw_calc.py --board 1.6 --er 4.5 --gap 0.2
  python tools/rf/gcpw_calc.py --check 0.6 0.2       # impedance of a given width/gap
  python tools/rf/gcpw_calc.py --h 0.2104 --er 4.4   # 4-layer JLC04101H-7628: L1 over L2 GND (ADR 0014)

Model: conductor-backed CPW with wide side grounds (Wadell), copper thickness
correction, no solder mask (mask usually lowers Z by 1-2 ohm). Verify with the
JLCPCB impedance calculator before ordering.
"""
import argparse
import math


def k_ratio(k):
    """K(k)/K(k') via Hilberg's approximation."""
    kp = math.sqrt(1 - k * k)
    if k <= 1 / math.sqrt(2):
        return math.pi / math.log(2 * (1 + math.sqrt(kp)) / (1 - math.sqrt(kp)))
    return math.log(2 * (1 + math.sqrt(k)) / (1 - math.sqrt(k))) / math.pi


def gcpw(w, s, h, er, t=0.035):
    """Return (Z0 ohm, effective er). w trace width, s gap, h dielectric height, all mm."""
    d = 1.25 * t / math.pi * (1 + math.log(4 * math.pi * w / t))
    we, se = w + d, s - d
    k1 = we / (we + 2 * se)
    k3 = math.tanh(math.pi * we / (4 * h)) / math.tanh(math.pi * (we + 2 * se) / (4 * h))
    r1, r3 = k_ratio(k1), k_ratio(k3)
    eeff = (1 + er * r3 / r1) / (1 + r3 / r1)
    return 60 * math.pi / math.sqrt(eeff) / (r1 + r3), eeff


def width_for(z, s, h, er, t):
    best = min((abs(gcpw(w / 1000, s, h, er, t)[0] - z), w / 1000) for w in range(150, 3000, 5))
    return best[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--board", type=float, default=1.0, help="board thickness mm (2-layer)")
    ap.add_argument("--cu", type=float, default=0.035, help="copper thickness mm (1 oz = 0.035)")
    ap.add_argument("--h", type=float, help="dielectric height to the GND plane, mm (overrides --board)")
    ap.add_argument("--er", type=float, nargs="*", default=[4.3, 4.5, 4.6])
    ap.add_argument("--gap", type=float, nargs="*", default=[0.15, 0.20, 0.25])
    ap.add_argument("--z", type=float, default=50.0)
    ap.add_argument("--freq", type=float, default=2.45, help="GHz, for guided wavelength")
    ap.add_argument("--check", type=float, nargs=2, metavar=("W", "GAP"))
    a = ap.parse_args()
    h = a.h if a.h else a.board - 2 * a.cu

    if a.check:
        for er in a.er:
            z, e = gcpw(a.check[0], a.check[1], h, er, a.cu)
            print(f"er {er}: W {a.check[0]} gap {a.check[1]} -> Z {z:.1f} ohm, eeff {e:.2f}")
        return
    for er in a.er:
        print(f"er {er}  (dielectric {h:.3f} mm)")
        for s in a.gap:
            w = width_for(a.z, s, h, er, a.cu)
            z, e = gcpw(w, s, h, er, a.cu)
            lg = 299.792458 / a.freq / math.sqrt(e)
            print(f"  gap {s:.2f} -> W {w:.2f} mm  Z {z:.1f}  eeff {e:.2f}  "
                  f"lambda_g {lg:.1f} mm  via pitch max (lambda_g/20) {lg / 20:.1f} mm")


if __name__ == "__main__":
    main()
