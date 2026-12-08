from __future__ import annotations

from typing import Any

import logging
import os
import secrets
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware
from starlette.staticfiles import StaticFiles

from liberty import __version__
from liberty.ai.assistant import build_assistant
from liberty.ai.routes import router as ai_router
from liberty.web.ai_usage import router as ai_usage_router
from liberty.web.save_errors import install as install_save_errors
from liberty.auth.authstore import build_auth_backend
from liberty.auth.oidc import build_oidc
from liberty.auth.oauth import router as oauth_router
from liberty.auth.routes import router as auth_router
from liberty.auth.dependencies import OptionalPrincipal
from liberty.auth.tokens import MIN_SECRET_BYTES, TokenConfig, TokenService
from liberty.runtime import build_ai_usage, build_cutover, build_kept, build_oauth_grants, build_changesets_db, build_dispatcher, build_notifications, build_user_views, load_registry
from liberty.config import AuthSettings, Settings, load_settings
from liberty.connectors import ConnectorRegistry
from liberty.connectors.base import ConnectorError
from liberty.licensing import verify_license
from liberty.actions import load_actions
from liberty.charts import load_charts
from liberty.dashboards import load_dashboards
from liberty.menus import load_menus
from liberty.screens import load_screens
from liberty.web import (
    access_router,
    actions_router,
    admin_router,
    changesets_router,
    charts_router,
    dictgen_router,
    connectors_router,
    dashboards_router,
    explorer_router,
    export_router,
    jobs_router,
    user_jobs_router,
    license_router,
    menus_router,
    app_pages_router,
    cutover_router,
    plugins_router,
    reports_router,
    screens_router,
    theme_router,
    locales_router,
    manifest_router,
    views_router,
    notifications_router,
    logs_router,
    retention_router,
    promotion_router,
    developer_router,
)

_log = logging.getLogger("liberty")


class SPAStaticFiles(StaticFiles):
    """Serve a Vite build, falling back to ``index.html`` for client-side routes
    (so a hard refresh on ``/connectors`` doesn't 404). Mounted at ``/`` *after*
    the API routers, so it never shadows ``/api``, ``/auth``, ``/ai``, ``/admin``,
    ``/health``, ``/info`` or ``/docs``. With a *base_path* (``[app] base_path``),
    index.html goes out with its ``<base href>`` set to it."""

    def __init__(self, *args: Any, base_path: str = "", **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.base_path = base_path
        self._index: str | None = None

    def _index_response(self) -> Response:
        if self._index is None:
            html = (Path(str(self.directory)) / "index.html").read_text(encoding="utf-8")
            self._index = html.replace('<base href="/"', f'<base href="{self.base_path}/"', 1)
        return HTMLResponse(self._index, headers={"Cache-Control": "no-cache"})

    async def get_response(self, path, scope):
        if self.base_path and path in ("", ".", "index.html"):
            return self._index_response()
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404:
                if self.base_path:
                    return self._index_response()
                return self._fresh(await super().get_response("index.html", scope))
            raise
        return self._fresh(response) if path in ("", ".", "index.html") else response

    @staticmethod
    def _fresh(response: Response) -> Response:
        """index.html names the build's files (their names change at each build): a browser must ask
        for it again each time — without this it may keep an old one for hours after an upgrade and
        run the old application against the new server."""
        response.headers["Cache-Control"] = "no-cache"
        return response


class RootPathMiddleware:
    """Serve under ``[app] base_path``: set the ASGI ``root_path`` on every HTTP / WebSocket
    request that doesn't carry one from the server already, and drop the prefix from the path
    when the proxy kept it — so the routes (and the Socket.IO wrapper, which matches the raw
    path) see the same path whether the proxy strips the prefix or not."""

    def __init__(self, app: Any, root_path: str) -> None:
        self.app = app
        self.root_path = root_path

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] in ("http", "websocket") and not scope.get("root_path"):
            path = scope["path"]
            if path == self.root_path or path.startswith(self.root_path + "/"):
                path = path[len(self.root_path):] or "/"
            scope = {**scope, "root_path": self.root_path, "path": path, "raw_path": path.encode()}
        await self.app(scope, receive, send)


def _build_token_service(cfg: AuthSettings) -> TokenService:
    secret = cfg.jwt_secret
    if not secret:
        secret = secrets.token_urlsafe(48)
        _log.warning(
            "auth.jwt_secret is empty — using an ephemeral signing key; issued tokens "
            "won't survive a restart. Set LIBERTY_JWT_SECRET in the environment."
        )
    elif len(secret.encode("utf-8")) < MIN_SECRET_BYTES:
        _log.warning(
            "auth.jwt_secret is %d bytes — below the %d bytes RFC 7518 recommends for HS256. "
            "Tokens still work, but set LIBERTY_JWT_SECRET to a long random value "
            "(e.g. `openssl rand -base64 48`); release/install.sh generates one.",
            len(secret.encode("utf-8")), MIN_SECRET_BYTES,
        )
    return TokenService(
        TokenConfig(
            secret=secret,
            algorithm=cfg.jwt_algorithm,
            issuer=cfg.jwt_issuer,
            access_ttl=cfg.access_token_ttl,
            refresh_ttl=cfg.refresh_token_ttl,
            refresh_reuse_grace=cfg.refresh_reuse_grace,
        )
    )


def ensure_plugins_on_sys_path() -> None:
    """Make ``${LIBERTY_APPS_DIR}/../plugins/`` importable as a Python source root —
    so a ``python`` step's ``callable = "nomasx1.security:j_x"`` resolves to
    ``<apps-repo>/plugins/nomasx1/security.py`` without the operator wiring sys.path
    by hand (spec §5.3).

    Customer-specific code (proprietary SQL templates, business orchestration) lives
    in the apps repo, never in the open framework. The framework only provides the
    import hook and the generic primitives (see :mod:`liberty.etl`); the apps repo
    composes them with its private logic.

    Resolution: ``LIBERTY_APPS_DIR`` is the apps repo's ``config/`` subdir by
    convention, so ``plugins/`` is its sibling. When the env var isn't set we fall
    back to ``./plugins/`` relative to cwd (dev shell). The directory is only
    prepended when it exists; idempotent on repeat calls (re-imports / test
    rebuilds of the app)."""
    apps = os.environ.get("LIBERTY_APPS_DIR", "").strip()
    plugins = Path(apps).parent / "plugins" if apps else Path("plugins")
    if not plugins.is_dir():
        return
    resolved = str(plugins.resolve())
    if resolved in sys.path:
        return
    # Insert at index 0 so the apps repo's plugin packages win over any same-named
    # site-packages module (an audit trail for "why did my callable resolve to X?").
    sys.path.insert(0, resolved)
    _log.info("liberty.plugins importable from %s", resolved)


def bundled_static() -> Path:
    """The web interface built into the package (``liberty/static``): what a pip / pipx install serves when
    ``[app] static_dir`` (default ``frontend/dist``, beside the working directory) has none — the release
    workflow builds it into the wheel, so every install and every upgrade serves the interface of its own
    version. A source checkout or the Docker image has ``frontend/dist`` and never gets here."""
    return Path(__file__).parent / "static"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    ensure_plugins_on_sys_path()

    # ── Socket.IO ───────────────────────────────────────────────────────────
    # The Socket.IO server is created up-front (outside the lifespan) so we can
    # wrap the FastAPI app in ``socketio.ASGIApp`` below — uvicorn needs the
    # wrapped ASGI app as its entry point, and that's a sync operation that runs
    # before lifespan. The TokenService is also built early because the SIO
    # connect handler needs it for JWT verification.
    #
    # ``LibertySio`` registers its event handlers in __init__ and reads
    # ``self.app.state`` lazily inside the dashboard / log paths, so it's safe to
    # construct here even though ``app.state.connectors`` / .screens / .license
    # don't exist yet — they're populated by the lifespan before any client can
    # actually subscribe.
    token_service = _build_token_service(settings.auth)
    from liberty.sio import LibertySio
    # ``app`` itself doesn't exist yet — we'll set ``sio_layer.app`` once FastAPI
    # is constructed (a couple of lines down).
    sio_layer = LibertySio.__new__(LibertySio)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        # The server log on disk (liberty.logfile) first, so the startup itself is in it.
        from liberty.logfile import install as _install_server_log, uninstall as _uninstall_server_log
        try:
            app.state.log_handler = _install_server_log(settings)
        except Exception as exc:  # noqa: BLE001 — an unwritable log folder must not stop the server
            app.state.log_handler = None
            logging.getLogger("liberty").warning("server log file unavailable: %s", exc)
        app.state.license = verify_license(settings.license.key, master_key=settings.crypto.master_key)
        # what an application's function may change on the installation itself (the licence key, a pool's secret)
        from liberty.web.instance import Instance
        app.state.instance = Instance(app)
        if app.state.license.error and settings.license.key.strip():
            logging.getLogger("liberty.licensing").warning("license: %s", app.state.license.error)
        # Every later rebuild (Liberty Next → reload the configuration, the file watcher, a license rotation)
        # goes through liberty.runtime.rebuild_runtime — one lock, one code path.
        import asyncio
        app.state.runtime_lock = asyncio.Lock()
        app.state.connectors = load_registry(settings, app.state.license)
        app.state.connectors.state = app.state  # an endpoint served by a shared action runs it on this state
        app.state.menus = load_menus(settings.menus.config_path)
        app.state.screens = load_screens(settings.screens.config_path)
        app.state.charts = load_charts(settings.charts.config_path)
        app.state.actions = load_actions(settings.actions.config_path)
        app.state.dashboards = load_dashboards(settings.dashboards.config_path)
        from liberty.explorer import load_explorer
        from liberty.explorer.model import ModelCache
        from liberty.presets import presets_dir
        catalogue = presets_dir(settings.connectors.config_path)
        app.state.explorer = load_explorer(settings.explorer.config_path, presets_dir=catalogue)
        app.state.explorer_cache = ModelCache(presets_dir=catalogue)
        from liberty.notify import load_notification_rules
        app.state.notification_rules = load_notification_rules(settings.notify.config_path, strict=False)
        # Config file versioning — filesystem snapshot history (.versions/ next to the TOMLs) so the
        # config editors can list / diff / restore prior saves. Best-effort: a store init failure must
        # never block startup. Base dir = where the colocated config files live.
        app.state.config_versions = None
        try:
            from liberty.versioning import ConfigVersionStore, record_upgrades_if_changed
            store = ConfigVersionStore(settings.connectors.config_path.parent)
            app.state.config_versions = store
            # Upgrade history — record an install/upgrade row whenever the framework (liberty-next) OR
            # the licensed apps (liberty-apps) version changes from what we last ran. Idempotent across
            # restarts at the same versions; the apps entry is skipped when the bundle isn't installed.
            from liberty.config_merge import apps_version as _apps_version

            # pip metadata on a pipx / venv install, the materialised bundle's manifest on Docker
            apps_version: str | None = _apps_version(settings.connectors.config_path.parent)
            for entry in record_upgrades_if_changed(store, {"framework": __version__, "apps": apps_version}):
                _log.info("recorded %s %s: %s", entry["component"], entry["kind"], entry.get("summary"))
        except Exception:  # noqa: BLE001 — versioning is non-critical; log and continue
            _log.warning("config version store unavailable", exc_info=True)
        app.state.auth_backend = build_auth_backend(settings, app.state.connectors.pools)
        # Change packages — control tables on the configured pool. None when disabled so the route
        # capture hook short-circuits. Schema is created lazily here (idempotent), like nomaflow.
        app.state.changesets_db = await build_changesets_db(settings, app.state.connectors)
        # Per-user saved views (grid formats / chart specs) — durable replacement
        # for browser localStorage, on the auth pool. Self-bootstrapping + guarded
        # like the changesets table above so a bad/unreachable pool degrades the
        # feature rather than failing boot (the grid then just won't persist).
        app.state.user_views = await build_user_views(settings, app.state.connectors)
        app.state.ai_usage = await build_ai_usage(settings, app.state.connectors)
        app.state.kept = await build_kept(settings, app.state.connectors)
        app.state.cutover = await build_cutover(settings, app.state.connectors)
        app.state.oauth_grants = await build_oauth_grants(settings, app.state.connectors)
        if app.state.user_views is not None:
            from liberty.explorer.store import sync_bundled
            try:
                await sync_bundled(app.state.user_views, app.state.explorer)
            except Exception as exc:  # noqa: BLE001 — a catalogue problem must not stop the boot
                _log.warning("explorer: bundled catalogue not applied: %s", exc)
        # Notifications — the inbox table on [notify] pool (self-bootstrapping, guarded like the
        # two above) and the dispatcher (portal / email / action) the routes, hooks and jobs call.
        app.state.notifications = await build_notifications(settings, app.state.connectors)
        app.state.notify = build_dispatcher(app, settings)

        app.state.token_service = token_service
        from liberty.auth.throttle import LoginThrottle
        app.state.login_throttle = LoginThrottle(
            max_failures=settings.auth.login_max_failures, window_seconds=settings.auth.login_window_seconds,
        )
        app.state.oidc = build_oidc(settings.oidc, master_key=settings.crypto.master_key)
        app.state.ai = build_assistant(settings.ai, app.state.connectors, master_key=settings.crypto.master_key, state=lambda: app.state)
        from liberty.ai.appconfig import load_ai_config
        app.state.ai_config = load_ai_config(settings.ai.config_path)   # the apps' starters (ai.toml)
        from liberty.reports.wiring import build_reports
        app.state.reports = build_reports(settings, app.state.license)
        # Log-handler attach against the running loop. The SIO server itself is
        # already initialised + registered with ASGIApp (below) — handlers fire
        # the moment a client connects.
        sio_layer.attach_log_handler(loop=asyncio.get_running_loop())
        app.state.sio = sio_layer
        # nomaflow (Phase 13a chunk 3): build the registry + runner + scheduler,
        # start the scheduler (recovery sweep runs here, then APScheduler kicks
        # in for cron). app.state.jobs = NomaflowComponents (registry/runner/
        # scheduler/db). Lifespan shutdown stops the scheduler cleanly.
        from liberty.jobs.wiring import build_nomaflow, shutdown_nomaflow
        from liberty.notify.events import fire_job_event

        async def _on_run_finished(job: Any, run: Any, state: str, error: str | None, duration_minutes: float | None) -> None:
            # A finished run → the job rules (failure / succeeded / canceled / long_run) + the
            # job's own alerts.recipients on failure. The holders are read now, not at wiring
            # time, so a reload that swaps them is seen.
            alerts = getattr(job, "alerts", None)
            long_run = getattr(alerts, "on_long_run_minutes", None) if alerts is not None else None
            wants = alerts is not None and alerts.recipients and (alerts.on_failure or long_run)
            extra = list(alerts.recipients) if wants else None
            fire_job_event(
                getattr(app.state, "notification_rules", None), getattr(app.state, "notify", None),
                job_id=job.id, run_id=run.id, state=state, error=error, duration_minutes=duration_minutes,
                rows=getattr(run, "rows_affected", None), extra_recipients=extra,
                long_run_minutes=long_run if (alerts is not None and alerts.recipients) else None,
                on_failure=bool(alerts is not None and alerts.on_failure),
            )

        async def _on_run_missed(job: Any, run: Any, reason: str) -> None:
            # A scheduled fire that never ran (liberty.jobs.missed) → the ``missed`` job rules.
            expected = getattr(run, "scheduled_at", None)
            fire_job_event(
                getattr(app.state, "notification_rules", None), getattr(app.state, "notify", None),
                job_id=job.id, run_id=run.id, state="MISSED", error=reason, duration_minutes=None, rows=None,
                expected_at=expected.isoformat(timespec="minutes") if expected is not None else None,
            )

        async def _on_run_late(job: Any, reason: str, deadline: Any, first: Any) -> None:
            # Past the job's alerts.finish_by without a successful run (liberty.jobs.sla) → the
            # ``late`` job rules + the job's own alerts.recipients.
            alerts = getattr(job, "alerts", None)
            fire_job_event(
                getattr(app.state, "notification_rules", None), getattr(app.state, "notify", None),
                job_id=job.id, run_id="", state="LATE", error=reason, duration_minutes=None, rows=None,
                expected_at=deadline.isoformat(timespec="minutes"),
                extra_recipients=list(alerts.recipients) if alerts is not None and alerts.recipients else None,
            )

        app.state.jobs = await build_nomaflow(
            settings, app.state.connectors, sio_layer=sio_layer,
            changesets=app.state.changesets_db, on_finished=_on_run_finished, on_missed=_on_run_missed,
            state=lambda: app.state, on_late=_on_run_late,
        )
        # Optional filesystem watcher — when ``[app] hot_reload = true``, edits to the
        # config TOMLs reload the matching subsystem without an explicit Settings →
        # Reload click. Started AFTER nomaflow + everything else is in place so handler
        # imports see the live app.state. No-op task when the setting is off.
        from liberty.web.hot_reload import start_watcher
        app.state.hot_reload_task = await start_watcher(app)

        async def _notify_retention_loop() -> None:
            # [notify] retention_days: read notifications older than that are dropped — once now,
            # then every six hours. Best-effort: a failure is logged and retried next round.
            from liberty.runtime import runtime_lock

            async def _purge() -> None:
                cdays = int(getattr(app.state.settings.changesets, "retention_days", 0) or 0)
                if cdays > 0 and getattr(app.state, "changesets_db", None) is not None:
                    from liberty.retention_center import purge_change_packages
                    res = await purge_change_packages(app.state.changesets_db, cdays)
                    if res["packages"] or res["import_logs"]:
                        _log.info("change packages: %s older than %d days dropped", res, cdays)
                usage = getattr(app.state, "ai_usage", None)
                udays = int(getattr(app.state.settings.ai, "usage_retention_days", 0) or 0)
                if usage is not None and udays > 0:
                    n = await usage.delete_older_than(udays)
                    if n:
                        _log.info("AI usage: %d turn(s) older than %d days dropped", n, udays)
                store = getattr(app.state, "notifications", None)
                days = int(getattr(app.state.settings.notify, "retention_days", 0) or 0)
                if store is not None and days > 0:
                    n = await store.delete_older_than(days)
                    if n:
                        _log.info("notifications: %d read notification(s) older than %d days dropped", n, days)

            while True:
                try:
                    # under the runtime lock: a reload (which closes the old pools) waits for the pass to end
                    async with runtime_lock(app):
                        await _purge()
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    _log.warning("notifications: retention purge failed: %s", exc)
                await asyncio.sleep(6 * 3600)

        app.state.notify_retention_task = asyncio.create_task(_notify_retention_loop())
        from liberty.ai.mcp_server import running as mcp_running
        # What a menu grant gives (a role allows a folder, the server works out what its screens need):
        # the permission check asks this application's configuration, as it is at the time of the check.
        from liberty.auth import implied as _implied
        from liberty.web.menu_access import access_of as _menu_access_of

        def _menu_access():
            return _menu_access_of(app.state)

        _implied.set_source(_menu_access)
        # A role added from the catalogue follows the delivery: the catalogue as the running installation has it
        from liberty.auth import role_templates as _role_templates

        def _role_catalogue():
            return _role_templates.load_cached(app.state.settings.auth.roles_path)

        _role_templates.set_source(_role_catalogue)
        try:
            # the MCP session manager lives as long as the application ([ai] mcp_enabled is read per request)
            async with mcp_running(app):
                yield
        finally:
            if _implied._source is _menu_access:      # another application started since: its source stays
                _implied.set_source(None)
            if _role_templates._source is _role_catalogue:
                _role_templates.set_source(None)
            app.state.notify_retention_task.cancel()
            try:
                await app.state.notify_retention_task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            app.state.hot_reload_task.cancel()
            try:
                await app.state.hot_reload_task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001 — best-effort
                pass
            await shutdown_nomaflow(app.state.jobs, wait=app.state.settings.jobs.shutdown_wait)
            # the notifications still being sent (a job that just ended tells its people) finish before the pools close
            from liberty.notify.events import drain as drain_notifications
            await drain_notifications(timeout=10)
            await sio_layer.stop()
            if app.state.ai is not None:
                await app.state.ai.aclose()
            await app.state.connectors.aclose()
            _uninstall_server_log(getattr(app.state, "log_handler", None))

    # OpenAPI tag metadata — drives the per-section grouping + descriptions ReDoc shows at
    # /redoc. Tags align with the FastAPI router prefixes so every endpoint lands under a
    # named section instead of dumping in "default". Order matters: ReDoc renders sections
    # in the order they appear here, so the operational ones (auth / connectors / screens)
    # surface first and the admin endpoints sit lower.
    #
    # Descriptions are full Markdown — ReDoc renders them as the section intro above each
    # tag's endpoint list. Treat them as the SDK-grade narrative an integrator needs to
    # use the section: auth pattern, common errors, headers, the URL shape, links to
    # related sections. Keep them current — they're load-bearing for /redoc readers who
    # never look at the source.
    openapi_tags = [
        {
            "name": "auth",
            "description": (
                "**Authentication + token issuance.** Liberty issues short-lived JWT access "
                "tokens (default 1 hour) + long-lived refresh tokens (default 14 days). "
                "Every other endpoint that needs a logged-in caller reads the access token "
                "from the ``Authorization: Bearer <token>`` header.\n\n"
                "### Two backends\n"
                "- **TOML** (default) — users in ``config/auth.toml`` (Argon2-hashed). "
                "  Suitable for development + small installs. Bootstrap with "
                "  ``liberty-admin init-db`` (prints the first ``admin`` password).\n"
                "- **DB** — users in the ``ly2_users`` / ``ly2_roles`` tables on the configured "
                "  pool. Pick when you need self-service registration / shared user pool / "
                "  thousands of users.\n\n"
                "### OIDC\n"
                "When ``[oidc] enabled = true`` in app.toml, ``/auth/oidc/login`` redirects to "
                "the configured provider's authorize endpoint; the provider POSTs back to "
                "``/auth/oidc/callback`` which exchanges the code for tokens, upserts the user "
                "in the auth store (provider = ``oidc``), and issues a Liberty access + refresh "
                "pair. Frontend-friendly: set ``[oidc] frontend_redirect`` to redirect the "
                "browser to a SPA route with the tokens in the URL fragment.\n\n"
                "### Common errors\n"
                "- **401 Invalid credentials** — bad username / password.\n"
                "- **401 Invalid token** — access token expired (refresh it) or signature "
                "  invalid (signing key changed; re-login).\n"
                "- **400 Your profile is managed by your identity provider** — OIDC users "
                "  can't change name / email / password here (the provider owns those)."
            ),
        },
        {
            "name": "connectors",
            "description": (
                "**Run SQL queries + call HTTP endpoints.** Both kinds of connector are "
                "configured in ``connectors.toml`` (or shipped via the apps repo); this section "
                "is the runtime surface.\n\n"
                "### URL shape\n"
                "- ``GET /api/sql/<connector>/<query>`` — run a read query.\n"
                "  Query params bind ``:name`` placeholders in the query's SQL: "
                "  ``?USR_APPS_ID=NOMASX1&_limit=100&_sort=USR_ID&_dir=asc``.\n"
                "- ``POST /api/sql/<connector>/<query>`` — run a writable query "
                "  (``writable = true`` in connectors.toml).\n"
                "- ``GET/POST/PUT/DELETE /api/http/<connector>/<endpoint>`` — call an API "
                "  endpoint with the body forwarded verbatim (auth, headers, base URL applied "
                "  by the connector).\n\n"
                "### Reserved query params (SQL)\n"
                "| Param | Meaning |\n"
                "|---|---|\n"
                "| ``_limit`` | Row cap. Falls back to the connector / pool default (1000) when omitted. |\n"
                "| ``_offset`` | Pagination offset. |\n"
                "| ``_sort`` / ``_dir`` | Server-side sort by a result column (``asc`` / ``desc``). |\n"
                "| ``_count`` | Returns just the total row count, not the data. |\n"
                "| ``_stream`` | Server-Sent-Events; each row arrives as a ``data:`` frame. |\n"
                "| ``_filter`` | JSON-encoded filter tree applied server-side. |\n\n"
                "### Permissions\n"
                "- Read query: ``sql:<connector>:<query>`` (or ``*``).\n"
                "- Writable query: ``sql:<connector>:<query>:write`` (or ``*``).\n"
                "- API endpoint: ``api:<connector>:<endpoint>``.\n\n"
                "A user without the permission gets **403 Forbidden** with the missing perm in "
                "the body; the AI assistant's ``list_connectors`` tool returns the same view "
                "the operator sees."
            ),
        },
        {
            "name": "screens",
            "description": (
                "**Screen rendering — the React TableView entry point.** Returns a merged "
                "object combining the screen definition (``screens.toml`` entry), the read "
                "query's result columns + rows, and dictionary metadata resolved for the "
                "request's language (``Accept-Language`` / ``X-Liberty-Lang`` header).\n\n"
                "### Lifecycle\n"
                "1. ``GET /api/screens`` — list every screen the current user can see (the "
                "   app switcher + the workspace menu read from here).\n"
                "2. ``GET /api/screens/<app>`` — narrow to one app's screens.\n"
                "3. ``GET /api/screens/<app>/<screen_id>`` — the full screen object: query "
                "   result, resolved column hints, dialog (form) field list, prompt fields, "
                "   action / row-menu chains. The frontend stays on this single GET as long "
                "   as the screen is open; subsequent loads of the screen's own data hit "
                "   ``/api/sql/<connector>/<query>`` directly.\n\n"
                "### Permission gating\n"
                "The user must hold ``sql:<connector>:<query>`` (or ``*``) where ``query`` is "
                "the screen's ``read_query``. Without it the screen is hidden from "
                "``GET /api/screens`` AND ``GET /api/screens/<app>/<screen_id>`` returns 403."
            ),
        },
        {
            "name": "menus",
            "description": (
                "**App switcher + per-app menu trees.** Each app's menu lives in "
                "``[menus.<app>]`` in menus.toml — a flat list of menu items linked by "
                "``parent`` ids. The runtime resolves the tree + filters out items the "
                "user can't see (each leaf menu item gates on the permission of its target "
                "query / screen / dashboard).\n\n"
                "### Endpoints\n"
                "- ``GET /api/menus`` — every app menu the user can see, keyed by app name. "
                "  Each entry carries the resolved tree + the connector's ``home_path`` (the "
                "  default landing page for that app) + ``show_in_switcher`` (whether the app "
                "  appears in the workspace selector).\n"
                "- ``GET /api/menus/<app>`` — narrow to a single app's menu.\n\n"
                "### Visibility rules\n"
                "An item is **hidden** when:\n"
                "1. Its target query / screen / dashboard isn't loadable.\n"
                "2. The user lacks the corresponding permission.\n"
                "3. The item carries explicit ``roles = [...]`` and the user isn't in any of them.\n\n"
                "Folders (no ``type``) are auto-hidden when every child is hidden."
            ),
        },
        {
            "name": "charts",
            "description": (
                "**Saved chart specs.** Operators save chart configurations from the TableView's "
                "Chart toggle (the floppy icon). Saved charts can be referenced from screens "
                "(``Screen.chart_id``) and dashboard widgets (chart-ref widget mode).\n\n"
                "### Endpoint\n"
                "- ``GET /api/charts/<scope>/<id>`` — one chart's metadata: connector, query, "
                "  spec (axes / series / colours / aggregation).\n\n"
                "Charts are scoped under their owning connector — ``[charts.<connector>.<id>]`` — "
                "and inherit the connector's permission gate. A user who can't read the chart's "
                "underlying query can't load the chart either."
            ),
        },
        {
            "name": "dashboards",
            "description": (
                "**Dashboards — widget grids with shared filters.** Each dashboard is a list "
                "of widgets (chart / kpi / table) plus optional dashboard-level filters whose "
                "picked value re-fetches every applicable widget with the bind applied.\n\n"
                "### URL\n"
                "``/dashboard/<id>`` in the SPA resolves to ``GET /api/dashboards/<id>`` which "
                "returns the dashboard's widget list. Each widget then issues its own "
                "``/api/sql/<connector>/<query>`` to populate.\n\n"
                "### Widget kinds\n"
                "- **chart** — chart-ref (id of a saved chart) OR inline (connector + query + spec)\n"
                "- **kpi** — connector + query + aggregation column (sum / avg / count / min / max)\n"
                "- **table** — connector + query + optional column subset"
            ),
        },
        {
            "name": "license",
            "description": (
                "**License status.** Liberty's open framework is free; licensed connectors "
                "(apps repos like ``nomasx1`` / ``nomajde``) require a valid RS256 JWT license "
                "key set via ``LIBERTY_LICENSE_KEY``. Without a key those connectors aren't "
                "loaded (the framework runs in **restricted** mode).\n\n"
                "### Endpoint\n"
                "- ``GET /api/license`` — public (no auth). Returns ``{mode, customer, plan, "
                "  apps, expires_at, error}``. ``mode`` is one of:\n"
                "  - ``full`` — key is valid, licensed connectors are loaded.\n"
                "  - ``restricted`` — no key OR key is invalid (``error`` carries the reason: "
                "    expired / signature mismatch / decode error).\n\n"
                "Public on purpose — license info isn't secret + the SPA needs to know "
                "which licensed connectors to expect before showing the sign-in page."
            ),
        },
        {
            "name": "theme",
            "description": (
                "**Per-deployment branding.** Colours, primary font, app name. Loaded from "
                "``config/theme.toml`` and resolved on every ``GET /api/theme`` so the Sign-In "
                "page renders branded **before** the user logs in.\n\n"
                "### Endpoint\n"
                "- ``GET /api/theme`` — public (no auth). Returns the resolved CSS custom "
                "  properties + the app name. The SPA applies them at boot.\n\n"
                "Edit the theme in **Liberty Next → Administer → Theme** (the structured editor). Changes are "
                "live for every new request — no reload needed."
            ),
        },
        {
            "name": "ai",
            "description": (
                "**Anthropic-backed chat assistant.** Streaming chat over Anthropic's Messages "
                "API with a tool-use loop. The assistant can:\n\n"
                "1. **List connectors** + their queries / endpoints (``list_connectors``).\n"
                "2. **Run** read-only SQL queries (``sql_query``) or call API endpoints "
                "   (``api_call`` — opt-in, ``[ai] api_tool = true``).\n"
                "3. **Scaffold** new config (``[ai] scaffold_tools = true``): introspect a "
                "   table, propose CRUD queries, propose dictionary entries, propose screens, "
                "   propose menu items. The tools return **proposals** that the chat UI surfaces "
                "   as Apply cards — they never write directly.\n\n"
                "### Endpoints\n"
                "- ``GET /ai/tools`` — debug surface listing the tools currently exposed. "
                "  Includes the model + whether the assistant is available (key wired in).\n"
                "- ``POST /ai/chat`` — Server-Sent-Events stream. Body: standard Messages-API "
                "  shape (``{messages: [{role, content}, ...]}``). Each ``data:`` frame is one "
                "  ``ChatEvent``:\n\n"
                "  | Type | Meaning |\n"
                "  |---|---|\n"
                "  | ``token`` | One streamed text delta from the assistant. |\n"
                "  | ``thinking`` | Adaptive-thinking delta (only when ``thinking = true``). |\n"
                "  | ``tool_call`` | Assistant is about to call ``name(input)`` — UI shows a pending row. |\n"
                "  | ``tool_result`` | Tool returned ``ok / summary`` — UI flips the row icon. |\n"
                "  | ``proposal`` | Scaffold tool returned a Proposal envelope ready for Apply. |\n"
                "  | ``error`` | Anthropic / tool error — terminates the stream. |\n"
                "  | ``done`` | Stream finished cleanly — ``stop_reason`` + ``usage`` totals. |"
            ),
        },
        {
            "name": "nomaflow",
            "description": (
                "**Nomaflow — config-driven ETL + scheduler.** Jobs are defined in "
                "``jobs.toml`` (each ``[[jobs]]`` block: id + cron schedule + step list). Steps "
                "run in order; results from each step are available to later steps via the "
                "chain context. Step kinds: ``sql_copy`` / ``sql_query`` / ``python`` / "
                "``ldap_sync`` / ``http`` / ``call_job``.\n\n"
                "### Endpoints\n"
                "- ``GET /admin/jobs`` — job catalogue with last-run + next-fire annotations.\n"
                "- ``POST /admin/jobs/<id>/run`` — fire a single job manually (with optional "
                "  per-fire overrides via the Run-with-parameters modal).\n"
                "- ``GET /admin/jobs/runs`` — per-run history (the ``nomaflow_job_runs`` table).\n"
                "- ``GET /admin/jobs/runs/<run_id>`` — one run's detail (per-step rows + log).\n"
                "- ``POST /admin/jobs/runs/<run_id>/cancel`` — request cancellation.\n\n"
                "### Operational surface\n"
                "The catalogue, schedule, retention policy and per-job presets all edit through "
                "the **/nomaflow** tab in the SPA (a dedicated workspace under Settings)."
            ),
        },
        {
            "name": "meta",
            "description": (
                "**Liveness + runtime info.** Public — used by Docker `HEALTHCHECK`, load "
                "balancers, and operators checking install state at a glance. `/health` is the "
                "fast probe (returns immediately); `/info` includes connector / screen / pool "
                "counts + AI assistant status + license mode."
            ),
        },
        {
            "name": "admin",
            "description": (
                "**Operator-only — superuser permission required.** Everything in this section "
                "needs the caller to be a superuser. Surfaces the structured-config CRUD, "
                "deployment packaging, cross-file rename, dependency walks, AI assistant "
                "proposal apply, and runtime reload.\n\n"
                "### Major flows\n"
                "- **Config CRUD** — ``GET /admin/config/<kind>/parsed`` + "
                "  ``PUT /admin/config/<kind>/parsed`` for every TOML section "
                "  (pools / connectors / dictionary / menus / screens / charts / dashboards / "
                "  theme / jobs / app). Validated against the matching Pydantic model on write.\n"
                "- **Find usages** — ``POST /admin/find-usages`` walks the live registries for "
                "  every reference to a named entity. Drives the per-editor 'Find usages' button.\n"
                "- **Dependencies** — ``POST /admin/find-dependencies`` computes the transitive "
                "  closure of a seed (screen / dashboard / chart / menu item). "
                "  ``POST /admin/build-package`` serializes the closure into a ZIP for "
                "  cross-install deployment. ``POST /admin/import-package`` applies it with a "
                "  ``merge`` / ``overwrite`` / ``replace_all`` strategy — ``overwrite`` "
                "  respects per-entity ``override = true`` flags so customer customisations "
                "  survive vendor upgrades.\n"
                "- **Clone with deps** — ``POST /admin/clone-with-deps`` duplicates a screen / "
                "  chart / dashboard and optionally the queries it references, rewriting refs "
                "  on the cloned entity to point at the new query names.\n"
                "- **Delete with deps** — ``POST /admin/delete-with-deps`` (+ ``/preview``) "
                "  removes a screen / chart / dashboard and optionally the queries it "
                "  exclusively owns (the planner preserves any query referenced from elsewhere).\n"
                "- **AI assistant proposals** — ``POST /admin/config/apply-proposal`` applies a "
                "  Proposal returned by a scaffold tool through the same parsed-config write "
                "  paths the structured editors use.\n"
                "- **Rename** — ``POST /admin/config/rename`` performs cross-file id renames "
                "  (connector / query / table / lookup / sequence / dictionary entry / screen "
                "  app), rewriting every reference in screens.toml / dictionary.toml / etc.\n"
                "- **Reload** — ``POST /admin/reload`` rebuilds the live registries from disk "
                "  (connectors / menus / screens / charts / dashboards / dictionary), swaps "
                "  them into ``app.state``, disposes the old ones. Hot-reload (``[app] "
                "  hot_reload = true``) watches files + reloads automatically on changes.\n\n"
                "### Auth\n"
                "Every endpoint here requires ``Authorization: Bearer <token>`` + the caller's "
                "``is_superuser`` flag. Non-superusers get 403."
            ),
        },
    ]
    app = FastAPI(
        title="Liberty Next",
        version=__version__,
        lifespan=lifespan,
        description=(
            "**Connector-driven low-code framework.** Configure SQL queries + HTTP endpoints in "
            "TOML, the framework derives schemas at query time, serves a React admin UI on the "
            "same port, surfaces an Anthropic tool-use assistant for natural-language access, and "
            "wraps everything in a structured-config builder + dependency-aware deployment "
            "packager (`Liberty Next → Deploy → Package`). See the README for install and the Liberty Apps "
            "repo for the customer-facing nomasx1 / nomajde / nomaflow packages."
        ),
        contact={"name": "Liberty Next", "url": "https://github.com/fblettner/liberty-next"},
        license_info={"name": "Open framework (licensed connectors sold separately)"},
        openapi_tags=openapi_tags,
        docs_url="/docs",      # Swagger UI — interactive
        redoc_url="/redoc",    # ReDoc — print-friendly + better description rendering
    )
    from liberty.observability import RequestIdMiddleware
    from liberty.web.protected_guard import ProtectedConfigMiddleware

    # A write under /admin by who is not a superuser is checked once done: Liberty's own pools and the secrets'
    # servers left as they were, else everything put back and a 403 (liberty.web.protected_guard).
    app.add_middleware(ProtectedConfigMiddleware)
    # Outermost: every response carries X-Request-ID (the caller's, or a fresh one) and every log
    # line emitted while handling the request carries the same id.
    app.add_middleware(RequestIdMiddleware)
    if settings.app.base_path:
        # Behind a proxy serving the app under a sub-path: the URLs the server builds (url_for —
        # the OIDC callback, the docs' openapi.json) carry the prefix, and a proxy that keeps the
        # prefix reaches the same routes. (FastAPI's own ``root_path`` argument is deprecated in
        # favour of the server's; this sets it in the scope whichever way uvicorn is started.)
        app.add_middleware(RootPathMiddleware, root_path=settings.app.base_path)
    # Finish wiring the Socket.IO layer now that the FastAPI app exists. This
    # runs at create_app time (before the lifespan), so `LibertySio.__init__`
    # registers the event handlers on a real ``AsyncServer`` that's about to be
    # mounted onto the ASGI wrapper below. ``self.app.state`` reads inside the
    # dashboard / log handlers happen lazily (only when a client subscribes), so
    # missing state at construction time is fine — the lifespan populates it
    # before any client can actually connect.
    LibertySio.__init__(sio_layer, app, token_service)

    if settings.oidc.enabled:
        # Authlib's Starlette client stashes the OAuth state/nonce in the session.
        session_secret = (
            settings.oidc.session_secret or settings.auth.jwt_secret or secrets.token_urlsafe(32)
        )
        app.add_middleware(
            SessionMiddleware, secret_key=session_secret, same_site="lax", https_only=False
        )

    install_save_errors(app)

    @app.exception_handler(ConnectorError)
    async def _connector_error_handler(_request: Request, exc: ConnectorError) -> JSONResponse:
        # Safety net for connector problems that aren't caught per-route (e.g. an
        # unconfigured DB pool surfacing on /auth/login) — a clean 503, not a stack trace.
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    app.include_router(auth_router)
    app.include_router(oauth_router)
    app.include_router(connectors_router)
    app.include_router(menus_router)
    app.include_router(screens_router)
    app.include_router(export_router)
    app.include_router(charts_router)
    app.include_router(actions_router)
    app.include_router(dashboards_router)
    app.include_router(explorer_router)
    app.include_router(license_router)
    app.include_router(theme_router)
    app.include_router(locales_router)
    app.include_router(manifest_router)
    app.include_router(ai_router)
    app.include_router(admin_router)
    app.include_router(access_router)
    app.include_router(dictgen_router)
    app.include_router(jobs_router)
    app.include_router(user_jobs_router)
    app.include_router(plugins_router)
    app.include_router(app_pages_router)
    app.include_router(cutover_router)
    app.include_router(reports_router)
    app.include_router(changesets_router)
    app.include_router(views_router)
    app.include_router(notifications_router)
    app.include_router(logs_router)
    app.include_router(retention_router)
    app.include_router(ai_usage_router)
    # The MCP endpoint — the assistant's tools for an external client; always routed, switched
    # per request by ``[ai] mcp_enabled`` (liberty.ai.mcp_server). Before the page's mount at "/".
    from liberty.ai.mcp_server import install as install_mcp
    install_mcp(app)
    app.include_router(promotion_router)
    app.include_router(developer_router)

    @app.get("/health", tags=["meta"], summary="Liveness probe")
    async def health() -> dict[str, str]:
        """Process is up. Deliberately touches nothing else — an orchestrator must not
        restart the container because a database is down; that's what ``/ready`` is for."""
        return {"status": "ok", "version": __version__}

    @app.get(
        "/ready", tags=["meta"], summary="Readiness probe",
        responses={503: {"description": "The framework pool is configured but unreachable."}},
    )
    async def ready() -> JSONResponse:
        """Process is up **and** the framework pool answers ``SELECT 1`` (5 s budget). 503
        otherwise, so a load balancer / Kubernetes readiness gate stops routing to an
        instance whose database is gone. An install with no ``default`` pool (API-only,
        TOML auth) reports ready without a probe."""
        import asyncio

        from sqlalchemy import text

        connectors: ConnectorRegistry = app.state.connectors
        pool = "default" if "default" in connectors.pools.names() else None
        if pool is None:
            return JSONResponse({"status": "ok", "version": __version__, "pool": None})
        try:
            async with asyncio.timeout(5):
                async with connectors.pools.engine(pool).connect() as conn:
                    await conn.execute(text("SELECT 1"))
        except Exception as exc:  # noqa: BLE001 — any failure means "not ready"
            return JSONResponse(
                {"status": "unavailable", "version": __version__, "pool": pool, "error": type(exc).__name__},
                status_code=503,
            )
        return JSONResponse({"status": "ok", "version": __version__, "pool": pool})

    @app.get("/info", tags=["meta"], summary="Runtime info")
    async def info(principal: OptionalPrincipal = None) -> dict[str, object]:
        """Runtime summary. Unauthenticated callers (the Docker healthcheck, a browser before
        login) get counts and feature flags only; an authenticated caller also gets the
        connector / pool **names**, the auth store location and the AI model — the bits that
        are reconnaissance material on an internet-facing install."""
        s: Settings = app.state.settings
        connectors: ConnectorRegistry = app.state.connectors
        ai = app.state.ai
        detailed = principal is not None
        return {
            "name": s.app.name,
            "version": __version__,
            "connectors_loaded": len(connectors),
            "pools_loaded": len(connectors.pools.names()),
            **({"connectors": connectors.names(), "pools": connectors.pools.names()} if detailed else {}),
            "dictionary": {
                "entries": len(connectors.dictionary.entries),
                "default_language": s.app.default_language,
            },
            "menus": {"apps": list(app.state.menus.menus)},
            "screens": {
                "apps": list(app.state.screens.screens),
                "total": sum(len(scr) for scr in app.state.screens.screens.values()),
            },
            "charts": {"total": sum(len(by_id) for by_id in app.state.charts.charts.values())},
            "dashboards": {"total": sum(len(by_id) for by_id in app.state.dashboards.dashboards.values())},
            "explorer": {"apps": list(app.state.explorer.explorer), "models": len(app.state.explorer.items())},
            "auth": {
                "backend": s.auth.backend,
                **(({"pool": s.auth.pool} if s.auth.backend == "db" else {"toml": str(s.auth.toml_path)})
                   if detailed else {}),
                "oidc_enabled": app.state.oidc is not None,
                # the sign-in page offers "Forgot password?" only when a reset mail can be sent
                "password_reset": bool(s.notify.smtp_host),
            },
            "ai": {
                "enabled": ai is not None,
                "available": ai.available if ai is not None else False,
                **({"model": ai.settings.model if ai is not None else None} if detailed else {}),
            },
            "crypto": {"configured": bool(s.crypto.master_key)},
            "license": {"mode": app.state.license.mode},
            "frontend": getattr(app.state, "frontend_dir", None),
        }

    # Serve the built frontend last, so API routes always win.
    app.state.frontend_dir = None
    if settings.app.static_dir:
        dist = Path(settings.app.static_dir)
        if not (dist / "index.html").is_file():
            # a pip / pipx install has no frontend/dist beside it: the interface built into the package
            # (liberty/static, put there by the release workflow) — the one of this very version
            bundled = bundled_static()
            if (bundled / "index.html").is_file():
                dist = bundled
        if (dist / "index.html").is_file():
            app.state.frontend_dir = str(dist)
            app.mount("/", SPAStaticFiles(directory=dist, html=True, base_path=settings.app.base_path), name="spa")

    # ── Socket.IO ASGI wrapping ─────────────────────────────────────────────
    # Wrap the FastAPI app with python-socketio's ASGI shim — every request whose
    # path starts with ``/socket.io/`` routes to the SIO engine; everything else
    # falls through to FastAPI. The lifespan + dependency-injection machinery
    # *stays on the FastAPI app*; the wrapper is transparent to those.
    #
    # We expose the wrapped app on ``app.asgi_app`` (a regular attribute) so
    # uvicorn's ``liberty.main:asgi_app`` entry point picks it up. Tests that
    # already call ``create_app(...)`` and use the returned FastAPI app keep
    # working unchanged — they hit the FastAPI surface directly (no SIO).
    from liberty.sio import make_asgi_app
    app.asgi_app = make_asgi_app(sio_layer.sio, app)   # type: ignore[attr-defined]
    if settings.app.base_path:
        # Outermost too, so a prefix the proxy kept is gone before the Socket.IO wrapper looks.
        app.asgi_app = RootPathMiddleware(app.asgi_app, settings.app.base_path)   # type: ignore[attr-defined]

    return app


app = create_app()
# ``asgi_app`` is the wrapped Socket.IO + FastAPI composition. uvicorn / start.sh
# point at this so the ``/socket.io/*`` path routes through python-socketio's
# Engine.IO server, and everything else falls through to FastAPI.
asgi_app = app.asgi_app   # type: ignore[attr-defined]


def _setup_app_logging(level: str, fmt: str = "text") -> None:
    """Give the ``liberty`` logger tree its own stdout handler.

    uvicorn's logging config only wires up the ``uvicorn`` loggers — it never
    adds a handler to the root logger. So application logs (``liberty.*``,
    including ``liberty.jobs.*``) propagate to a handler-less root and Python's
    last-resort handler drops everything below WARNING. Result: a running job's
    ``_log.info`` progress lines are invisible.

    The *logger* is pinned at INFO so INFO records always reach the attached
    handlers — the nomaflow run-log capture (:mod:`liberty.jobs.runlog`) depends
    on that. The *stdout handler* carries the operator's configured ``log_level``,
    so a deployment that sets ``log_level = "warning"`` still gets a quiet
    console while the run-log buffer keeps capturing INFO. ``propagate = False``
    avoids a double emit via root."""
    from liberty.observability import RequestIdFilter, make_formatter

    lg = logging.getLogger("liberty")
    if lg.level == logging.NOTSET or lg.level > logging.INFO:
        lg.setLevel(logging.INFO)
    lg.propagate = False
    # Skip if a stdout handler is already attached (the run-log capture handler
    # is a plain logging.Handler, not a StreamHandler, so it doesn't count).
    if any(isinstance(h, logging.StreamHandler) for h in lg.handlers):
        return
    handler = logging.StreamHandler()
    handler.setLevel(level.upper())
    handler.addFilter(RequestIdFilter())
    handler.setFormatter(make_formatter(fmt))
    lg.addHandler(handler)


def run() -> None:
    """Serve Liberty Next (uvicorn): the host, port and log level of app.toml's ``[app]`` —
    ``LIBERTY_APP_CONFIG`` names the file (default ``config/app.toml``). No arguments."""
    import uvicorn

    settings = load_settings()
    _setup_app_logging(settings.app.log_level, settings.app.log_format)
    uvicorn.run(
        "liberty.main:asgi_app",
        host=settings.app.host,
        port=settings.app.port,
        log_level=settings.app.log_level,
    )
