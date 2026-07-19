"""
play_session.py
--------------
Simulates a player crash session and writes an auditable game log.

CLI:
    python play_session.py --rounds 20 --bet 5 --cashout 2.0 \
        --server-seed <hex> --client-seed my_seed --log-file game_log.json
"""

import argparse
import json
import secrets

from provably_fair import ProvablyFair


def play_session(server_seed: str, client_seed: str, n_rounds: int,
                 bet: float, cashout: float, house_edge: float,
                 log_file: str, verify: bool, verbose: bool = True):
    commitment = ProvablyFair.hash_server_seed(server_seed)
    if verbose:
        print("[OPERATOR COMMITMENT — published before play]")
        print(f"  SHA256(server_seed) = {commitment}\n")
        print(f"[PLAYER] client_seed = {client_seed}\n")

    game = ProvablyFair(server_seed, client_seed, house_edge)
    rounds = []
    total_pnl = 0.0

    for i in range(n_rounds):
        mult, data = game.next_round()
        won = mult >= cashout
        pnl = (bet * cashout - bet) if won else -bet
        total_pnl += pnl
        rounds.append({**data, "bet": bet, "cashout": cashout,
                       "won": won, "pnl": pnl})
        if verbose:
            status = "WIN " if won else "LOSS"
            print(f"Round {i+1:>3d} | Crash {mult:>6.2f}x | "
                  f"Cashout {cashout:.2f}x | {status} | P&L ${pnl:+.2f}")

    if verbose:
        print(f"\nSession P&L: ${total_pnl:+.2f}  "
              f"({sum(r['won'] for r in rounds)}/{n_rounds} wins)")

    # ----- verification phase -----
    all_ok = True
    if verify:
        if verbose:
            print("\n" + "=" * 60)
            print("[VERIFICATION — operator reveals server_seed]")
            print("=" * 60)
            print(f"Revealed server_seed : {server_seed}")
            print(f"Hash matches commitment: "
                  f"{ProvablyFair.hash_server_seed(server_seed) == commitment}")
        for r in rounds:
            ok = ProvablyFair.verify(
                r["server_seed"], r["client_seed"],
                r["nonce"], r["multiplier"], r["house_edge"]
            )
            if not ok:
                all_ok = False
                if verbose:
                    print(f"  MISMATCH at nonce={r['nonce']}: "
                          f"claimed={r['multiplier']}")

    log = {
        "server_seed": server_seed,
        "client_seed": client_seed,
        "house_edge": house_edge,
        "commitment": commitment,
        "rounds": rounds,
        "total_pnl": round(total_pnl, 4),
        "verified": all_ok if verify else None,
    }
    with open(log_file, "w") as f:
        json.dump(log, f, indent=2)
    if verbose:
        print(f"\nGame log saved to {log_file} (auditable by anyone).")
    return log


def main(argv=None):
    p = argparse.ArgumentParser(prog="play_session")
    p.add_argument("--rounds", type=int, default=10)
    p.add_argument("--bet", type=float, default=5.0)
    p.add_argument("--cashout", type=float, default=2.0)
    p.add_argument("--house-edge", type=float, default=0.04)
    p.add_argument("--server-seed", default=None,
                   help="If omitted, a fresh random seed is generated.")
    p.add_argument("--client-seed", default="player_abc_123")
    p.add_argument("--log-file", default="game_log.json")
    p.add_argument("--no-verify", action="store_true",
                   help="Skip the post-session verification phase.")
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args(argv)

    server_seed = args.server_seed or ProvablyFair.gen_server_seed()
    play_session(
        server_seed=server_seed,
        client_seed=args.client_seed,
        n_rounds=args.rounds,
        bet=args.bet,
        cashout=args.cashout,
        house_edge=args.house_edge,
        log_file=args.log_file,
        verify=not args.no_verify,
        verbose=not args.quiet,
    )


if __name__ == "__main__":
    main()
