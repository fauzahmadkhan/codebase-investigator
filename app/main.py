from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.controllers.api_controller import router as api_router
from app.controllers.site_controller import router as site_router
from app.config import get_settings
from app.exceptions.handlers import register_exception_handlers
from app.utils.constants import STATIC_DIR

settings = get_settings()
app = FastAPI(title=settings.app_name)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(api_router)
app.include_router(site_router)
register_exception_handlers(app)
