from contextlib import asynccontextmanager
import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from api.auth import validate_auth_config
from api.routes import auth, rounds, courses
from storage import get_repository


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_auth_config()
    yield


app = FastAPI(
    title="Golf Intelligence Engine API",
    description="Backend API for the Golf Intelligence Engine",
    version="1.0.0",
    lifespan=lifespan,
)

# Safe CORS configuration: never pair wildcard '*' with allow_credentials=True
_is_prod = os.getenv("ENVIRONMENT", "development").strip().lower() == "production"
_raw_origins = os.getenv("CORS_ORIGINS", "*").strip()
if _raw_origins == "*" or not _raw_origins:
    _cors_origins = ["*"]
    _cors_allow_credentials = False
else:
    _cors_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]
    if not _is_prod:
        for _local_origin in ("http://127.0.0.1:5500", "http://localhost:5500"):
            if _local_origin not in _cors_origins:
                _cors_origins.append(_local_origin)
    _cors_allow_credentials = True

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_cors_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Auth"])
app.include_router(rounds.router, prefix="/api/v1/rounds", tags=["Rounds"])
app.include_router(courses.router, prefix="/api/v1/courses", tags=["Courses"])


@app.get("/api/v1/live", tags=["Health"])
def liveness_check():
    """Lightweight container liveness probe (process is up)."""
    return {"status": "alive"}


@app.get("/api/v1/health", tags=["Health"])
def health_check():
    """Readiness probe: HTTP 200 when DB is healthy, HTTP 503 when unavailable."""
    try:
        db_health = get_repository().health_check()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable. Database connection failed.",
        )
    if not db_health.get("ok"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable. Please try again later.",
        )
    return {"status": "healthy", "service": "Golf Intelligence Engine"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.server:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")), reload=True)
