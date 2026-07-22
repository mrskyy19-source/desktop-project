# crash-games

A provably-fair crash game engine, built to demonstrate fairness verification, house-edge mechanics, and betting-strategy simulation — plus a functional real-time operator backend.

## Overview

This repo implements the core mechanics behind online "crash" gambling games (à la Aviator, Bustabit, etc.), with an emphasis on cryptographic fairness proofs and honest math around house edge. It's built for consulting/audit use cases: showing operators and players alike how the round outcomes are generated, committed to, and independently verifiable.

## Components

### `provably_fair.py`
Core provably-fair crash engine using HMAC-SHA256.

CLI subcommands:
| Command | Description |
|---|---|
| `gen-seed` | Print a random 32-byte hex server seed |
| `commit --server-seed S` | Print SHA256(server_seed) commitment |
| `compute --server-seed S --client-seed C --nonce N` | Print the crash multiplier for one round |
| `verify --server-seed S --client-seed C --nonce N --multiplier M` | Independently verify a claimed round |
| `demo` | Run a quick commitment/play/verify demo |

### `crash_simulator.py`
Simulates crash gambling sessions to demonstrate why no betting system beats a negative-EV game. Runs multiple strategies (flat, martingale, fibonacci) over many rounds and plots bankroll trajectories.

```
python crash_simulator.py --strategies flat,martingale,fibonacci \
    --rounds 500 --bankroll 1000 --no-plot --json
```

See `crash_simulation.png` for a sample output: even a "winning-looking" strategy like martingale trends the same losing direction as the house edge dictates over enough rounds.

### `operator_server.py`
A functional WebSocket-based crash game operator backend ("the house route"). Features:
- Real-time multiplier ticking via WebSockets
- Concurrent player sessions with mock balances
- Auto-bet and manual cashout handling
- House bankroll risk management
- Integrated ProvablyFair engine
- Modern FastAPI lifespan handlers
- Dynamic WebSocket port detection for the frontend

### `play_session.py`
Player-side session client/logic for interacting with a running crash round.

### `verify.py`
Standalone verification utility for checking a round's fairness after the fact.

### `requirements.txt`
Python dependencies (FastAPI, uvicorn, etc.)

## Fairness model

Round outcomes are derived from `HMAC-SHA256(server_seed, client_seed:nonce)`, with the server seed's hash committed *before* play and revealed after, so any round can be independently recomputed and verified — the operator cannot change past outcomes after the fact.

## Getting started

```bash
pip install -r requirements.txt

# Try the provably-fair engine
python provably_fair.py demo

# Run a strategy simulation
python crash_simulator.py --strategies flat,martingale,fibonacci --rounds 500

# Start the operator backend
python operator_server.py
```

## Disclaimer

This project is for educational, research, and consulting/audit purposes — demonstrating fairness verification and house-edge mechanics. It is not intended to facilitate real-money gambling operations.
