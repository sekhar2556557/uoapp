from app.routers.auth import router as auth_router
from app.routers.measurements import router as measurements_router
from app.routers.alerts import router as alerts_router
from app.routers.reports import router as reports_router
from app.routers.users import router as users_router
from app.routers.settings import router as settings_router
from app.routers.utils import router as utils_router
from app.routers.analytics import router as analytics_router
from app.routers.exports import router as exports_router
from app.routers.report_templates import router as report_templates_router
from app.routers.ml import router as ml_router

__all__ = [
    "auth_router", "measurements_router", "alerts_router",
    "reports_router", "users_router", "settings_router", "utils_router",
    "analytics_router", "exports_router", "report_templates_router", "ml_router"
]
