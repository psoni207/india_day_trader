# Apex Day Trader Pro 2.0

An institutional-style intraday trading terminal, algorithmic signal engine, and risk-attributed execution desk covering **Indian Index Options (NSE NIFTY 50)**, **Spot Gold (XAU/USD)**, and **Bitcoin (BTC/USD)**.

It combines a **FastAPI** asynchronous backend (with a continuous background position-management agent and WebSocket tick stream) with a **React + TypeScript + Tailwind CSS** workspace featuring embedded **TradingView** charts (`1m`–`1M`), custom Lightweight-Charts execution radars, and statutory **Zerodha brokerage & tax** attribution.

---

## What It Does

### 1. NIFTY 50 Intraday & Options Desk (`NiftyDesk`)
- **NSE Session Gate**: Tracks **09:15–15:15 IST** (Monday–Friday) via `is_nse_market_open()` and surfaces market status in the header and execution gate.
- **Official Lot Sizing & Risk Budget**: Defaults to **65 units per NIFTY contract**, **8-point Stop Loss** (₹520 risk per lot), **12-point TP1** (₹780 gain), and **20-point TP2** (₹1,300 gain).
- **Multi-Strategy Signal Matrix**:
  - **Central Pivot Range (CPR)**: Daily Pivot, TC, BC, R1–R3 / S1–S3, and width classification (`NARROW_CPR_TRENDING`, `MODERATE_CPR_BALANCED`, `WIDE_CPR_RANGEBOUND`).
  - **15-Minute Opening Range Breakout (ORB)**: Tracks the `09:15–09:30 IST` high/low with VWAP confirmation.
  - **Technical & Box Compression Engine**: VWAP, EMA(9, 20), Supertrend(10, 3.0), RSI(14), and Bollinger Bands(20, 2) mean-reversion detection.
- **Live Option Chain Matrix**: ATM strike selection (`50 pt` steps) with simulated CE/PE premiums, Delta estimates, and 1-click order execution tickets.

### 2. Gold (`XAU/USD`) & Bitcoin (`BTC/USD`) Dual-Timeframe Micro-Scalper (`GoldDesk`, `CryptoDesk`)
Driven by the **Multi-Timeframe Dual-Regime Algorithmic Scalper Engine (`MTF-DRSE`)** in `backend/app/core/micro_scalper.py`:
- **5m Macro Regime Filter** (Direction Guardrail): Uses 5-minute `EMA20`, `EMA50`, `VWAP`, and `ADX(14)` to classify the trend (`STRONG_BEARISH_TREND`, `STRONG_BULLISH_TREND`, pullbacks, or `RANGEBOUND_CONSOLIDATION`). Counter-trend trades are blocked in strong trends (e.g., no dip-buying in a confirmed 5m downtrend).
- **1m Micro Trigger** (Entry Timing): Evaluates 1-minute `EMA9` / `EMA21` pullbacks, `MACD(12, 26, 9)` histogram momentum, `Fast RSI(7)`, Bollinger Bands(20, 2), 10-bar Donchian Channels, and pin-bar/rejection candlestick geometry.
- **Quality Confluence Gate**: Computes a `0–100` confluence score and requires **`>= 75`** before emitting `BUY (LONG)` or `SELL (SHORT)`; otherwise outputs `WAIT / STAND ASIDE` with the pending market condition.
- **Anti-Flipping Guards**:
  - **5-Minute Signal Latch (`_SIGNAL_LATCH_CACHE`)**: Locks a confirmed signal for up to 5 minutes (until expired, stopped, or TP2 hit) so signals do not flip tick-by-tick.
  - **Active Position Immunity**: When a trade is `OPEN` for an asset, the engine switches to `IN_TRADE` mode, locks out opposing counter-signals, and supervises SL/TP levels.
- **Dynamic ATR Risk & Auto-Breakeven**:
  - Stop distance scales dynamically from 1m `ATR(14)` clamped to asset bounds (Gold: `$1.80–$3.80` at `1.4x ATR`; Bitcoin: `$120–$320` at `1.3x ATR`).
  - **TP1 (`1.5R`)** triggers an automatic ratchet of the Stop Loss to entry price (breakeven).
  - **TP2 (`2.5R`)** triggers full profit square-off.
- **Dual Chart Views**:
  - **TradingView Live (`1m`–`1M`)**: Embeds `TVC:GOLD` for Gold and defaults to **`COINBASE:BTCUSD`** (`BTC/USD`) for Bitcoin (with a 1-click toggle to `BINANCE:BTCUSDT`).
  - **Micro-Scalp Execution Radar**: Built-in `lightweight-charts` canvas plotting backend OHLC candles, Bollinger Bands, and VWAP.

### 3. Smart Money Concepts (SMC) Radar (`SmcDesk`)
Analyzes `NIFTY`, `GOLD`, and `BTC` 5m structure in `backend/app/core/smart_money.py`:
- **Order Blocks**: Unmitigated Bullish Demand and Bearish Supply blocks preceding high-displacement candles (`>= 1.3x ATR`).
- **Fair Value Gaps (FVG)**: 3-candle liquidity voids (`BULLISH_FVG` / `BEARISH_FVG`).
- **Liquidity Pools & Structure**: Swing-based Buy-Side/Sell-Side liquidity targets and Break of Structure (BOS) / Change of Character (CHoCH) context.

### 4. Active Position Supervision & Unified Trade Ledger (`ActivePositionsDrawer`, `LedgerDesk`)
- **Fractional & Contract Order Execution**: `OrderExecutionModal` accepts fractional sizes down to `0.00001` (e.g., `0.05` BTC, `0.02` Gold lots) as well as NIFTY `65`-unit lots.
- **Continuous Background Monitor**: FastAPI's `background_market_agent()` updates live unrealized P&L every 3 seconds, ratchets stops to breakeven at TP1, and closes trades automatically when SL or TP2 is breached. Manual **Trail to BE** and **Square Off** controls are available in the drawer.
- **Exact Zerodha Fee & Tax Attribution** (`backend/app/core/risk_manager.py`):
  - Brokerage: `₹20` per order (`₹40` round trip)
  - STT: `0.125%` on option sell turnover
  - Exchange Turnover Charge: `0.05%` on total turnover
  - GST: `18%` on `(Brokerage + Exchange turnover)`
  - SEBI Charges: `0.0001%` (`₹10` per crore)
  - Stamp Duty: `0.003%` on buy turnover
- **Portfolio Analytics**: Win rate, profit factor, average win/loss, expectancy (`₹/trade`), net P&L in INR/USD, and a UI **Reset Ledger** action (`POST /api/ledger/reset`).

---

## How It Runs (Architecture)

```
┌──────────────────────────────────────────────────────────────────────┐
│ Browser (React 18 + TypeScript + Tailwind + TradingView Widgets)     │
│  ├─ REST Polling (/api/ticker, /api/nifty, /api/scalper/*, /api/smc) │
│  └─ WebSocket (/api/ws/live every 2s)                                │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ HTTP / WS (Port 8000; or Vite proxy :5173)
┌───────────────────────────────▼──────────────────────────────────────┐
│ FastAPI Backend (backend/main.py + backend/app/api/router.py)        │
│  ├─ Lifespan Background Task: background_market_agent() (every 3s)   │
│  ├─ Serves compiled SPA from frontend/dist/ when present             │
│  ├─ Core Engines (backend/app/core/):                                │
│  │   ├─ market_feed.py   -> Coinbase BTC-USD / yfinance / Binance    │
│  │   │                      + thread-safe TTL cache + offline walk   │
│  │   ├─ nifty_options.py -> CPR, 15m ORB, Supertrend, Option Chain   │
│  │   ├─ micro_scalper.py -> 5m Regime + 1m Trigger + Latch + SL/TP   │
│  │   ├─ smart_money.py   -> Order Blocks, FVGs, Liquidity Pools      │
│  │   ├─ risk_manager.py  -> Zerodha fees, spread drag, analytics     │
│  │   └─ storage.py       -> RLock-guarded JSON persistence           │
│  └─ Persistent Data (TRADING_DATA_DIR or backend/data/):             │
│      ├─ trading_config.json                                          │
│      ├─ trading_state.json                                           │
│      └─ trade_ledger.json                                            │
└──────────────────────────────────────────────────────────────────────┘
```

### Live Market Data Pipeline (`backend/app/core/market_feed.py`)
1. **Bitcoin (`BTC/USD`)**: Queries **Coinbase Exchange public API** (`https://api.exchange.coinbase.com/products/BTC-USD/stats` and `/candles`) first so spot and candle prices align 1:1 with the `COINBASE:BTCUSD` chart. Falls back to `yfinance` (`BTC-USD`) and then Binance (`BTCUSDT`).
2. **Gold (`XAU/USD`)**: Queries `yfinance` (`GC=F`) with cached 3s spot / 30s fallback candle persistence.
3. **NIFTY 50 / Bank Nifty / India VIX**: Queries `yfinance` (`^NSEI`, `^NSEBANK`, `^INDIAVIX`) with 1.2s timeouts so UI endpoints never hang.
4. **Offline / Sandbox Resilience**: Fast socket probe (`1.1.1.1:53`) detects offline environments in `<100ms` and generates deterministic 5-minute-bucket random-walk candles cached for 30s so signals remain stable offline.

### API & WebSocket Endpoints (`backend/app/api/router.py`)
All routes are mounted under `/api`:

| Method & Path | Description |
| :--- | :--- |
| `GET /api/ticker` | Live ticker ribbon (NIFTY50, BANKNIFTY, GOLD, BITCOIN, INDIA_VIX), NSE session gate, global tone |
| `GET /api/nifty` | NIFTY 50 CPR pivots, 15m ORB, box compression, technicals, and setups |
| `GET /api/scalper/{asset}?timeframe=1m` | MTF-DRSE evaluation for `gold` or `btc` / `bitcoin` |
| `GET /api/smc/{asset}` | Smart Money Order Blocks, FVGs, and liquidity pools (`nifty`, `gold`, `btc`) |
| `GET /api/positions` | Active open trades synced with live prices |
| `POST /api/trades/execute` | Opens a new position in `trading_state.json` |
| `POST /api/trades/trail-be/{trade_id}` | Ratchets an open trade's stop loss to entry price |
| `POST /api/trades/close/{trade_id}` | Squares off an open trade, applies fees, and writes to `trade_ledger.json` |
| `GET /api/ledger` | Closed trade history and portfolio analytics |
| `POST /api/ledger/reset` | Clears all closed trades (or filters by `?asset=`) |
| `GET / POST /api/config` | Reads or persists capital, USD/INR rate, and lot/risk settings |
| `WS /api/ws/live` | Pushes `TICK_UPDATE` payloads (NIFTY, Gold, Bitcoin, active positions) every 2 seconds |

---

## Project Structure

```text
india_day_trader/
├── backend/
│   ├── main.py                  # FastAPI entrypoint, background_market_agent, SPA serving
│   ├── requirements.txt         # FastAPI, uvicorn, pandas, numpy, yfinance, ta, websockets
│   ├── data/                    # Runtime JSON state (config, active positions, closed ledger)
│   └── app/
│       ├── api/
│       │   └── router.py        # REST & WebSocket endpoints
│       └── core/
│           ├── market_feed.py   # Multi-asset data feeds, NSE hours gate, caching
│           ├── nifty_options.py # NIFTY CPR, 15m ORB, Supertrend, 65-lot option chain
│           ├── micro_scalper.py # 5m+1m scalper, 5m latch, ATR stops, auto-BE ratchet
│           ├── smart_money.py   # Order blocks, FVGs, liquidity pools
│           ├── risk_manager.py  # Zerodha tax engine & portfolio metrics
│           └── storage.py       # Thread-safe JSON storage & TRADING_DATA_DIR support
├── frontend/
│   ├── package.json             # React 18, Vite 6, TypeScript, Tailwind CSS, lightweight-charts
│   ├── vite.config.ts           # Dev server (:5173) with /api & /ws proxy to :8000
│   ├── dist/                    # Compiled production bundle served by FastAPI
│   └── src/
│       ├── App.tsx              # Root layout, WebSocket subscription, drawers & modals
│       ├── components/          # Header, Sidebar, TradingViewChart, TradingChart, Modals
│       ├── views/               # NiftyDesk, GoldDesk, CryptoDesk, SmcDesk, LedgerDesk
│       ├── services/            # Axios client (api.ts) & WebSocket client (websocket.ts)
│       └── types/               # Shared TypeScript interfaces
├── deploy/
│   ├── Dockerfile               # Multi-stage Node 20 -> Python 3.11-slim build
│   ├── docker-compose.yml       # Single-container service + persistent apex_data volume
│   ├── nginx.conf               # Reverse proxy with WebSocket upgrade headers
│   └── .env.example             # Environment variable template
└── tests/
    ├── test_api.py              # FastAPI integration tests (uses isolated temp TRADING_DATA_DIR)
    └── backtest_scalper.py      # MTF-DRSE quantitative simulation script
```

---

## Prerequisites

- **Python**: `3.9+` (Docker image uses `3.11-slim`)
- **Node.js & npm**: `18+` / `20+` (for building or developing the React frontend)

### First-Time Dependency Setup

If you are setting up a fresh clone without an existing `venv/` or `frontend/node_modules/`:

```bash
# 1. Create and populate Python virtual environment
python3 -m venv venv
./venv/bin/pip install --upgrade pip
./venv/bin/pip install -r backend/requirements.txt

# 2. Install frontend dependencies
npm install --prefix frontend
```

---

## Running Locally

### Option A: Single-Server Production Mode (Recommended)

Compiles the React frontend into `frontend/dist/` and serves both the UI and API/WebSockets from FastAPI on port `8000`:

```bash
# 1. Build the frontend bundle
npm run build --prefix frontend

# 2. Start the FastAPI server
PYTHONPATH=. ./venv/bin/python3 backend/main.py
```

Open **`http://localhost:8000`** in your browser.

### Option B: Development Mode (Hot-Reload)

Run the backend and Vite dev server in two terminals. Vite automatically proxies `/api` and `/ws` requests (`frontend/vite.config.ts`) to `localhost:8000`:

**Terminal 1 — Backend API & WebSocket:**
```bash
PYTHONPATH=. ./venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 2 — Frontend Vite Dev Server:**
```bash
npm run dev --prefix frontend
```

Open **`http://localhost:5173`** in your browser.

### Local Troubleshooting
- **Port `8000` already in use (`Errno 48`)**:
  ```bash
  kill $(lsof -t -i:8000) 2>/dev/null || true
  ```
- **Broken `venv/bin/python3` symlink** (e.g., after moving directories on macOS): recreate the venv or repoint the symlink to your system Python 3 binary (`python3 -m venv --upgrade venv`).

---

## Configuration & Data Persistence

- **Storage Location**: Runtime files (`trading_config.json`, `trading_state.json`, `trade_ledger.json`) live in `backend/data/` by default. Set the `TRADING_DATA_DIR` environment variable to override this directory (used automatically by tests so production trades are never overwritten).
- **Environment Variables** (`deploy/.env.example`):
  - `PORT` (default `8000`)
  - `ENVIRONMENT` (`development` / `production`)
  - `TRADING_DATA_DIR` (optional custom directory for JSON state)
  - `ZERODHA_API_KEY` / `ZERODHA_API_SECRET` (placeholders if connecting live broker order routing)

---

## Testing & Backtesting

### Automated API & Risk Integration Tests
`tests/test_api.py` creates a temporary `TRADING_DATA_DIR` so running tests never modifies your real trade ledger:

```bash
PYTHONPATH=. ./venv/bin/pytest tests/test_api.py -v
```

### Strategy Backtest Simulation
Runs the 5m + 1m `MTF-DRSE` logic across simulated market cycles (uptrend, downtrend, chop) with realistic exchange fee/spread friction:

```bash
PYTHONPATH=. ./venv/bin/python3 tests/backtest_scalper.py
```

---

## Docker & Cloud Deployment

### Run with Docker Compose
Run from the **repository root** (required because `deploy/docker-compose.yml` sets `context: ..`):

```bash
docker compose -f deploy/docker-compose.yml up -d --build
```

The app starts on port `8000` with persistent storage mounted to the `apex_data` Docker volume (`/app/backend/data`).

### Deploying to Oracle Cloud (OCI Always Free Ubuntu VM)
1. Provision an Ubuntu 24.04 Minimal VM (`VM.Standard.A1.Flex` or `VM.Standard.E2.1.Micro`) in a public subnet with an Internet Gateway and Security List Ingress Rule allowing TCP port `8000`.
2. On the VM, enable swap (recommended on `1 GB` Micro instances), install Docker, and open Ubuntu's `iptables` port `8000`:
   ```bash
   sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   sudo apt update && sudo apt install -y docker.io docker-compose-v2
   sudo systemctl enable --now docker
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 8000 -j ACCEPT
   ```
3. Sync the codebase from your machine and launch:
   ```bash
   tar --exclude='venv' --exclude='node_modules' --exclude='.git' -czf - . | ssh -i ~/Downloads/<your-key>.key ubuntu@<SERVER_IP> "mkdir -p ~/india_day_trader && tar -xzf - -C ~/india_day_trader && cd ~/india_day_trader && sudo docker compose -f deploy/docker-compose.yml up -d --build"
   ```
4. **(Optional) HTTPS & Port 80 Reverse Proxy**: Copy `deploy/nginx.conf` to `/etc/nginx/sites-available/apex-trader`, link to `sites-enabled`, and run `certbot --nginx` for TLS + `wss://` WebSocket upgrades.

---

## License

Private proprietary trading software.
