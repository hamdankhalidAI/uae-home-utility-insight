"""Routes for the web page and generated charts."""

import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from utility_insight.config import OUTBOX_DIR, WEB_DIR

router = APIRouter(include_in_schema=False)

# Only chart files are served: the outbox also holds private readings.
CHART_NAME = re.compile(r"simulation(?:_\d+)?(?:_detailed)?\.(?:svg|png)")


@router.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@router.get("/charts/{name}")
def chart(name: str) -> FileResponse:
    path = OUTBOX_DIR / name
    if not CHART_NAME.fullmatch(name) or not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path)
