from contextlib import asynccontextmanager
import os
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from backend.config import UPLOAD_DIR, OUTPUT_DIR
from backend.database import ensure_schema_migrations, get_db
from backend.branding import get_hospital_settings_dict
from backend.pipeline_adapter import start_background_warmup, get_warmup_status
from backend.routes.auth import router as auth_router
from backend.routes.admin import router as admin_router
from backend.routes.doctor import router as doctor_router

ensure_schema_migrations()


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    # Pre-warm PyTorch, CUDA kernels, Matplotlib, and CNN checkpoints in background
    # immediately upon server boot so clinical scans execute in ~0.3-1.5s.
    start_background_warmup()
    yield


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.method in ("GET", "HEAD") and response.status_code < 400:
            path = request.url.path
            if path.startswith("/outputs/"):
                response.headers.setdefault("Cache-Control", "public, max-age=86400")
            elif path.startswith("/uploads/branding/"):
                response.headers.setdefault("Cache-Control", "public, max-age=60, must-revalidate")
            elif path.startswith("/uploads/"):
                response.headers.setdefault("Cache-Control", "public, max-age=300")
        return response


app = FastAPI(
    title="ClinicalLens API",
    description="Local, privacy-first multimodal clinical decision-support platform",
    version="2.0.0",
    lifespan=lifespan,
)

# Security, Compression, and CORS
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=800)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static file access for generated figures and uploaded docs
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
app.mount("/outputs", StaticFiles(directory=str(OUTPUT_DIR)), name="outputs")

# Include Routers
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(doctor_router)


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "ClinicalLens Local Server",
        "version": "2.0.0",
        "mode": "privacy-first-local",
        "warmup": get_warmup_status(),
    }


@app.get("/api/branding")
def get_public_branding(response: Response):
    """Returns hospital name, software brand, tagline, logo URL, and watermark metadata."""
    response.headers["Cache-Control"] = "public, max-age=30"
    data = get_hospital_settings_dict()
    return {
        k: data.get(k)
        for k in (
            "hospital_name",
            "hospital_address",
            "hospital_phone",
            "hospital_email",
            "hospital_website",
            "accreditation_id",
            "department_name",
            "software_name",
            "software_tagline",
            "logo_url",
            "has_custom_logo",
            "watermark_text",
            "watermark_opacity",
            "watermark_enabled",
            "verified_by_name",
            "verified_by_title",
        )
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=False)
