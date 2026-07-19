"""
provably_fair.py
----------------
Core provably-fair crash game engine using HMAC-SHA256.

CLI subcommands:
    gen-seed                       Print a random 32-byte hex server seed.
    commit    --server-seed S      Print SHA256(server_seed) commitment.
    compute   --server-seed S --client-seed C --nonce N
                                   Print the crash multiplier for one round.
    verify    --server-seed S --client-seed C --nonce N --multiplier M
                                   Independently verify a claimed round.
    demo                           Run a quick commitment/play/verify demo.
"""

import argparse
import hashlib
import hmac
import secrets
import sys
from typing import Tuple


class ProvablyFair:
    """Provably-fair crash outcome generator (HMAC-SHA256 hash chain)."""

    def __init__(self, server_seed: str, client_seed: str, house_edge: float = 0.04):
        if not 0 < house_edge < 1:
            raise ValueError("house_edge must be in (0, 1)")
        self.server_seed = server_seed
        self.client_seed = client_seed
        self.house_edge = house_edge
        self.nonce = 0

    # ---------- hashing ----------
    @staticmethod
    def hash_server_seed(server_seed: str) -> str:
        """Operator commits to this BEFORE play begins."""
        return hashlib.sha256(server_seed.encode()).hexdigest()

    @staticmethod
    def gen_server_seed() -> str:
        """Generate a cryptographically random 32-byte hex seed."""
        return secrets.token_hex(32)

    # ---------- core math ----------
    @staticmethod
    def _float_from_hash(hexhash: str) -> float:
        """Map first 8 hex chars (32 bits) to a uniform float in [0, 1)."""
        return int(hexhash[:8], 16) / 2**32

    @classmethod
    def multiplier_from_inputs(cls, server_seed: str, client_seed: str,
                               nonce: int, house_edge: float) -> float:
        """
        Inverse-CDF transform for the crash distribution:
            F(m) = 1 - (1 - h)/m  =>  m = (1 - h) / (1 - r)
        """
        msg = f"{client_seed}:{nonce}".encode()
        h = hmac.new(server_seed.encode(), msg, hashlib.sha256).hexdigest()
        r = cls._float_from_hash(h)
        # Clamp just below 1 to avoid div-by-zero (already excluded by [0,1)
        # but be defensive against floating-point edge cases.
        r = min(r, 1 - 1e-12)
        multiplier = (1 - house_edge) / (1 - r)
        return round(max(1.00, multiplier), 2)

    def compute_multiplier(self, nonce: int) -> float:
        return self.multiplier_from_inputs(
            self.server_seed, self.client_seed, nonce, self.house_edge
        )

    def next_round(self) -> Tuple[float, dict]:
        multiplier = self.compute_multiplier(self.nonce)
        data = {
            "server_seed": self.server_seed,
            "client_seed": self.client_seed,
            "nonce": self.nonce,
            "multiplier": multiplier,
            "house_edge": self.house_edge,
        }
        self.nonce += 1
        return multiplier, data

    # ---------- verification ----------
    @staticmethod
    def verify(server_seed: str, client_seed: str, nonce: int,
               claimed_multiplier: float, house_edge: float = 0.04) -> bool:
        expected = ProvablyFair.multiplier_from_inputs(
            server_seed, client_seed, nonce, house_edge
        )
        return abs(expected - claimed_multiplier) < 0.01


# ----------------------------- CLI -----------------------------

def _cmd_gen_seed(args):
    print(ProvablyFair.gen_server_seed())


def _cmd_commit(args):
    print(ProvablyFair.hash_server_seed(args.server_seed))


def _cmd_compute(args):
    m = ProvablyFair.multiplier_from_inputs(
        args.server_seed, args.client_seed, args.nonce, args.house_edge
    )
    print(f"{m:.2f}")


def _cmd_verify(args):
    ok = ProvablyFair.verify(
        args.server_seed, args.client_seed, args.nonce,
        args.multiplier, args.house_edge
    )
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


def _cmd_demo(args):
    server_seed = args.server_seed or ProvablyFair.gen_server_seed()
    client_seed = args.client_seed or "player_chosen_seed_abc"

    commitment = ProvablyFair.hash_server_seed(server_seed)
    print(f"Commitment (published before play): {commitment}")

    game = ProvablyFair(server_seed, client_seed, args.house_edge)
    for i in range(args.rounds):
        mult, data = game.next_round()
        print(f"  nonce={data['nonce']:>3}  crash={mult:>7.2f}x")

    # Verify the last round independently
    last = data
    ok = ProvablyFair.verify(
        last["server_seed"], last["client_seed"],
        last["nonce"], last["multiplier"], last["house_edge"]
    )
    print(f"\nVerification of last round: {'PASSED' if ok else 'FAILED'}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="provably_fair",
        description="Provably-fair crash game engine (HMAC-SHA256).",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("gen-seed", help="Print a random 32-byte hex server seed.") \
       .set_defaults(func=_cmd_gen_seed)

    pc = sub.add_parser("commit", help="Print SHA256(server_seed).")
    pc.add_argument("--server-seed", required=True)
    pc.set_defaults(func=_cmd_commit)

    pu = sub.add_parser("compute", help="Print the crash multiplier.")
    pu.add_argument("--server-seed", required=True)
    pu.add_argument("--client-seed", required=True)
    pu.add_argument("--nonce", type=int, required=True)
    pu.add_argument("--house-edge", type=float, default=0.04)
    pu.set_defaults(func=_cmd_compute)

    pv = sub.add_parser("verify", help="Verify a claimed multiplier.")
    pv.add_argument("--server-seed", required=True)
    pv.add_argument("--client-seed", required=True)
    pv.add_argument("--nonce", type=int, required=True)
    pv.add_argument("--multiplier", type=float, required=True)
    pv.add_argument("--house-edge", type=float, default=0.04)
    pv.set_defaults(func=_cmd_verify)

    pd = sub.add_parser("demo", help="Run a quick commitment/play/verify demo.")
    pd.add_argument("--server-seed", default=None)
    pd.add_argument("--client-seed", default=None)
    pd.add_argument("--rounds", type=int, default=5)
    pd.add_argument("--house-edge", type=float, default=0.04)
    pd.set_defaults(func=_cmd_demo)

    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
