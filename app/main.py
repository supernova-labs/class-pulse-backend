from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import admin, questions, sessions


def create_app() -> FastAPI:
    app = FastAPI(title="Class Pulse API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(sessions.router)
    app.include_router(questions.router)
    app.include_router(admin.router)

    # /healthz is reserved/intercepted by Google Frontend on run.app — use /health
    @app.get("/health", operation_id="health_check", tags=["public"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
