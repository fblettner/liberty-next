from __future__ import annotations

from liberty.web.access import router as access_router
from liberty.web.actions import router as actions_router
from liberty.web.admin import router as admin_router
from liberty.web.changesets import router as changesets_router
from liberty.web.charts import router as charts_router
from liberty.web.dictgen import router as dictgen_router
from liberty.web.connectors import router as connectors_router
from liberty.web.dashboards import router as dashboards_router
from liberty.web.explorer import router as explorer_router
from liberty.web.export import router as export_router
from liberty.web.jobs import router as jobs_router
from liberty.web.jobs import user_router as user_jobs_router
from liberty.web.license import router as license_router
from liberty.web.menus import router as menus_router
from liberty.web.app_pages import router as app_pages_router
from liberty.web.cutover import router as cutover_router
from liberty.web.plugins import router as plugins_router
from liberty.web.reports import router as reports_router
from liberty.web.screens import router as screens_router
from liberty.web.theme import manifest_router
from liberty.web.locales import router as locales_router
from liberty.web.theme import router as theme_router
from liberty.web.views import router as views_router
from liberty.web.notifications import router as notifications_router
from liberty.web.logs import router as logs_router
from liberty.web.retention import router as retention_router
from liberty.web.promotion import router as promotion_router
from liberty.web.developer import router as developer_router

__all__ = [
    "access_router",
    "actions_router",
    "admin_router",
    "changesets_router",
    "charts_router",
    "dictgen_router",
    "connectors_router",
    "dashboards_router",
    "explorer_router",
    "export_router",
    "jobs_router",
    "user_jobs_router",
    "license_router",
    "menus_router",
    "app_pages_router",
    "cutover_router",
    "plugins_router",
    "reports_router",
    "screens_router",
    "locales_router",
    "theme_router",
    "manifest_router",
    "views_router",
    "notifications_router",
    "logs_router",
    "retention_router",
    "promotion_router",
    "developer_router",
]
