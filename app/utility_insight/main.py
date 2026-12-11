"""Application entry point: builds the FastAPI app and runs the server."""

import logging

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint
from starlette.middleware.trustedhost import TrustedHostMiddleware

from utility_insight import config
from utility_insight.api import bills, pages, readings
from utility_insight.api.errors import add_error_handlers


def create_app() -> FastAPI:
    """Build the application."""
    app = FastAPI(title="UAE Home Utility Insight")
    # The app has no login, so refuse requests that other sites send through the
    # user's browser (DNS rebinding and cross-site requests).
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[config.HOST, "localhost"])
    app.middleware("http")(_guard_posts)
    app.include_router(bills.router)
    app.include_router(readings.router)
    app.include_router(pages.router)
    app.mount("/static", StaticFiles(directory=config.WEB_DIR / "static"), name="static")
    add_error_handlers(app)
    return app


async def _guard_posts(request: Request, call_next: RequestResponseEndpoint) -> Response:
    """Reject cross-site and oversized uploads before reading their body."""
    if request.method == "POST":
        if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
            return JSONResponse({"error": "Cross-site requests are not allowed."}, 403)
        length = request.headers.get("content-length", "")
        if not length.isdigit() or not 0 < int(length) <= config.MAX_UPLOAD_BYTES:
            return JSONResponse({"error": "File or request exceeds the 15 MB limit."}, 413)
    return await call_next(request)


def main() -> None:
    """Run the local server."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    config.load_environment()
    print(f"Open http://{config.HOST}:{config.PORT}")
    uvicorn.run(create_app(), host=config.HOST, port=config.PORT, log_level="warning")


if __name__ == "__main__":
    main()
