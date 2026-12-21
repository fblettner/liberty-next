"""Application settings — loaded from ``config/app.toml`` (Pydantic-validated).

``${ENV_VAR}`` references anywhere in the file are expanded against the
environment at load time (an unset var becomes the empty string) so secrets —
the JWT signing key, the OIDC client secret — are referenced, never inlined.
"""

from __future__ import annotations

import logging
import os
import re
import tomllib
from pathlib import Path
from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

DEFAULT_APP_CONFIG = Path("config/app.toml")


def resolve_app_config_path() -> Path:
    """Where the master settings file (``app.toml``) actually lives.

    ``LIBERTY_APP_CONFIG`` (env) wins — useful for a gitignored ``config/app-dev.toml``
    in dev so encrypted license/api-key values don't get committed. Falls back to the
    historical default ``config/app.toml``. Used by both :func:`load_settings` and the
    Liberty Next → Administer → App editor so reads + writes always target the same file."""
    override = os.environ.get("LIBERTY_APP_CONFIG", "").strip()
    if override:
        return Path(override)
    return DEFAULT_APP_CONFIG


def _default_config_path(name: str) -> Path:
    """Default location for a per-section TOML (``connectors`` / ``screens`` / etc.).

    When ``LIBERTY_APPS_DIR`` is set in the environment, every default per-section path
    resolves to ``${LIBERTY_APPS_DIR}/<name>.toml`` — the convention for the **liberty-apps**
    private repo where customer-specific configuration lives separately from the framework
    (see ``../liberty-apps/README.md``). Unset → falls back to ``./config/<name>.toml``,
    the historical layout where everything sat under the framework checkout's ``config/``.

    An explicit ``config_path`` set in ``app.toml`` still wins over both — it's a Pydantic
    field default, so any value the operator provides overrides the factory.

    Note: ``auth.toml`` is **not** routed through here. It carries Argon2 password hashes
    and stays per-installation under the framework's own ``config/`` regardless of the
    apps dir (gitignored in both repos)."""
    apps = os.environ.get("LIBERTY_APPS_DIR", "").strip()
    if apps:
        return Path(apps) / f"{name}.toml"
    return Path(f"config/{name}.toml")


def _default_jobs_path() -> Path:
    """Default location for ``jobs.toml`` — special-cased from :func:`_default_config_path`
    because nomaflow lives under ``plugins/`` in the apps repo, not at the top of ``config/``.

    ``LIBERTY_APPS_DIR`` is set by convention to the ``config/`` subdir of the apps
    repo (see the apps repo's ``README.md`` + ``docs/DEPLOYMENT.md``), so
    ``plugins/`` is a *sibling* of that directory — we resolve to ``<apps_dir>/../
    plugins/nomaflow/jobs.toml``. If the operator points ``LIBERTY_APPS_DIR``
    elsewhere (e.g. at the repo root itself), set ``[jobs] config_path`` explicitly.

    Falls back to ``./config/jobs.toml`` when the env var is unset (dev / API-only).
    See the apps repo's ``docs/NOMAFLOW.md``."""
    apps = os.environ.get("LIBERTY_APPS_DIR", "").strip()
    if apps:
        return Path(apps).parent / "plugins" / "nomaflow" / "jobs.toml"
    return Path("config/jobs.toml")

# ${NAME}  or  ${NAME:-default}  (shell semantics: the default is used when NAME is
# unset *or* empty). The default may contain anything except '}'.
_log = logging.getLogger(__name__)

_ENV_REF = re.compile(r"\$\{(\w+)(?::-([^}]*))?\}")


def _env_or_file(src: Mapping[str, str], name: str) -> str | None:
    """``NAME`` from *src*; else the content of the file ``NAME_FILE`` points at (Docker / Swarm /
    Kubernetes secrets are mounted as files). Trailing newlines are stripped; an unreadable file
    counts as unset (logged once)."""
    v = src.get(name)
    if v:
        return v
    path = src.get(f"{name}_FILE")
    if not path:
        return None
    try:
        return Path(path).read_text(encoding="utf-8").rstrip("\r\n")
    except OSError as exc:
        _log.warning("%s_FILE=%s is not readable (%s) — treated as unset", name, path, exc)
        return None


def substitute_env(value: Any, *, env: dict[str, str] | None = None) -> Any:
    """Recursively replace ``${NAME}`` / ``${NAME:-default}`` references with env values — or
    with the content of the file ``NAME_FILE`` names, when ``NAME`` itself is unset."""
    src = os.environ if env is None else env

    def _repl(m: re.Match[str]) -> str:
        v = _env_or_file(src, m.group(1))
        if v:
            return v
        return m.group(2) if m.group(2) is not None else ""

    if isinstance(value, str):
        return _ENV_REF.sub(_repl, value)
    if isinstance(value, dict):
        return {k: substitute_env(v, env=env) for k, v in value.items()}
    if isinstance(value, list):
        return [substitute_env(v, env=env) for v in value]
    return value


def _as_text(value: Any) -> str | None:
    """A scalar as the text a ``${VAR}`` reference resolves to (booleans the TOML way)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (str, int, float)):
        return str(value)
    return None


def keep_env_refs(new: Any, raw: Any, *, env: dict[str, str] | None = None) -> Any:
    """*new* (an editor's value, read back with the ``${VAR}`` references resolved) with every
    value still equal to what *raw* (the same entry on disk) resolves to put back as *raw* — so
    a save doesn't flatten ``${POSTGRES_HOST:-pg}`` into the host it pointed at. A value the
    user changed is written as given. Recurses into tables; arrays are kept whole or not."""
    if isinstance(new, dict) and isinstance(raw, dict):
        return {k: keep_env_refs(v, raw[k], env=env) if k in raw else v for k, v in new.items()}
    if isinstance(new, list) and isinstance(raw, list):
        return raw if substitute_env(raw, env=env) == new else new
    if isinstance(raw, str) and _ENV_REF.search(raw):
        resolved = substitute_env(raw, env=env)
        if resolved == new or (_as_text(new) is not None and resolved == _as_text(new)):
            return raw
    return new


class AppSettings(BaseModel):
    name: str = "Liberty Next"
    # What this installation is — "production", "test", "dev"… Shown nowhere but in the licence
    # usage report (liberty.licensing.usage), where the licence tool tells production from the rest.
    environment: str = ""
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "info"
    # "text" (human-readable line, UTC timestamp, request id) or "json" (one object per line for a
    # log shipper). Every line carries the X-Request-ID of the request it was logged in.
    log_format: Literal["text", "json"] = "text"
    # The server log on disk (liberty.logfile): a size-rotated JSON-lines file the Server log page
    # searches. None = <config dir>/.logs/liberty.log; "" = no file.
    log_file: str | None = None
    log_file_max_mb: int = Field(default=10, ge=1, le=1024)
    # The largest file one upload to an application's function may hold (POST /api/plugins/upload), in MB.
    upload_max_mb: int = Field(default=1024, ge=1, le=102400)
    log_file_backups: int = Field(default=5, ge=0, le=100)
    # Levels per logger, applied at startup and changeable from the page: {"liberty.jobs" = "DEBUG"}.
    log_levels: dict[str, str] = Field(default_factory=dict)
    # Built frontend (Vite `dist/`) served as static; empty or missing dir → not mounted.
    static_dir: str = "frontend/dist"
    # The URL prefix the app is served under behind a reverse proxy that strips it (``/liberty``
    # for https://host/liberty/); blank = the site root. Written into index.html's <base href>
    # (the SPA resolves its assets, API calls, socket and routes against it) and used as the
    # app's root_path (the URLs the server builds, e.g. the OIDC callback). Restart to apply.
    base_path: str = ""
    # Named addresses of the systems this install links to — ``JDE_WEB = "https://jde:8080/jde"``.
    # An ``open_url`` action / a ``url`` menu item writes ``#URL.JDE_WEB#/…`` instead of the address,
    # so the shipped screens carry no customer address; each install sets its own here (App editor).
    external_urls: dict[str, str] = Field(default_factory=dict)
    # The address users reach this server at (``https://liberty.example.com`` — with the base path
    # when there is one): what a password-reset mail links to, and what the OAuth sign-in of the MCP
    # endpoint publishes its addresses on. Blank = the browser's origin / the request's address.
    public_url: str = ""

    @field_validator("external_urls")
    @classmethod
    def _check_external_urls(cls, v: dict[str, str]) -> dict[str, str]:
        import re
        for name, url in v.items():
            if not re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
                raise ValueError(f"external_urls: {name!r} — a name in upper case (letters, digits, _)")
            if not str(url).strip().lower().startswith(("http://", "https://")):
                raise ValueError(f"external_urls: {name} must be an http(s) address")
        return {k: str(u).strip().rstrip("/") for k, u in v.items()}

    @field_validator("base_path")
    @classmethod
    def _norm_base_path(cls, v: str) -> str:
        v = (v or "").strip().strip("/")
        return f"/{v}" if v else ""
    # When true, the server watches the config TOML files (menus / screens / dictionary /
    # charts / dashboards / jobs / the [connectors.*] half of connectors.toml) and reloads
    # the matching subsystem on change. Off by default — operators get the explicit
    # POST /admin/reload by default. Flip on in app.toml ``[app] hot_reload = true`` when
    # actively editing config from disk (vim / scp / git pull) and you want changes live
    # without clicking Reload. ``[pools.*]`` changes are intentionally NOT auto-reloaded —
    # swapping a live SQL engine mid-query is too risky; use the Pools page's manual reload
    # for those. See liberty.web.hot_reload for the per-file dispatch.
    hot_reload: bool = False
    # Fallback language for dictionary translations when a request doesn't supply Accept-Language.
    # Each dictionary entry's ``l`` map carries per-language overrides; when none match, the base
    # ``label`` is used. App-wide setting (one value covers every connector).
    default_language: str = "en"
    # The installation's own languages and words (liberty.locales): one ``<code>.toml`` per language in this folder,
    # shaped like the interface's texts — a language the product does not ship, or a few texts said the
    # installation's way. Next to the other config files (``${LIBERTY_APPS_DIR}/locales`` when that is set).
    locales_dir: Path = Field(default_factory=lambda: _default_config_path("theme").parent / "locales")
    # Use python-oracledb THICK mode (the bundled Instant Client / OCI) for every Oracle pool,
    # instead of the default thin driver. Required for Oracle Native Network Encryption (NNE) +
    # data-integrity checksumming, which thin mode can't do (fails with DPY-3001). This is an
    # APP-WIDE flag, not per-pool: ``init_oracle_client()`` is process-global, so thick vs thin is
    # an all-or-nothing choice for the whole process — every Oracle pool runs thick when this is on
    # (a sync engine driven from a thread pool). Postgres / other pools are unaffected either way.
    # Needs the Instant Client on the box — ``LIBERTY_ORACLE_CLIENT_LIB`` (set in the Docker image).
    oracle_thick: bool = False
    # UI defaults the SPA reads from GET /api/theme (public). A dashboard's own ``period.default``
    # wins over ``default_period``; a pick lasts while the dashboard tab is open. ``default_page_size`` is the grid's initial page size (the SELECT row cap stays on
    # the pool / connector / screen). ``dashboard_cache_seconds``: a widget's result is reused for
    # that long when the dashboard is reopened; Refresh bypasses it; 0 disables the cache.
    default_period: str = "thisMonth"
    default_page_size: int = 50
    dashboard_cache_seconds: int = 60
    # The workspace tabs: several open at once (``tabs_multi``; off = one page at a time, opening
    # another replaces it), closed when the operator switches application, and how many at most
    # (the oldest closes when the limit is reached).
    tabs_multi: bool = True
    tabs_close_on_app_switch: bool = False
    tabs_max: int = Field(default=5, ge=1, le=50)
    # How a row-menu / toolbar ``navigate`` action opens its target when the action does not say
    # (``inline`` blank): a new tab (default), or a panel inside the current tab with a breadcrumb.
    drill_inline: bool = False


class ConnectorSettings(BaseModel):
    # Path resolves through ``_default_config_path`` so ``LIBERTY_APPS_DIR`` (when set)
    # redirects the default to ``${LIBERTY_APPS_DIR}/connectors.toml``; explicit
    # ``config_path`` in app.toml still wins. Same convention for every section below.
    config_path: Path = Field(default_factory=lambda: _default_config_path("connectors"))
    # Shared field dictionary (labels/types referenced by query column hints). Empty → use
    # `dictionary.toml` next to `config_path`. A missing file is fine (no shared entries).
    dictionary_path: Path | None = None
    # A local file whose ``[pools.*]`` replace the same-named pools of ``config_path`` (a pool it
    # doesn't name still comes from there); the Pools editor then saves to it. For a development
    # machine whose connectors.toml is the apps repo's: its own hosts and passwords stay out of
    # the shared file. None = the pools live in connectors.toml.
    pools_path: Path | None = None


class MenuSettings(BaseModel):
    """App navigation menus (the v2 form of v1's ``ly_menus``)."""

    # `[menus.<app>]` per app; a missing file is fine (no menus → the UI falls back to
    # the flat connector list).
    config_path: Path = Field(default_factory=lambda: _default_config_path("menus"))


class ScreenSettings(BaseModel):
    """Screen definitions per app (the v2 collapse of v1's ``ly_tables`` + dialog stack —
    see :mod:`liberty.screens`)."""

    # `[screens.<app>.<id>]` per screen; a missing file is fine (no screens → only the raw
    # connector/queries flow is available in the UI).
    config_path: Path = Field(default_factory=lambda: _default_config_path("screens"))


class ChartSettings(BaseModel):
    """Saved chart definitions — Phase 8 slice 2 (see :mod:`liberty.charts`). Per-session
    chart specs from the TableView's chart toggle persist client-side in localStorage; this
    file holds the ones an operator has saved for sharing."""

    # `[charts.<id>]` per chart; a missing file is fine (no shared charts → the runtime still
    # works via localStorage specs).
    config_path: Path = Field(default_factory=lambda: _default_config_path("charts"))


class ActionSettings(BaseModel):
    """Shared actions — reusable named action chains (see :mod:`liberty.actions`). ``[actions.<id>]``
    per action; a missing file is fine (no shared actions → screens just use inline chains)."""

    config_path: Path = Field(default_factory=lambda: _default_config_path("actions"))


class InterfacesSettings(BaseModel):
    """The interfaces — a source read, transformed, written to a target (:mod:`liberty.etl.interfaces`):
    ``[interfaces.<id>]``, edited in Liberty Next → Build → Interfaces, run there or by a nomaflow job. A missing file
    is fine (none)."""

    config_path: Path = Field(default_factory=lambda: _default_config_path("interfaces"))


class ExplorerSettings(BaseModel):
    """The Data Explorer models (see :mod:`liberty.explorer`). ``[explorer.<app>]`` per app; a
    missing file is fine (no explorer)."""

    config_path: Path = Field(default_factory=lambda: _default_config_path("explorer"))


class DashboardSettings(BaseModel):
    """Dashboard layouts — Phase 8 slice 3 (see :mod:`liberty.dashboards`). A dashboard is a
    grid of widgets (chart, kpi, …) surfaced through the menu system like any other screen."""

    config_path: Path = Field(default_factory=lambda: _default_config_path("dashboards"))


class ThemeSettings(BaseModel):
    """Per-deployment branding — the operator's colours + app name (see :mod:`liberty.theme`).
    A missing file is fine (the built-in Liberty default)."""

    config_path: Path = Field(default_factory=lambda: _default_config_path("theme"))


class AuthSettings(BaseModel):
    """Internal-user auth: where users/roles live (a TOML file or the DB), JWT signing."""

    # "toml" → users/roles in `toml_path` (no DB needed to start — the default); "db" → the ly2_*
    # tables on `pool` (created by `liberty-admin init-db`; for big user bases).
    backend: Literal["toml", "db"] = "toml"
    toml_path: Path = Path("config/auth.toml")  # used when backend == "toml"
    # The predefined roles the applications ship (liberty.auth.role_templates) — next to the other
    # config files; offered under Access → Roles, never a user's role by themselves.
    roles_path: Path = Field(default_factory=lambda: _default_config_path("roles"))
    pool: str = "default"  # used when backend == "db" — which connector pool the ly2_* tables live on
    jwt_secret: str = ""  # ${LIBERTY_JWT_SECRET}; empty → ephemeral key generated at startup
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "liberty-next"
    access_token_ttl: int = 3600  # seconds
    refresh_token_ttl: int = 1_209_600  # seconds (14 days)
    # Refresh-token rotation: a refresh token already exchanged may be presented again for
    # this many seconds (two browser tabs racing the same stored token); after that it's
    # refused. 0 = strict single use.
    refresh_reuse_grace: int = 60
    # Login throttle: after `login_max_failures` failed logins for a username inside
    # `login_window_seconds` (or 5× that for one client address — password spraying),
    # POST /auth/login answers 429 + Retry-After. 0 failures = throttle off.
    login_max_failures: int = 10
    login_window_seconds: int = 300
    # Personal tokens for another system calling /api (permission `token:api`): the longest one
    # may be asked for, in days.
    api_token_max_days: int = Field(default=366, ge=1)


class OIDCSettings(BaseModel):
    """OpenID Connect — any OIDC-compliant provider via its discovery URL (Keycloak, OneLogin,
    Auth0, Okta, Azure AD, Google, …; no broker/Keycloak-in-front needed). Disabled unless
    ``enabled`` + a ``discovery_url``."""

    enabled: bool = False
    # the provider's .well-known/openid-configuration URL — e.g. OneLogin:
    # https://<subdomain>.onelogin.com/oidc/2/.well-known/openid-configuration
    discovery_url: str = ""
    client_id: str = ""
    client_secret: str = ""  # ${OIDC_CLIENT_SECRET}
    scopes: str = "openid email profile"
    username_claim: str = "preferred_username"
    email_claim: str = "email"
    name_claim: str = "name"
    # ``{attribute: claim}`` — user attributes a role's data scope reads (``#USER.company#``),
    # refreshed from the ID token at every login; a mapped claim that is absent removes the attribute.
    attribute_claims: dict[str, str] = Field(default_factory=dict)
    # -- accounts and roles from the identity provider (liberty.auth.oidc_roles) --
    auto_create: bool = Field(default=True, description=(
        "Create the Liberty account at a person's first sign-in (username from username_claim, name and e-mail from "
        "their claims, no local password), within allowed_domains. A person who already has an account is linked to "
        "it — the same username, else the same verified e-mail —, never given a second one. Off: only a person with "
        "an account signs in."))
    default_roles: list[str] = Field(default_factory=list, description=(
        "Liberty roles given to an account created at its first sign-in (kept like roles given by hand). Without "
        "them and without roles from the provider, a created account has no role: it can sign in but sees nothing "
        "until a role is given in Access."))
    allowed_domains: list[str] = Field(default_factory=list, description=(
        "E-mail domains an account may be created for (corp.com, exact match; empty = any). A person whose e-mail "
        "is in none of them, absent, or marked unverified by the provider is refused. Existing accounts are not limited."))
    roles_claim: str = Field(default="", description=(
        "The claim carrying the person's groups or roles (groups, roles; a nested one as a dotted path: "
        "realm_access.roles). A list, or a string separated by spaces or commas. Empty: roles are managed in Liberty only."))
    role_map: dict[str, list[str]] = Field(default_factory=dict, description=(
        "Provider value → Liberty roles it gives (an Entra ID group id, a Keycloak role…). Roles are defined in "
        "Liberty: a role it names that does not exist is ignored and logged."))
    match_role_names: bool = Field(default=False, description=(
        "A provider value equal to the id of a Liberty role gives that role without a role_map entry."))
    redirect_url: str = ""  # override the auto-derived /auth/oidc/callback URL (proxies)
    # If set, /auth/oidc/callback redirects here with the JWTs in the URL fragment
    # (#access_token=…&refresh_token=…) — for SPAs. Empty → the callback returns JSON.
    frontend_redirect: str = ""
    # Cookie session used by the OAuth state/nonce dance; falls back to jwt_secret.
    session_secret: str = ""

    @field_validator("role_map", mode="before")
    @classmethod
    def _one_role_or_many(cls, value: Any) -> Any:
        """``"Admins" = "admin"`` is read as ``["admin"]``; blank names and blank values are dropped."""
        if not isinstance(value, Mapping):
            return value
        out: dict[str, list[str]] = {}
        for key, roles in value.items():
            names = [roles] if isinstance(roles, str) else list(roles or [])
            names = [str(n).strip() for n in names if str(n).strip()]
            if str(key).strip() and names:
                out[str(key).strip()] = names
        return out

    @field_validator("allowed_domains", "default_roles", mode="before")
    @classmethod
    def _clean_names(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            return value
        return [str(v).strip() for v in value if str(v).strip()]


class AISettings(BaseModel):
    """Anthropic-backed assistant: model, tool exposure, server-side web_fetch."""

    enabled: bool = True
    api_key: str = ""  # ${ANTHROPIC_API_KEY}; empty → chat endpoint reports it unconfigured
    model: str = "claude-opus-5-5"
    max_tokens: int = 8192
    # safety cap on tool-use round trips: 15 since 7.0.81 (8 before) — a procedure that writes several
    # records through its screens takes more rounds than a question; past it, one closing answer
    max_iterations: int = 15
    system_prompt: str = ""  # empty → built-in default (see liberty.ai.assistant)
    thinking: bool = False  # enable adaptive thinking
    effort: str = ""  # "" | low | medium | high | xhigh | max — only sent when set
    request_timeout: float = 120.0
    # Tool exposure
    connector_tools: bool = True  # list_connectors + sql_query (read-only queries only)
    api_tool: bool = False  # api_call — off by default (API endpoints may have side effects)
    # The most rows one sql_query call returns: the assistant's own cap, not the pool's ``max_rows``
    # (sized for the grid, which streams). More rows exist → the result says ``truncated``.
    sql_max_rows: int = Field(default=200, ge=1, le=10_000)
    # Tier 1 scaffolding tools — introspect_table + scaffold_crud_queries / dict_entries /
    # screen / menu_item. Each *write-capable* tool returns a Proposal envelope rather than
    # mutating files; the chat UI surfaces it as an Apply card that POSTs to
    # /admin/config/apply-proposal. Default OFF — operators opt in deliberately.
    scaffold_tools: bool = False
    # Operations tools — jobs_status / server_log / integrity_checks (liberty.ai.ops_tools).
    # Off by default: the log tail can carry what the server logged; enable for an install
    # whose chat users are administrators.
    ops_tools: bool = False
    # Write tools — screen_form / screen_write (liberty.ai.write_tools): the assistant adds, changes
    # or deletes a record through its screen, for a user who holds `ai:write` and the screen's own
    # permissions. In the chat the user applies a card; over MCP the client asks. Off by default.
    write_tools: bool = False
    # Sensitive data — the columns whose dictionary item (or screen column) is flagged `sensitive`
    # are left out of what the assistant is given: rows read, a record's values, the page context,
    # the Explorer's row headings. Chat and MCP alike. Off by default; the installation flags its
    # own items (none is shipped). It does not cover what a user types or attaches, an unflagged
    # free-text column, nor what an API endpoint or an application's own tool returns.
    hide_sensitive: bool = False
    # The audit and usage record (ly2_ai_call: who, model, tokens, tools — never the question, the
    # answer or a row): turns older than this many days are dropped; 0 keeps them all.
    usage_retention_days: int = Field(default=90, ge=0)
    # The MCP endpoint (/mcp): the same tools, for an external client (Claude) acting as a user
    # through a personal access token — pasted, or obtained by the OAuth sign-in (liberty.auth.oauth).
    # Off by default; needs the `mcp` extra.
    mcp_enabled: bool = False
    # Changes over MCP — a tool that saves something (a record through its screen, an action, a
    # saved analysis) is offered to an external client only with this. Off by default: in the
    # Liberty chat the user applies a card; over MCP the only gate is the client's own approval,
    # which its user can set to "always allow". The tools themselves still need their own switches.
    mcp_changes: bool = False
    # the longest life of a personal access token, and how long an OAuth consent lasts
    mcp_token_max_days: int = Field(default=366, ge=1)
    # Files attached to a question (liberty.ai.attachments): an image, a PDF, a spreadsheet or a text
    # file the assistant READS — the most megabytes of one upload; 0 = no attachment at all.
    attachment_max_mb: int = Field(default=10, ge=0, le=30)
    app_tools: bool = True  # the tools the applications ship in ai.toml ([ai.<app>.tools.<id>] — a plugin function each)
    explorer_tools: bool = True  # explorer_models / explorer_fields / explorer_query — aggregates on the Data Explorer models
    allowed_connectors: list[str] = Field(default_factory=list)  # empty → all
    # Server-side web_fetch (Anthropic-hosted); disabled unless domains are listed
    web_fetch_domains: list[str] = Field(default_factory=list)
    web_fetch_max_uses: int = 5
    # The chat's model picker: the models a user may choose besides ``model`` (empty → no
    # picker, ``model`` only). ``POST /ai/chat`` refuses any other id.
    allowed_models: list[str] = Field(default_factory=list)
    # Starter questions shown on an empty conversation, keyed by ``*`` (everywhere), an app
    # (``nomajde``) or an app's screen (``nomajde/f0092``); the most specific key that matches
    # the page the user is on wins.
    starters: dict[str, list[str]] = Field(default_factory=dict)
    # ai.toml — the assistant material the APPS ship (starters per app / screen, playbooks
    # next), bundled and merged like the other per-app files; ``starters`` above are the
    # operator's and win over it. See liberty.ai.appconfig.
    config_path: Path = Field(default_factory=lambda: _default_config_path("ai"))


class CryptoSettings(BaseModel):
    """Field-level encryption — must match v1's ``MASTER_KEY`` so v1-encrypted DB values
    (e.g. ``SETTINGS_APPLICATIONS.password``, ``ly_api_conn.conn_password``) round-trip."""

    # ${LIBERTY_MASTER_KEY} — the value in v1's secrets.json; provide it via the env var,
    # never hard-code it. Empty → crypto ops fail loudly.
    master_key: str = ""


class LicenseSettings(BaseModel):
    """The license key that unlocks ``licensed = true`` connectors (an RS256 JWT — see
    :mod:`liberty.licensing`). Empty → restricted (the open framework; licensed connectors
    aren't loaded). Supply it via the env var, not hard-coded."""

    key: str = ""   # ${LIBERTY_LICENSE_KEY}
    # More keys, read with `key` as one licence (liberty.licensing.verify_licenses): one per application sold apart,
    # each with its own end date — a key that expires switches off only the applications it covers. Each ENC:.
    keys: list[str] = []
    # Where a licensed installation sends its daily usage report (environment, version, enabled
    # accounts — liberty.licensing.usage; the nomaflow job liberty-usage-report). Blank = nothing sent.
    usage_url: str = "https://nomalms.nomana-it.fr/api/usage"
    # Check the certificate of that address. The report trusts the server's own certificates (the
    # operating system's store, as pip does), so a network that re-signs HTTPS with the company's
    # authority works once that authority is in the server's store. Off = the certificate is not
    # checked: the last resort where the authority cannot be added (the licence key is in the report).
    usage_verify_tls: bool = True

    def all_keys(self) -> list[str]:
        """Every key configured, ``key`` first, blanks and repeats left out."""
        out: list[str] = []
        for k in [self.key, *self.keys]:
            k = str(k or "").strip()
            if k and k not in out:
                out.append(k)
        return out


class PackageSource(BaseModel):
    """Where application packages are found (Liberty → Overview → *From the package sources*; liberty.app_sources):
    a GitHub repository holding packages (``<app>-<version>.zip``) and/or application folders (``<app>/manifest.toml``:
    a workspace, as ``liberty-app kit`` lays it out) under *path*.

    - ``github``: *repository* (``owner/name``) read with *token* (a read-only token; empty for a public repository);
    - ``nomalms``: the repositories the licence keys give access to — each key is sent to the licence tool (*url*;
      empty: the one of ``[license] usage_url``), which answers with a one-hour read-only token for its product's
      repository; nothing is stored. *through* ``nomalms``: for a server that cannot reach GitHub, every read goes
      through the licence tool (its ``/github/…``) — with this server's NomaLMS token (*token*, ``nlms_…``; empty:
      the password of the pool ``nomalms``, where nomahub's enrolment stores it), else the licence keys."""

    name: str
    kind: Literal["github", "nomalms"] = "github"
    repository: str = ""      # owner/name (github; nomalms: the tool says it)
    branch: str = ""          # empty: the repository's default branch
    path: str = ""            # the folder holding the packages (nomalms: "apps" when empty)
    token: str = ""           # github: its token; nomalms through nomalms: the server's nlms_ token — ENC: at rest
    url: str = ""             # nomalms: the licence tool's address
    # nomalms: everything through NomaLMS (the default: only the licence tool need be reachable, as for the usage
    # report), or read from GitHub directly (a token per licence key from the tool, then github.com)
    through: Literal["github", "nomalms"] = "nomalms"


class PackagesSettings(BaseModel):
    """``[packages]``: the package sources this installation takes applications from (Settings → App)."""

    sources: list[PackageSource] = Field(default_factory=lambda: [PackageSource(name="nomana", kind="nomalms", through="nomalms")])


class ReportsBrandingSettings(BaseModel):
    """Install-wide PDF cover / header / footer defaults applied to every
    report rendered through :func:`liberty.reports.render.render_content`.

    Plugin-supplied ``pdf_options`` on the :class:`~liberty.reports.ReportContent`
    return value still override these per-report (so a report can pick its
    own ``subtitle`` or ``primary_color`` if it wants). The operator-curated
    branding here just fills the gaps — typically: company name as ``author``,
    customer brand color, a neutral eyebrow like "Rapport d'audit".

    Edited via Liberty Next → Build → Report templates (frontend ``ReportsBuilder``); persisted in
    ``[reports.branding]`` inside ``app.toml`` (see
    :func:`liberty.web.admin.put_reports_branding`)."""

    author: str = ""
    primary_color: str = "#0b3a82"
    primary_color_light: str = "#2563eb"
    cover_eyebrow: str = "Rapport"
    cover_ref: str = "Document confidentiel"
    footer_left: str = "Confidentiel"


class ReportsSettings(BaseModel):
    """Reports framework settings — install-wide defaults applied to every
    report rendered through :func:`liberty.reports.render.render_content`.

    * ``branding`` (Phase 3b) — PDF cover / header / footer defaults edited
      via Liberty Next → Administer → App → PDF branding.
    * ``templates_config_path`` (Phase 4a) — where ``reports.toml`` lives.
      Resolves through :func:`_default_config_path` so ``LIBERTY_APPS_DIR``
      (when set) redirects the default to ``${LIBERTY_APPS_DIR}/reports.toml``
      — operator-authored custom reports live alongside the other per-app
      configs (menus / screens / dashboards / …).
    """

    branding: ReportsBrandingSettings = Field(default_factory=ReportsBrandingSettings)
    templates_config_path: Path = Field(
        default_factory=lambda: _default_config_path("reports"),
        description=(
            "Path to reports.toml, which carries operator-authored custom "
            "reports (one [reports.<id>] table per report). A missing file "
            "is fine — no custom reports are loaded."
        ),
    )


class JobsSettings(BaseModel):
    """nomaflow — config-driven ETL + scheduler (see the apps repo's ``docs/NOMAFLOW.md``).

    ``config_path`` resolves through :func:`_default_jobs_path` so
    ``LIBERTY_APPS_DIR`` (when set) redirects the default to
    ``${LIBERTY_APPS_DIR}/plugins/nomaflow/jobs.toml`` — nomaflow is an *app*, so
    its catalogue lives in the apps repo under ``plugins/`` (not at the
    config-root level like connectors/screens/etc). ``pool`` defaults to
    ``"default"`` so the ``nomaflow_*`` tables land on the same pool the auth
    tables use; override only when an operator wants them on a separate DB."""

    config_path: Path = Field(default_factory=_default_jobs_path)
    pool: str = "default"
    # Master toggle. False → the registry still loads (so /admin views work) but the
    # scheduler + runner won't start at app boot. Useful for one-off maintenance windows.
    enabled: bool = True
    # Per-run log ring-buffer cap (lines beyond it drop, oldest first) shown in the UI
    # run log. Default 5000; raise it for jobs that legitimately emit tens of thousands
    # of lines (e.g. a per-table ETL over thousands of tables) so the run's head isn't lost.
    run_log_max_lines: int = 5000
    # When the server stops (an upgrade, a restart): how long, in seconds, the jobs still running are given to
    # finish before they are cancelled — recorded CANCELED, "stopped: server shutdown". 0 = cancelled at once.
    # Docker gives the container `stop_grace_period` (the compose files: LIBERTY_STOP_GRACE, 45 s) before it kills
    # it: keep it above this wait.
    shutdown_wait: int = Field(30, ge=0, le=3600)
    # The file work area (uploads for a run, file_load rejects reports). Default: next to the
    # config, ``<config dir>/.nomaflow/files`` — a mounted volume on Docker.
    files_dir: Path | None = None
    max_upload_mb: int = Field(200, ge=1)


class PostApplyStep(BaseModel):
    """A reusable run-ONCE step (a library entry, keyed by ``id``) that a change-tracked screen can
    reference via ``Screen.post_apply``. When a package is exported, the union of the step-ids of the
    screens that CONTRIBUTED to it is resolved here and appended to the bundle — so a UDC change and a
    security change on the same connector pull in different post-apply steps (the security screen's
    remerge, not both). Executed once on the target after every change op applies. Mirrors the
    apply-op shape so it reuses the apply engine's replay paths."""

    id: str = Field(description="Unique id, referenced by ``Screen.post_apply``.")
    type: Literal["call_plugin", "call_api", "run_query"] = Field(
        default="call_plugin", description="How to run: a server plugin, an API endpoint, or a SQL query.",
    )
    connector: str | None = Field(
        default=None, description="Target connector for call_api / run_query. Blank → the package's connector.",
    )
    target: str = Field(description="The callable (``module:function``), endpoint name, or query name to run.")
    params: dict[str, Any] = Field(default_factory=dict, description="Static params passed to the call.")
    label: str | None = Field(default=None, description="Display label in the apply report.")


class NotifySettings(BaseModel):
    """Notifications (``liberty.notify``): the inbox table's pool and the SMTP account the email
    channel sends from. ``smtp_password`` may be ``ENC:…`` (encrypted with the master key, like the
    other secrets). ``smtp_host`` empty → the email channel reports "not configured" and the
    portal / action channels still work."""

    enabled: bool = True
    pool: str = "default"
    # The rules — ``[notifications.<id>]`` (liberty.notify.rules); next to the other config files.
    config_path: Path = Field(default_factory=lambda: _default_config_path("notifications"))
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_tls: bool = True      # STARTTLS after connecting (port 587)
    smtp_ssl: bool = False     # implicit TLS from the first byte (port 465)
    smtp_timeout: int = 20
    # Read notifications older than this are swept by the retention job (0 = keep forever).
    retention_days: int = 90


class ChangeSetsSettings(BaseModel):
    """Change packages — capture tracked writes into reviewable, promotable change-sets (see
    ``project_nomajde_change_packages``). ``pool`` defaults to ``"default"`` so the ``ly_change_*``
    *control* tables land on the same pool as auth / nomaflow; point it at the framework Postgres
    (e.g. ``nomasx1``) when the default pool is a connector you don't want control tables on.
    ``enabled`` off → no capture (the screens' ``change_tracked`` flags become no-ops).
    ``post_apply`` runs once on the target after a bundle of the matching ``application`` applies."""

    pool: str = "default"
    enabled: bool = True
    post_apply: list[PostApplyStep] = Field(default_factory=list)
    # Retention (Monitoring → Retention): exported / promoted packages and the import logs older
    # than this many days are deleted; 0 = keep them all (the default — they are audit evidence).
    retention_days: int = Field(default=0, ge=0, le=36500)


class PromotionTarget(BaseModel):
    """Another Liberty instance this one promotes to (C11): its root URL (with its ``base_path``
    when it has one) and the local account the source signs in with — a superuser there. The
    password is stored ``ENC:`` (encrypted with this instance's master key) or as ``${VAR}``."""

    label: str = ""
    url: str
    username: str = ""
    password: str = ""
    verify_ssl: bool = True
    timeout_seconds: int = Field(default=120, ge=5, le=3600)


class PromotionSettings(BaseModel):
    """``[promotion.targets.<name>]`` — the instances "Promote to…" offers (Package, Changes)."""

    targets: dict[str, PromotionTarget] = Field(default_factory=dict)


class Settings(BaseModel):
    app: AppSettings = Field(default_factory=AppSettings)
    connectors: ConnectorSettings = Field(default_factory=ConnectorSettings)
    menus: MenuSettings = Field(default_factory=MenuSettings)
    screens: ScreenSettings = Field(default_factory=ScreenSettings)
    charts: ChartSettings = Field(default_factory=ChartSettings)
    actions: ActionSettings = Field(default_factory=ActionSettings)
    dashboards: DashboardSettings = Field(default_factory=DashboardSettings)
    explorer: ExplorerSettings = Field(default_factory=ExplorerSettings)
    interfaces: InterfacesSettings = Field(default_factory=InterfacesSettings)
    theme: ThemeSettings = Field(default_factory=ThemeSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    oidc: OIDCSettings = Field(default_factory=OIDCSettings)
    ai: AISettings = Field(default_factory=AISettings)
    crypto: CryptoSettings = Field(default_factory=CryptoSettings)
    license: LicenseSettings = Field(default_factory=LicenseSettings)
    packages: PackagesSettings = Field(default_factory=PackagesSettings)
    jobs: JobsSettings = Field(default_factory=JobsSettings)
    reports: ReportsSettings = Field(default_factory=ReportsSettings)
    changesets: ChangeSetsSettings = Field(default_factory=ChangeSetsSettings)
    notify: NotifySettings = Field(default_factory=NotifySettings)
    promotion: PromotionSettings = Field(default_factory=PromotionSettings)


def load_settings(
    path: Path | str | None = None, *, env: dict[str, str] | None = None
) -> Settings:
    """Load ``app.toml``. ``path=None`` → :func:`resolve_app_config_path`
    (``LIBERTY_APP_CONFIG`` env override, else ``config/app.toml``)."""
    p = Path(path) if path is not None else resolve_app_config_path()
    data: dict[str, Any] = {}
    if p.exists():
        with p.open("rb") as f:
            data = tomllib.load(f)
    return Settings.model_validate(from_environment(substitute_env(data, env=env), env=env))


# What the environment gives when app.toml leaves it out (or empty): an install without an
# app.toml — pip / pipx, the secrets in an EnvironmentFile — runs on its environment alone.
# A value written in app.toml (a ${VAR}, an ENC: from the UI) wins.
ENV_FALLBACKS: tuple[tuple[str, str, str], ...] = (
    ("auth", "jwt_secret", "LIBERTY_JWT_SECRET"),
    ("auth", "backend", "LIBERTY_AUTH_BACKEND"),
    ("crypto", "master_key", "LIBERTY_MASTER_KEY"),
    ("license", "key", "LIBERTY_LICENSE_KEY"),
    ("ai", "api_key", "ANTHROPIC_API_KEY"),
)


def from_environment(data: dict[str, Any], *, env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """*data* (app.toml, ``${…}`` resolved) with each :data:`ENV_FALLBACKS` key app.toml does not
    set taken from the environment (or the file ``NAME_FILE`` names)."""
    src = os.environ if env is None else env
    out = dict(data)
    for section, key, name in ENV_FALLBACKS:
        table = out.get(section)
        if table is not None and not isinstance(table, dict):
            continue
        if table and str(table.get(key) or "").strip():
            continue
        value = _env_or_file(src, name)
        if value:
            out[section] = {**(table or {}), key: value}
    return out
