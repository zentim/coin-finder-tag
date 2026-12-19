"""BLE link budget and theoretical range (tag <-> transmitter, same board both ends).

  python tools/rf/link_budget.py                     # tables used in docs/rf-link-budget.md
  python tools/rf/link_budget.py --plot docs/img/rf-link-budget.png
  python tools/rf/link_budget.py --tx 0 --gain -6 --loss 1 --sens -95 --margin 10

Path loss: log-distance model referenced to free-space loss at 1 m.
Antenna gains for scenarios B and C are engineering guesses: replace them with
measured values (see docs/rf-link-budget.md section 6).
"""
import argparse
import math

C = 299_792_458.0
SCENARIOS = {  # name: (antenna gain dBi per end, mismatch loss dB per end)
    "A datasheet": (0.0, 0.5),
    "B board est.": (-5.0, 1.0),
    "C conservative": (-10.0, 1.5),
}
ENVIRONMENTS = {  # name: path loss exponent n
    "free space": 2.0,
    "indoor LOS": 2.5,
    "residential": 2.8,  # ITU-R P.1238, 2.4 GHz residential, N = 28
    "office/walls": 3.3,
}


def pl_1m(f_hz):
    return 20 * math.log10(4 * math.pi / (C / f_hz))


def range_m(budget_db, n, pl1):
    return 10 ** ((budget_db - pl1) / (10 * n))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--freq", type=float, default=2.44e9)
    ap.add_argument("--sens", type=float, default=-95.0, help="CH592 RX sensitivity dBm")
    ap.add_argument("--margin", type=float, default=10.0, help="fade margin dB")
    ap.add_argument("--tx", type=float, nargs="*", default=[0.0, 4.5, 9.0])
    ap.add_argument("--gain", type=float, help="custom antenna gain dBi (adds scenario 'custom')")
    ap.add_argument("--loss", type=float, default=1.0, help="mismatch loss dB for --gain")
    ap.add_argument("--phone-gain", type=float, default=-3.0)
    ap.add_argument("--plot", help="write received-power vs distance PNG (TX 0 dBm)")
    a = ap.parse_args()

    sc = dict(SCENARIOS)
    if a.gain is not None:
        sc["custom"] = (a.gain, a.loss)
    pl1 = pl_1m(a.freq)
    print(f"Free-space loss at 1 m: {pl1:.1f} dB   sensitivity {a.sens} dBm   margin {a.margin} dB")
    for tx in a.tx:
        print(f"\nTX {tx:+g} dBm")
        print(f"  {'scenario':16} {'budget':>7}  " + "  ".join(f"{e:>13}" for e in ENVIRONMENTS))
        for name, (g, lm) in sc.items():
            b = tx + 2 * g - 2 * lm - (a.sens + a.margin)
            print(f"  {name:16} {b:6.1f}dB  " +
                  "  ".join(f"{range_m(b, n, pl1):11.1f} m" for n in ENVIRONMENTS.values()))

    g, lm = sc["B board est."]
    print(f"\nExpected phone RSSI at 1 m (phone {a.phone_gain} dBi, tag scenario B):")
    for tx in a.tx:
        print(f"  TX {tx:+g} dBm -> {tx + g - lm + a.phone_gain - pl1:.1f} dBm")

    if a.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
        plt.rcParams["font.family"] = ["Microsoft JhengHei", "Noto Sans CJK TC", "sans-serif"]
        d = np.logspace(0, 2, 300)
        fig, ax = plt.subplots(figsize=(8, 4.8), dpi=130)
        colors = ["#2a6fdb", "#e07b00", "#c23b3b", "#5a5a5a"]
        for (name, (g, lm)), col in zip(sc.items(), colors):
            for n, ls in [(2.0, ":"), (2.8, "-"), (3.3, "--")]:
                ax.semilogx(d, 0 + 2 * g - 2 * lm - pl1 - 10 * n * np.log10(d), ls, color=col, lw=1.6,
                            label=f"{name} ({g:g} dBi), n={n}")
        ax.axhline(a.sens, color="k", lw=1)
        ax.axhline(a.sens + a.margin, color="gray", lw=1, ls="-.")
        ax.axvline(10, color="green", lw=1, alpha=.6)
        ax.set_xlabel("距離 (m)")
        ax.set_ylabel("接收功率 (dBm)")
        ax.set_ylim(-115, -35)
        ax.set_xlim(1, 100)
        ax.set_title("標籤 ↔ 發送器 接收功率與距離（TX 0 dBm，兩端同板）", fontsize=11)
        ax.grid(True, which="both", alpha=.3)
        ax.legend(fontsize=6.5, ncol=3, loc="lower left")
        fig.tight_layout()
        fig.savefig(a.plot)
        print(f"\nplot written: {a.plot}")


if __name__ == "__main__":
    main()
