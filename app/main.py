"""FastAPI application entry point."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.routers import operations, tax

app = FastAPI(title="Polish Stock Tax Calculator")

# Mount static files
static_path = Path(__file__).resolve().parent.parent / "static"
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

# Include routers
app.include_router(operations.router, tags=["operations"])
app.include_router(tax.router, tags=["tax"])
