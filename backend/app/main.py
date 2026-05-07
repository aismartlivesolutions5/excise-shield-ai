import logging
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from backend.app.routers import dashboard, risk, alerts, explain, feedback, products, auth, gis, chat, ingest
from backend.app.routers.fir import router as fir_router, seizure_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app = FastAPI(
    title="ExciseShield AI",
    description="AI-Driven Enforcement Intelligence System for AP Prohibition & Excise Department",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard.router)
app.include_router(risk.router)
app.include_router(alerts.router)
app.include_router(explain.router)
app.include_router(feedback.router)
app.include_router(products.router)
app.include_router(auth.router)
app.include_router(gis.router)
app.include_router(chat.router)
app.include_router(ingest.router)
app.include_router(fir_router)
app.include_router(seizure_router)

PROJECT_ROOT = Path(__file__).parents[2]

MOBILE_DIR = PROJECT_ROOT / "mobile_app"
if MOBILE_DIR.exists():
    app.mount("/mobile", StaticFiles(directory=MOBILE_DIR, html=True), name="mobile")

FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/app", StaticFiles(directory=FRONTEND_DIST, html=True), name="react-app")


@app.get("/")
def root():
    if FRONTEND_DIST.exists():
        return RedirectResponse(url="/app/")
    return RedirectResponse(url="/docs")


@app.get("/api/v1/health")
def health():
    return {
        "status": "healthy",
        "service": "ExciseShield AI",
        "version": "1.0.0",
    }
