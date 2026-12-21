import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes_admin import router as admin_router
from app.api.routes_auth import router as auth_router
from app.api.routes_health import router as health_router
from app.api.routes_servers import router as server_router
from app.api.routes_users import router as users_router
from app.core.config import CORS_ALLOWED_ORIGINS
from app.db.session import SessionLocal
from app.services.user_service import restore_active_peers

logging.basicConfig(level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Peers set with `wg set` are lost when the host reboots or wg-quick
    # restarts; put back every peer the database still considers connected.
    db = SessionLocal()
    try:
        restored = restore_active_peers(db)
        logger.info("Restored %d active WireGuard peer(s) on startup", restored)
    except Exception:  # never block the API from booting
        logger.exception("Peer restore on startup failed")
    finally:
        db.close()
    yield


app = FastAPI(title="VPN Platform API", lifespan=lifespan)

# Note: schema is managed by Alembic migrations (see /alembic), not
# Base.metadata.create_all(), so startup never silently mutates a
# production database. Run `alembic upgrade head` before first use.

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Provisioning-Key", "X-Admin-Key"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # Keep field-level validation detail (useful to a frontend integrating
    # the API) but never leak stack traces or internal paths.
    return JSONResponse(status_code=422, content={"success": False, "data": None, "error": exc.errors()})


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"success": False, "data": None, "error": exc.detail},
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    # Log full detail server-side; return nothing exception-specific to
    # the caller so internals (paths, query text, secrets) can never leak.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"success": False, "data": None, "error": "Internal server error"},
    )


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(server_router)
app.include_router(admin_router)
