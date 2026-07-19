"""
operator_server.py
------------------
The House Route: A functional WebSocket-based Crash game operator backend.
Features:
- Real-time multiplier ticking via WebSockets.
- Concurrent player sessions with mock balances.
- Auto-bet and manual cashout handling.
- House Bankroll Risk Management.
- Integrated ProvablyFair engine.
- Modern FastAPI lifespan handlers.
- Dynamic WebSocket port detection for the frontend.
"""

import asyncio
import json
import math
import time
import hmac
import hashlib
import secrets
from typing import Dict, List
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
import uvicorn

# --- Re-use the core engine ---
class ProvablyFair:
    @staticmethod
    def gen_server_seed() -> str: return secrets.token_hex(32)
    @staticmethod
    def hash_server_seed(s: str) -> str: return hashlib.sha256(s.encode()).hexdigest()
    
    @staticmethod
    def multiplier_from_inputs(server_seed: str, client_seed: str, nonce: int, house_edge: float) -> float:
        msg = f"{client_seed}:{nonce}".encode()
        h = hmac.new(server_seed.encode(), msg, hashlib.sha256).hexdigest()
        r = int(h[:8], 16) / 2**32
        r = min(r, 1 - 1e-12)
        m = (1 - house_edge) / (1 - r)
        return round(max(1.00, m), 2)

# --- Mock Database ---
DB_USERS = {
    "player1": {"balance": 1000.0},
    "player2": {"balance": 1000.0},
}
HOUSE_BANKROLL = 5000.0
MAX_BET_PCT_OF_HOUSE = 0.02

# --- Game State ---
class CrashGame:
    def __init__(self):
        self.house_edge = 0.04
        self.server_seed = ProvablyFair.gen_server_seed()
        self.client_seed = "default_house_client_seed"
        self.nonce = 0
        
        self.phase = "waiting"
        self.multiplier = 1.00
        self.start_time = 0
        self.crash_point = 1.00
        
        self.active_bets: Dict[str, dict] = {}
        self.history: List[dict] = []
        self.clients: List = []

    async def broadcast(self, message: dict):
        dead = []
        for ws in self.clients:
            try:
                await ws.send_json(message)
            except:
                dead.append(ws)
        for ws in dead:
            if ws in self.clients:
                self.clients.remove(ws)

    async def game_loop(self):
        while True:
            # 1. Waiting phase
            self.phase = "waiting"
            self.multiplier = 1.00
            await self.broadcast({"type": "phase", "phase": "waiting", "duration": 5})
            await asyncio.sleep(5)
            
            if not self.active_bets:
                continue
                
            # 2. Compute crash point
            self.crash_point = ProvablyFair.multiplier_from_inputs(
                self.server_seed, self.client_seed, self.nonce, self.house_edge
            )
            self.nonce += 1
            
            # 3. Running phase
            self.phase = "running"
            self.start_time = time.time()
            await self.broadcast({"type": "phase", "phase": "running"})
            
            while self.phase == "running":
                elapsed = time.time() - self.start_time
                current_m = math.exp(0.00006 * (elapsed * 1000))
                
                if current_m >= self.crash_point:
                    self.multiplier = self.crash_point
                    self.phase = "crashed"
                    await self.broadcast({"type": "crash", "multiplier": self.multiplier})
                    
                    for user, bet in self.active_bets.items():
                        if bet["status"] == "active":
                            bet["status"] = "busted"
                            DB_USERS[user]["balance"] -= bet["amount"]
                else:
                    self.multiplier = round(current_m, 2)
                    await self.broadcast({"type": "tick", "multiplier": self.multiplier})
                    
                    for user, bet in self.active_bets.items():
                        if bet["status"] == "active" and self.multiplier >= bet["auto_cashout"]:
                            self._process_cashout(user)
                            
                    await asyncio.sleep(0.1)
                    
            # 4. Post-crash delay
            self.history.insert(0, {"multiplier": self.crash_point, "nonce": self.nonce - 1})
            self.active_bets = {}
            await asyncio.sleep(3)

    def _process_cashout(self, user: str):
        bet = self.active_bets.get(user)
        if not bet or bet["status"] != "active": return
        
        payout = bet["amount"] * self.multiplier
        DB_USERS[user]["balance"] += payout - bet["amount"]
        bet["status"] = "cashed"
        bet["cashout_mult"] = self.multiplier
        
        asyncio.create_task(self.broadcast({
            "type": "cashout", "user": user, 
            "multiplier": self.multiplier, "profit": payout - bet["amount"]
        }))

    def place_bet(self, user: str, amount: float, auto_cashout: float) -> bool:
        if self.phase != "waiting": return False
        if amount <= 0: return False
        
        max_allowed_bet = HOUSE_BANKROLL * MAX_BET_PCT_OF_HOUSE
        if amount > max_allowed_bet:
            return False
            
        if user in self.active_bets: return False
        
        self.active_bets[user] = {
            "amount": amount, "auto_cashout": auto_cashout, "status": "active"
        }
        return True

    def manual_cashout(self, user: str) -> bool:
        if self.phase != "running": return False
        if user not in self.active_bets: return False
        if self.active_bets[user]["status"] != "active": return False
        
        self._process_cashout(user)
        return True

# --- FastAPI Server ---
game = CrashGame()

@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(game.game_loop())
    yield
    task.cancel()

app = FastAPI(lifespan=lifespan)

# Note the dynamic ${window.location.host} in the JS code below
HTML = """
<!DOCTYPE html>
<html>
<head><title>Operator Crash Game</title>
<style>
    body { font-family: monospace; background: #111; color: #fff; text-align: center; }
    button { padding: 10px; margin: 5px; background: #444; color: #fff; border: 1px solid #888; border-radius: 5px; cursor: pointer;}
    button:hover { background: #555; }
    .box { background: #222; padding: 20px; border-radius: 10px; display: inline-block; margin: 20px;}
    input { padding: 5px; margin: 5px; width: 100px; background: #333; border: 1px solid #555; color: #fff;}
    #mult { font-size: 70px; font-weight: bold; color: #0f0; margin: 20px 0; transition: color 0.2s; }
    .red { color: #f00 !important; }
    #phase { color: #888; font-size: 14px; margin-bottom: 20px; }
</style>
</head>
<body>
    <div class="box">
        <div>Operator Bankroll: $<span id="house">5000</span></div>
        <div id="mult">1.00x</div>
        <div id="phase">Waiting for round to start...</div>
        <div>
            <input type="number" id="bet" value="10" placeholder="Bet Amount">
            <input type="number" id="auto" value="2.00" placeholder="Auto Cashout">
        </div>
        <button onclick="placeBet()">Place Bet</button>
        <button onclick="cashout()">Cash Out</button>
    </div>
    <script>
        // Dynamically detect the host and port (fixes the 8001 port issue)
        const wsUrl = `ws://${window.location.host}/ws/player1`;
        const ws = new WebSocket(wsUrl);
        
        ws.onopen = () => console.log("Connected to game server on " + window.location.host);
        
        ws.onmessage = (e) => {
            const d = JSON.parse(e.data);
            const multEl = document.getElementById('mult');
            const phaseEl = document.getElementById('phase');
            
            if (d.type == 'tick') {
                multEl.innerText = d.multiplier.toFixed(2) + 'x';
                multEl.classList.remove('red');
                phaseEl.innerText = 'RUNNING... (Auto cashout if = ' + document.getElementById('auto').value + 'x)';
            }
            if (d.type == 'phase') {
                if (d.phase == 'waiting') {
                    phaseEl.innerText = 'Waiting for round to start...';
                    multEl.innerText = '1.00x';
                    multEl.classList.remove('red');
                } else if (d.phase == 'running') {
                    phaseEl.innerText = 'RUNNING...';
                }
            }
            if (d.type == 'crash') {
                multEl.innerText = d.multiplier.toFixed(2) + 'x CRASHED';
                multEl.classList.add('red');
                phaseEl.innerText = 'Round ended. Starting next soon.';
            }
            if (d.type == 'cashout') {
                alert("Cashed out at " + d.multiplier.toFixed(2) + "x! Profit: $" + d.profit.toFixed(2));
            }
            if (d.type == 'error') {
                alert(d.msg);
            }
        };
        
        function placeBet() {
            ws.send(JSON.stringify({
                action: 'bet', 
                amount: parseFloat(document.getElementById('bet').value), 
                auto_cashout: parseFloat(document.getElementById('auto').value)
            }));
        }
        
        function cashout() {
            ws.send(JSON.stringify({action: 'cashout'}));
        }
    </script>
</body>
</html>
"""

@app.get("/")
async def get():
    return HTMLResponse(HTML)

@app.websocket("/ws/{user_id}")
async def websocket_endpoint(ws: WebSocket, user_id: str):
    await ws.accept()
    game.clients.append(ws)
    if user_id not in DB_USERS:
        DB_USERS[user_id] = {"balance": 1000.0}
        
    try:
        while True:
            data = await ws.receive_text()
            msg = json.loads(data)
            
            if msg["action"] == "bet":
                ok = game.place_bet(user_id, msg["amount"], msg["auto_cashout"])
                if not ok:
                    await ws.send_json({"type": "error", "msg": "Bet rejected (Round started, invalid amount, or over house limit)"})
            elif msg["action"] == "cashout":
                game.manual_cashout(user_id)
                
    except WebSocketDisconnect:
        if ws in game.clients: game.clients.remove(ws)
        await ws.close()

if __name__ == "__main__":
    # Allows direct execution: python operator_server.py
    # If 8000 is stuck, change to 8001 here
    uvicorn.run(app, host="127.0.0.1", port=8000)
