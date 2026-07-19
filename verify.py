"""
verify.py
---------
Independently verify a game_log.json produced by play_session.py,
or verify a single round from raw inputs.

Usage:
    python verify.py game_log.json
    python verify.py game_log.json --quiet                # only FAILs are printed
    python verify.py --raw --server-seed S --client-seed C \\
                       --nonce N --multiplier M --house-edge 0.04
"""

import argparse
import json
import sys

from provably_fair import ProvablyFair


def verify_log(path: str, verbose: bool = True) -> int:
    with open(path) as f:
        log = json.load(f)

    # 1. commitment check
    expected_commit = ProvablyFair.hash_server_seed(log["server_seed"])
    commit_ok = expected_commit == log["commitment"]
    if verbose:
        print(f"Commitment match: {commit_ok}")
        if not commit_ok:
            print(f"  expected : {expected_commit}")
            print(f"  logged   : {log['commitment']}")

    # 2. round-by-round
    failures = 0
    rounds = log["rounds"]
    for r in rounds:
        ok = ProvablyFair.verify(
            r["server_seed"], r["client_seed"],
            r["nonce"], r["multiplier"], r["house_edge"]
        )
        if not ok:
            failures += 1
            print(f"  FAIL nonce={r['nonce']} claimed={r['multiplier']}")

    total = len(rounds)
    print(f"\nVerified {total - failures}/{total} rounds "
          f"(commitment {'OK' if commit_ok else 'BAD'}).")
    return 0 if (failures == 0 and commit_ok) else 1


def main(argv=None):
    p = argparse.ArgumentParser(prog="verify")
    p.add_argument("log_file", nargs="?", help="game_log.json path")
    p.add_argument("--raw", action="store_true",
                   help="Verify one round from raw CLI args.")
    p.add_argument("--server-seed")
    p.add_argument("--client-seed")
    p.add_argument("--nonce", type=int)
    p.add_argument("--multiplier", type=float)
    p.add_argument("--house-edge", type=float, default=0.04)
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args(argv)

    if args.raw:
        ok = ProvablyFair.verify(
            args.server_seed, args.client_seed, args.nonce,
            args.multiplier, args.house_edge
        )
        print("PASS" if ok else "FAIL")
        return 0 if ok else 1

    if not args.log_file:
        p.error("Provide a game_log.json path, or use --raw for one round.")
    verbose = not args.quiet
    return verify_log(args.log_file, verbose=verbose)


if __name__ == "__main__":
    sys.exit(main())
