"""
crash_simulator.py
------------------
Simulates crash gambling sessions and shows why no betting system
beats a negative-EV game.

CLI examples:
    python crash_simulator.py --strategies flat,martingale,fibonacci \
        --rounds 500 --bankroll 1000 --no-plot --json
"""

import argparse
import json
import sys
from typing import Callable, Dict, List

from provably_fair import ProvablyFair

# matplotlib is optional
try:
    import matplotlib.pyplot as plt
    HAS_MPL = True
except ImportError:
    HAS_MPL = False


class CrashSimulator:
    def __init__(self, server_seed: str, client_seed: str,
                 house_edge: float = 0.04, starting_bankroll: float = 1000.0):
        self.game = ProvablyFair(server_seed, client_seed, house_edge)
        self.starting_bankroll = starting_bankroll
        self.bankroll = starting_bankroll
        self.house_edge = house_edge
        self.history: List[dict] = []

    def play_round(self, bet: float, cashout: float) -> dict:
        if bet > self.bankroll:
            raise ValueError("Insufficient bankroll")
        multiplier, _ = self.game.next_round()
        won = multiplier >= cashout
        pnl = (bet * cashout - bet) if won else -bet
        self.bankroll += pnl
        r = {
            "bet": bet, "cashout": cashout, "multiplier": multiplier,
            "won": won, "pnl": pnl, "bankroll": self.bankroll,
        }
        self.history.append(r)
        return r


# ---------------- strategies ----------------

def flat_betting(sim, n_rounds, bet, cashout, **_):
    for _ in range(n_rounds):
        if sim.bankroll < bet:
            break
        sim.play_round(bet, cashout)

def martingale(sim, n_rounds, base_bet, cashout, **_):
    cur = base_bet
    for _ in range(n_rounds):
        if cur > sim.bankroll:
            break
        r = sim.play_round(cur, cashout)
        cur = base_bet if r["won"] else min(cur * 2, sim.bankroll)

def fibonacci(sim, n_rounds, base_bet, cashout, **_):
    fib = [1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89]
    idx = 0
    for _ in range(n_rounds):
        bet = base_bet * fib[min(idx, len(fib) - 1)]
        if bet > sim.bankroll:
            break
        r = sim.play_round(bet, cashout)
        idx = 0 if r["won"] else min(idx + 1, len(fib) - 1)


STRATEGIES: Dict[str, Callable] = {
    "flat": flat_betting,
    "martingale": martingale,
    "fibonacci": fibonacci,
}


# ---------------- EV math ----------------

def expected_value_per_unit(house_edge: float) -> float:
    return -house_edge

def law_of_large_numbers(n_bets: int, house_edge: float = 0.04) -> dict:
    """
    Approximate probability of net loss after n_bets independent wagers.
    Per-bet outcome std-dev ~ 1 unit for a 2x cashout; we use the
    house_edge-normalized variance formula.
    """
    import math
    # Variance of a 2x cashout bet (Bernoulli ~ 50/50) ignoring edge corrections:
    p = 0.5
    var_per_bet = p * (1 - p) * (1 + 1)  # rough magnitude scaling
    std_total = math.sqrt(n_bets * var_per_bet)
    expected_loss = house_edge * n_bets
    # P(net loss) = P(Z < -expected_loss / std_total)
    from math import erf, sqrt
    z = expected_loss / std_total
    prob_loss = 0.5 * (1 + erf(z / sqrt(2)))
    return {
        "n_bets": n_bets,
        "expected_loss": expected_loss,
        "std_total": std_total,
        "prob_net_loss": prob_loss,
    }


# ---------------- CLI ----------------

def main(argv=None):
    p = argparse.ArgumentParser(prog="crash_simulator")
    p.add_argument("--strategies", default="flat,martingale,fibonacci",
                   help="Comma-separated subset of: flat,martingale,fibonacci")
    p.add_argument("--rounds", type=int, default=500)
    p.add_argument("--bankroll", type=float, default=1000.0)
    p.add_argument("--bet", type=float, default=1.0)
    p.add_argument("--cashout", type=float, default=2.0)
    p.add_argument("--house-edge", type=float, default=0.04)
    p.add_argument("--server-seed", default="server_seed_demo_001")
    p.add_argument("--client-seed", default="client_seed_demo_001")
    p.add_argument("--no-plot", action="store_true")
    p.add_argument("--plot-out", default="crash_simulation.png")
    p.add_argument("--json", action="store_true",
                   help="Emit final stats as JSON to stdout")
    args = p.parse_args(argv)

    selected = [s for s in args.strategies.split(",") if s.strip()]
    invalid = [s for s in selected if s not in STRATEGIES]
    if invalid:
        p.error(f"Unknown strategy/-ies: {invalid}. "
                f"Choose from {list(STRATEGIES)}")

    summary = {}
    trajectories = {}
    for name in selected:
        sim = CrashSimulator(args.server_seed, args.client_seed,
                             args.house_edge, args.bankroll)
        STRATEGIES[name](
            sim, n_rounds=args.rounds,
            bet=args.bet, base_bet=args.bet, cashout=args.cashout,
        )
        summary[name] = {
            "rounds_played": len(sim.history),
            "final_bankroll": round(sim.bankroll, 4),
            "net_pnl": round(sim.bankroll - sim.starting_bankroll, 4),
            "ruined": sim.bankroll <= 0,
        }
        trajectories[name] = [sim.starting_bankroll] + \
                             [r["bankroll"] for r in sim.history]

    # ---- text or json output ----
    if args.json:
        print(json.dumps({
            "config": vars(args),
            "results": summary,
            "ev_per_unit": expected_value_per_unit(args.house_edge),
        }, indent=2))
    else:
        print("=" * 60)
        print("PROVABLY FAIR CRASH — SIMULATION RESULTS")
        print("=" * 60)
        print(f"House edge: {args.house_edge:.2%}   "
              f"EV per $ wagered: {expected_value_per_unit(args.house_edge):+.4f}")
        print(f"Rounds requested: {args.rounds}   "
              f"Starting bankroll: ${args.bankroll:.2f}\n")
        for name, s in summary.items():
            print(f"{name:<11}  rounds={s['rounds_played']:>4d}  "
                  f"final=${s['final_bankroll']:>9.2f}  "
                  f"P&L=${s['net_pnl']:>+9.2f}"
                  f"{'  RUINED' if s['ruined'] else ''}")

    # ---- plot ----
    if not args.no_plot and HAS_MPL:
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(9, 5))
        for name, traj in trajectories.items():
            ax.plot(traj, label=name, linewidth=1.8)
        ax.axhline(args.bankroll, color="black", linestyle="--",
                   alpha=0.5, label="start")
        ax.set_title(f"Bankroll trajectories — house edge {args.house_edge:.2%}")
        ax.set_xlabel("Round")
        ax.set_ylabel("Bankroll ($)")
        ax.legend(); ax.grid(True, alpha=0.3)
        plt.tight_layout()
        plt.savefig(args.plot_out, dpi=110)
        if not args.json:
            print(f"\nPlot saved to {args.plot_out}")
    elif not args.no_plot and not HAS_MPL:
        if not args.json:
            print("\n(matplotlib not installed — skipping plot. "
                  "Install with: pip install matplotlib)")


if __name__ == "__main__":
    main()
