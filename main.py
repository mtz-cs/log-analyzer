from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

load_dotenv()
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from analysis_service import process_log_file
from api.routes import router
from config import settings
from error_cache import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


async def _scan_loop() -> None:
    while True:
        try:
            await process_log_file(settings.log_file_path)
        except Exception:
            logger.exception("Error during scheduled log scan")
        await asyncio.sleep(settings.scan_interval_seconds)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Path("data").mkdir(exist_ok=True)
    init_db()
    scan_task = asyncio.create_task(_scan_loop())
    logger.info(
        "Started log scan loop (interval=%ds, log=%s, llm=custom-proxy)",
        settings.scan_interval_seconds,
        settings.log_file_path,
    )
    yield
    scan_task.cancel()


app = FastAPI(title="UiPath Log Analyzer", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
async def health():
    return {"status": "ok"}


app.mount("/", StaticFiles(directory="static", html=True), name="static")


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=True,
    )
