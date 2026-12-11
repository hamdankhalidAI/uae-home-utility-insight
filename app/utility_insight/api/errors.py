"""Turn exceptions into the {"error": "..."} responses the page expects."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from utility_insight.core.errors import InsightError

logger = logging.getLogger(__name__)


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(InsightError)
    def user_error(_: Request, exc: InsightError) -> JSONResponse:
        return JSONResponse({"error": str(exc)}, status_code=400)

    @app.exception_handler(RequestValidationError)
    def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Log which fields failed, but not their values, which may be private.
        fields = [".".join(map(str, error["loc"])) for error in exc.errors()]
        logger.warning("Invalid request to %s: %s", request.url.path, fields)
        return JSONResponse({"error": "The request was not valid."}, status_code=400)

    @app.exception_handler(Exception)
    def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unexpected error in %s", request.url.path, exc_info=exc)
        return JSONResponse({"error": "Unable to process request."}, status_code=500)
