import os
import asyncio
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.app.api.router import router as api_router
from backend.app.core.storage import load_config, load_active_trades, load_trade_ledger
from backend.app.core.micro_scalper import sync_all_positions

async def background_market_agent():
    """Continuously monitors open scalps, auto-ratchets SL to breakeven, and exits on target/stop."""
    while True:
        try:
            sync_all_positions()
        except Exception:
            pass
        await asyncio.sleep(3.0)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: ensure data storage directory exists and ledger is initialized
    load_config()
    load_active_trades()
    load_trade_ledger()
    agent_task = asyncio.create_task(background_market_agent())
    yield
    # Shutdown cleanly
    agent_task.cancel()

app = FastAPI(
    title="Apex Day Trader Terminal API",
    description="Institutional-Grade Intraday Scalping & NIFTY Options Engine",
    version="2.0.0",
    lifespan=lifespan,
)

# Enable CORS for local dev (Vite on :5173 / :3000) and cloud deployments
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API endpoints
app.include_router(api_router, prefix="/api")

# Serve frontend build if dist folder exists (e.g. single-container Docker deploy)
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        # Don't intercept API or WS routes
        if full_path.startswith("api") or full_path.startswith("ws"):
            return None
        file_path = FRONTEND_DIST / full_path
        if file_path.exists() and file_path.is_file():
            return FileResponse(str(file_path))
        return FileResponse(
            str(FRONTEND_DIST / "index.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"}
        )

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("backend.main:app", host="0.0.0.0", port=port, reload=True)
