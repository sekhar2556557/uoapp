from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os

from app.config import settings
from app.database import init_db
from app.routers import (
    auth_router, measurements_router, alerts_router,
    reports_router, users_router, settings_router, utils_router,
    analytics_router, exports_router, report_templates_router, ml_router
)
from app.middleware import AuditMiddleware, RequestContextMiddleware

app = FastAPI(
    title="MaternaKARE API",
    description="Healthcare API for urine measurement and fluid balance tracking with AI-powered image analysis",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Audit logging middleware (order matters - added after CORS)
app.add_middleware(AuditMiddleware)
app.add_middleware(RequestContextMiddleware)

# Mount uploads directory for serving images
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

# Create reports directory for generated files
os.makedirs(settings.REPORTS_DIR, exist_ok=True)

# Include routers
app.include_router(auth_router)
app.include_router(measurements_router)
app.include_router(alerts_router)
app.include_router(reports_router)
app.include_router(users_router)
app.include_router(settings_router)
app.include_router(utils_router)
app.include_router(analytics_router)
app.include_router(exports_router)
app.include_router(report_templates_router)
app.include_router(ml_router)


@app.on_event("startup")
async def startup_event():
    """Initialize database on startup."""
    init_db()


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "MaternaKARE API",
        "version": "1.0.0",
        "docs": "/api/docs"
    }


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}
