from fastapi import APIRouter
from fastapi.responses import FileResponse, Response
from app.utils.constants import STATIC_DIR

router = APIRouter()


@router.get("/")
async def serve_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
