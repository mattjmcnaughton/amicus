"""Static file serving for the frontend in production."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

FRONTEND_DIST = Path(__file__).parent / "frontend" / "dist"


def mount_frontend(app: FastAPI) -> None:
    """Mount the frontend static files if the dist directory exists.

    In production, the frontend is built to `web/frontend/dist/` and served
    as static files. In development, the frontend dev server runs separately.
    """
    if FRONTEND_DIST.is_dir():
        # The OAuth consent page is a client route that apps send the browser to.
        @app.get("/connect/{rest:path}", include_in_schema=False)
        async def connect_page(rest: str) -> FileResponse:
            return FileResponse(
                FRONTEND_DIST / "index.html", headers={"Cache-Control": "no-store"}
            )

        @app.get("/glossary", include_in_schema=False)
        @app.get("/preventive", include_in_schema=False)
        async def reference_page() -> FileResponse:
            return FileResponse(
                FRONTEND_DIST / "index.html", headers={"Cache-Control": "no-store"}
            )

        app.mount(
            "/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend"
        )
