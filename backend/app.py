from contextlib import asynccontextmanager
import os
from typing import Any, Optional
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from auth import AuthError
from config import Config, get_frontend_dist_dir
from db import init_db, is_postgres_dsn
from routes.admin import router as admin_router
from routes.student import router as student_router
from seed import seed_if_empty

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIST_DIR = get_frontend_dist_dir()


def create_app(
    db_path: Optional[str] = None,
    admin_passcode: Optional[str] = None,
    secret_key: Optional[str] = None,
    seed_data: bool = False,
    supabase_url: Optional[str] = None,
    supabase_jwt_secret: Optional[str] = None,
    supabase_jwt_audience: Optional[str] = None,
    supabase_jwks_client: Optional[Any] = None,
) -> FastAPI:
    resolved_db = db_path or Config.DATABASE_PATH
    resolved_passcode = admin_passcode or Config.ADMIN_PASSCODE
    resolved_secret = secret_key or Config.SECRET_KEY
    resolved_supabase_url = (
        Config.SUPABASE_URL if supabase_url is None else supabase_url
    )
    resolved_supabase_jwt_secret = (
        Config.SUPABASE_JWT_SECRET if supabase_jwt_secret is None else supabase_jwt_secret
    )
    resolved_supabase_audience = (
        Config.SUPABASE_JWT_AUDIENCE if supabase_jwt_audience is None else supabase_jwt_audience
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        if not application.state.db_path:
            raise RuntimeError(
                "Supabase PostgreSQL is required. Set EXAM_PORTAL_DB_URL in backend/.env "
                "(SQLite fallback is disabled)."
            )
        if (
            db_path is None
            and not is_postgres_dsn(application.state.db_path)
            and not Config.ALLOW_SQLITE
        ):
            raise RuntimeError(
                "SQLite fallback is disabled. Set EXAM_PORTAL_DB_URL in backend/.env "
                "to your Supabase PostgreSQL connection URL."
            )
        init_db(application.state.db_path)
        if seed_data:
            seed_if_empty(application.state.db_path)
        yield

    application = FastAPI(title=Config.EXAM_TITLE, lifespan=lifespan)
    application.state.db_path = resolved_db
    application.state.admin_passcode = resolved_passcode
    application.state.secret_key = resolved_secret
    application.state.supabase_url = resolved_supabase_url
    application.state.supabase_jwt_secret = resolved_supabase_jwt_secret
    application.state.supabase_jwt_audience = resolved_supabase_audience
    application.state.supabase_jwks_client = supabase_jwks_client

    @application.exception_handler(AuthError)
    async def auth_error_handler(_request: Request, exc: AuthError):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(student_router)
    application.include_router(admin_router)

    # Serve compiled React frontend when frontend/dist exists
    assets_dir = os.path.join(FRONTEND_DIST_DIR, "assets")
    if os.path.isdir(assets_dir):
        application.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @application.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        if full_path and os.path.isdir(FRONTEND_DIST_DIR):
            candidate = os.path.abspath(os.path.join(FRONTEND_DIST_DIR, full_path))
            if candidate.startswith(FRONTEND_DIST_DIR + os.sep) and os.path.isfile(candidate):
                return FileResponse(candidate)
        index_html = os.path.join(FRONTEND_DIST_DIR, "index.html")
        if os.path.isfile(index_html):
            return FileResponse(index_html)
        return JSONResponse(
            {
                "message": "Exam Portal API is running. Start the React frontend dev server in frontend/ or run npm run build."
            }
        )

    return application


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
