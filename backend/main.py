import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import (
    analytics_dashboard,
    auth_profiles,
    llm_extraction,
    projects,
    public_portfolio,
    teacher_reviews,
)

logger = logging.getLogger(__name__)

# Frontend local: siempre permitido, también en staging.
LOCAL_FRONTEND_ORIGINS = ("http://localhost:3000", "http://127.0.0.1:3000")


def cors_allowed_origins(raw: str | None = None) -> list[str]:
    """Dominios autorizados por CORS: el frontend local más los de CORS_ALLOWED_ORIGINS.

    CORS_ALLOWED_ORIGINS lleva los dominios separados por comas (por ejemplo, la URL del
    frontend en Vercel). Se ignora "*" porque la API acepta credenciales: solo dominios conocidos.
    """
    if raw is None:
        raw = os.getenv("CORS_ALLOWED_ORIGINS", "")
    origins = list(LOCAL_FRONTEND_ORIGINS)
    for item in raw.split(","):
        origin = item.strip().rstrip("/").lower()
        if not origin:
            continue
        if not origin.startswith(("http://", "https://")):
            logger.warning("CORS_ALLOWED_ORIGINS: se ignora %r (debe empezar con https:// o http://).", origin)
            continue
        if origin not in origins:
            origins.append(origin)
    return origins


app = FastAPI(
    title="SkillFISI API - UNMSM",
    description="API REST para Gestión de Portafolios Académicos, Extracción IA, Validación Docente, Portafolio Público y Panel Analítico Gerencial (FISI - UNMSM)",
    version="2.2.0",
)

# Configuración CORS (dominios del frontend en CORS_ALLOWED_ORIGINS, ver backend/.env.example)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 1. Módulo 3.1 - Autenticación y Perfiles
app.include_router(auth_profiles.router)

# 2. Módulo 3.2 - Registro de Proyectos y Evidencias
app.include_router(projects.router)

# 3. Módulo 3.3 - Extracción con IA y Métricas de Caché (Erick)
app.include_router(
    llm_extraction.router,
    prefix="/api/v1/llm",
    tags=["Módulo 3.3 - Extracción con IA"],
)

# 4. Módulo 3.4 / HU07 y HU10 - Bandeja, Revisión Docente y Sello Oficial (Arnol)
app.include_router(teacher_reviews.router)

# 5. Módulo 3.5 / HU11 - Portafolio Profesional Público y Ley N.° 29733 (Arnol)
app.include_router(public_portfolio.router)

# 6. Módulo 3.6 / HU12 y HU13 - Panel Analítico y Gerencial para Autoridades FISI (Arnol)
app.include_router(analytics_dashboard.router)


@app.get("/", tags=["Health Check"])
def health_check():
    return {
        "status": "online",
        "system": "SkillFISI Backend API",
        "module_3_1": "active",
        "module_3_2": "active",
        "module_3_3": "active",
        "module_3_4": "active",
        "module_3_5": "active",
        "module_3_6": "active",
    }