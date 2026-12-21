# Liberty Next — Claude Code context

Auto-loaded by Claude Code. This file is a **map**: what the project is, the rules, where
things live, how to run and ship it. It points at the code instead of narrating it. The
phase-by-phase build story (Phases 0–8, every Phase 6 slice, the design rationale) is frozen
in `docs/history/CLAUDE-2026-05-phases.md`; per-version changes are in `liberty/RELEASE.md`
(EN) / `RELEASE.fr.md`. Working documents (plan, ledgers, procedures) live in the
private repo: `../liberty-apps/docs/work/` (synced across the dev laptops; never in this public repo).

## What this is

**Liberty Next** (v2) is a connector-driven low-code framework: TOML configuration drives
discovery (connectors, screens, menus, dashboards, jobs), nothing is stored as metadata
tables. It replaced the v1 Liberty framework (`../liberty-framework/`, ~50 `ly_*` metadata
tables, now **retired**). Three applications run on it in production, from the private repo
`../liberty-apps`: **nomasx1** (JD Edwards security / SoD / licence auditing, Postgres),
**nomajde** (JDE administration, Oracle) and **nomaflow** (the ETL + scheduler jobs). The
connector pattern comes from `../../JavaProjects/nomaubl` (a Java e-invoicing app whose
React UI is the model for this frontend — see `../liberty-apps/docs/work/shared-components.md`).

Published as the PyPI package `liberty-next` and the image `ghcr.io/fblettner/liberty-next`;
docs at https://docs.nomana-it.fr/liberty/ (a separate Docusaurus repo).

## Hard rules

- **Never touch `../liberty-framework/` source** (v1). It is retired, kept for reference.
- **No `ly_*` metadata tables.** Form / column schema is discovered at query time from
  `cursor.description`; connector, screen, menu, dashboard, job definitions live in TOML.
- **Anthropic, not OpenAI.** The AI assistant uses the `anthropic` SDK. Default model
  `claude-opus-5-5` unless the user names another; consult the `claude-api` skill before
  changing `liberty/ai/`.
- **Match the surrounding code's style.** Type hints everywhere (`from __future__ import
  annotations`). Tests for new modules: pytest on the backend, Vitest for the frontend's pure
  modules (`*.test.ts` next to the module). `ruff check` and `npm run lint` must stay at zero
  errors (CI enforces both; `.pre-commit-config.yaml` mirrors them).
- **Work step by step and never commit before the operator has reviewed the diff.** Finish
  one step, run the tests, leave the tree uncommitted, report, wait. "Commit" means a **local**
  commit on `develop`; push only when the operator says "push" (every push runs CI — push once
  a plan phase is done, not per step). Verify a claim against the current code and `git log` (and measure, for
  anything about performance) before proposing a change — a stale comment is not evidence.
- **TOML round-trips: never `tomlkit.parse` a big nested config file.** tomlkit is O(n²) on
  deeply nested tables — measured on a real install: `screens.toml` (558 KB) **67 s**,
  `dictionary.toml` (119 KB) **83 s**, vs ~100 ms / 21 ms through `tomllib` + `tomli_w`. The
  cliff is about nesting, not size (`connectors.toml`, 146 KB, parses in 0.66 s). The split,
  already applied everywhere: **screens / dictionary / menus / charts / dashboards / actions /
  theme** go through `tomllib` + `tomli_w` (comments dropped — the builders own those files);
  **connectors.toml, app.toml, jobs.toml, reports** stay on `tomlkit` (small, hand-edited,
  comments kept). Single source of truth: `_BIG_LABELS` + `_load_doc` / `_dump_doc` in
  `liberty/web/rename.py` (used by `move.py`); every `put_*_parsed` / clone / delete helper in
  `liberty/web/admin/` follows it (`builders.py` for the parsed GET / PUT). Don't "fix" config-save speed with threads or caches: a
  save is ~100 ms, only tomlkit was ever slow and it's routed around.
- **Frontend theme discipline.** Styled components take every colour / size / radius /
  shadow from `frontend/src/theme.ts` (CSS vars set in `index.css`, dark + `.theme-light`);
  no hard-coded hex / rgba. Every dropdown is the shared `SearchSelect`, never a native
  `<select>`. Pages stay small: helpers under `pages/<X>/`, reusable bits in `common/`,
  plain logic in `services/` / shapes in `types/` (no React there).

## Stack

Python 3.12 · FastAPI · SQLAlchemy 2.0 async · asyncpg (Postgres) + oracledb (Oracle thin;
thick-mode option for NNE / LOB-over-dblink) · Pydantic 2 · PyJWT (HS256) · authlib (OIDC,
any provider) · argon2-cffi · python-socketio · APScheduler · tomlkit / tomli-w · openpyxl ·
Anthropic SDK. Optional extras: `reports` (WeasyPrint, needs Pango), `ldap` (ldap3),
`alembic` (+ psycopg2), `mcp` (the official `mcp` package: the /mcp endpoint) — `liberty-next[all]` for every feature (the image, the dev venv and
CI install `[all]`). Frontend: React 19 + Vite + TypeScript + @emotion/styled +
react-i18next (EN/FR) + @tanstack/react-table + react-virtual + recharts + Monaco (bundled,
lazy) + socket.io-client; built `frontend/dist/` is served by the backend.

## Repository map

One line per module here; the domains marked `→ skill …` have their full map in that skill (`.claude/skills/`).

```
liberty/                  the framework (≈44k lines, 85 test files, 1280+ tests)
  main.py                 create_app(): lifespan builds everything onto app.state, mounts the
                          routers, /health (liveness) /ready (pool ping) /info, serves the SPA
  runtime.py              load_registry() + rebuild_runtime(app, sections=…): THE reload path
                          (lifespan, POST /admin/reload, hot reload, license rotation) — one
                          lock, rebinds every pool holder, disposes the old registry last
  config.py               Settings (app.toml): one *Settings class per section, see below
  crypto.py / crypto_cli  AES-256-GCM "ENC:" field encryption, byte-compatible with v1
  licensing/              RS256 licence keys (several, one per application sold apart: `verify_licenses`), `offered(connectors, app)` (THE
                          question), the daily usage report → skill `liberty-security`
  app_manifest.py         an application's identity card, `plugins/<app>/manifest.toml` (id = its folder, label / l, optional, liberty =
                          the oldest framework it runs on — `liberty-app-add` refuses an older one —, version, author): laid over the vendor's
                          `applications.toml` entry (`applications.read_declaration` / `shipped_declaration`), the catalogue's `liberty` its fallback
  app_package.py          an application as ONE package (zip: manifest + `config/` = only its entities, secrets blanked, the shared actions it
                          calls, its jobs + its folder): `export_application`, `open_package` (zip-safe), `plan_import` (the upgrade rules of
                          config_merge; previous version = `.bundled/apps/<app>/` or the delivery's entities; refuses another app's entities,
                          a module's name, an older framework, a missing `requires`; code needs trust, an older version `allow_older`), `apply_import`, `check_package` (loaders + integrity, only what it
                          brings). The runtime keeps its single files: a package is how an app TRAVELS. CLI `liberty-app` (app_cli.py: new / export /
                          check / import [--force: a developer's checkout] / pack / build); job `liberty-app-import` (superuser); routes
                          `GET /admin/applications/{app}/export`, `POST /admin/applications/packages`; the LIBRARY = every package imported
                          kept in `<config>/../packages` (`library()`, `/admin/applications/library/{file}/check|DELETE`: update, go back);
                          page pages/Settings/Applications/ImportAppModal
  app_sources.py          the PACKAGE SOURCES (`[packages] sources`, Settings → App): GitHub repositories holding packages / app folders,
                          read through GitHub's API with their token, or `nomalms` (the licence keys → the licence tool's
                          `/api/git-credential` → a one-hour token; `through = "nomalms"`: every read through the tool's `/github/…`,
                          the server's `nlms_` token / pool `nomalms`); `listing` / `fetch` (→ the library); routes `/admin/applications/sources`
                          (+ `/{source}/get`); Overview section pages/Settings/Applications/SourceApps.tsx
  app_kit/                `liberty-app kit`: a workspace's CLAUDE.md + generic editions of the skills build-app / evolve-app (shipped in
                          the wheel; keep them in step with .claude/skills when a change is not about Nomana's repositories);
                          `starter/` = a WORKING new application (`__app__` filled in: table + screen + page + function + role),
                          `write_workspace` (kit + README + the starter or an exported app) — `liberty-app new <app> --workspace`,
                          `GET /admin/application-workspace` (Overview → Start in VS Code), `GET /admin/applications/{app}/workspace`
  app_sdk/sdk.d.ts        the page contract's TypeScript types (the object frontend/src/pages/AppPage/sdk.ts hands a page), shipped in the wheel;
                          the apps' builds copy it (liberty-apps scripts/build-pages.sh [--check], `liberty-app build`); drift guard:
                          pages/AppPage/sdkTypes.test.ts + tests/test_app_sdk.py
  theme.py                theme.toml + GET /api/theme (operator branding)
  protected.py            the PROTECTED pools (Liberty's own stores), never reached by who is not a superuser; secrets_guard.py → skill `liberty-security`
  app_catalog.py          an application's catalogue (`plugins/<app>/catalog/catalog.toml` + its pictures): the Overview's
                          Available applications and an application's page (`/liberty/applications/<app>`), figures counted
                          from the delivery; routes in web/admin/applications.py
  cutover/                cutover plans (the go-live of an upgrade or a project): engine.py (pure — the window's timeline and
                          critical path, a run's projection / what may start), templates.py (the applications' `plugins/<app>/cutover/*.toml`,
                          a migration section = objects × steps), store.py (ly2_cutover_plan / _task / _run / _run_task / _event / _resource on the auth
                          pool, per application and environment = the database picked), resources.py (pure — a plan's people: who is told and how, renames inside the tasks), transfer.py (pure — a plan as a file,
                          `liberty-cutover-plan` v1 JSON, to move it to another install: `…/plans/{id}/export`, `…/plans/import`), runbook.py (the plan as
                          an Excel runbook, `…/runbook`; its hidden Lists sheet carries the `liberty-cutover-runbook` v1 marker) + runbook_import.py
                          (pure — the filled runbook read back, changes / problems by code: `…/runbook/preview` / `…/runbook/apply`); routes web/cutover.py (`/api/cutover/{app}`, perm
                          `cutover:<app>` read, `cutover:<app>:change` change — what a menu page entry `/cutover/<app>` gives), page pages/Cutover
  kept.py                 kept answers: what a page's function answered, stored (ly2_kept_answer, per function + parameters + data scope) so the
                          page opens at once — `kept: use | refresh` on POST /api/plugins/run, `sdk.callKept` (page contract version 7),
                          prepared by the job step `liberty.kept:j_keep` (`every_pool_of = "<connector>"`: one answer per database of that connector)
  framework_enums.py      the widget / enum registries the builders render from
  coercion.py             kwargs coercion shared by python job steps and reports
  diagram.py              a diagram laid out ONCE on the server (model: tiers / hosts, cards with a state and `declared`, links with their
                          evidence; `lay_out` → coordinates) and painted twice: `render_svg` for a PDF (one line, no foreignObject), and in
                          a page by `frontend/src/common/Diagram.tsx` (`sdk.Diagram`, page contract version 5; helpers in services/diagram.ts)
  cli.py / admin_cli.py / migrate_cli.py / license_cli.py   the console scripts (below)
  connectors/             config / db (PoolRegistry) / sql / api / api_rows / registry / dictionary / introspect / thick / directory / server → skill `liberty-connectors`
  auth/                   implied (menu grants) / role templates / scope (row-level) / authstore / tokens / principal / oidc / oauth / routes → skill `liberty-security`
  screens/save.py         a screen's row saved on the server: the twin of the browser's saveScreenRow.ts + the form's field rules,
                          every statement through web/connectors._run_sql, then the save hooks (the assistant's screen_write)
  screens/actions.py      a screen's actions run on the server: the twin of the browser's actionRunner.ts (chain / if / loop / binds /
                          built-ins), each step through the code behind its route (_run_sql, call_http, run_plugin_callable)
  screens/app_hooks.py    what an APPLICATION gives a screen at run time: `view_from` (the grid's default view as the app is set
                          up → `app_view`, frontend services/appView.ts) and `rights_from` (the user's rights there: an action's
                          `right`, `add_right` / `edit_right` / `delete_right` hidden when not granted — superusers too; kept 1 min
                          per user + pool; `GET /api/screens/{app}/{id}/rights`, `sdk.rights(screen)` page contract version 21)
  screens/config.py       Screen = the business object: columns (ColumnHint), dialog (tabs:
                          form | nested_form | nested_table), actions / row_menu / lifecycle
                          hooks (the Action union incl. chain / if / loop / return), export
  menus/ charts/ dashboards/ actions/   their TOML schemas + loaders
  ai/                     the assistant: loop, tools, write / app tools, MCP, attachments, usage record, evals → skill `liberty-assistant`
  jobs/ (nomaflow)        approval / allowed / schema (schedules) / registry / runner / scheduler / missed / steps / files → skill `liberty-jobs`
  etl/                    streaming copy + snapshot / truncate / audit primitives for the steps → skill `liberty-jobs`
  reports/                registry (plugin + operator Jinja templates), render (markdown → PDF)
  changesets/             change packages: capture writes, lifecycle, compaction, apply bundle
  versioning/             config snapshot history (.versions/) + upgrade journal
  userviews/              DB-backed saved grid / chart views (shared + per user); also the assistant's conversations
                          (kind `chat`) and the user's notes (kind `ai_note`, read by ai/routes.py into each turn)
  presets.py              the Screen Assistant's table presets (config/presets/**.toml): the catalogue loader
                          shared by the assistant endpoint and the explorer (a model may derive from a preset; a
                          preset with `app` + `explorer = true` ships its model by default, built at first use)
  explorer/               the Data Explorer: config / model / engine / calc / store / report / labels / api_source → skill `liberty-explorer`
  apptests/               an application's non-regression tests: runner.py (a suite names an API connector; a case = steps calling its
                          endpoints, each with what is expected — rows where the endpoint says, `first_row` by column name, raw-answer
                          paths; captures between steps; a reference run compared value by value), store.py (suites as
                          `<config>/tests/<suite>.toml`, the last runs in `.results/`, the reference in `.reference/` — files, no table);
                          web/admin/apptests.py = /admin/tests (list, read, save, delete, run, try); the page = pages/Settings/TestsBuilder.tsx
  notify/                 notifications: store.py (ly2_notification inbox, schema_sync), dispatcher.py
                          (Message → portal rows + Socket.IO push / SMTP email / a connector query or
                          endpoint; recipients user: role: email:; channels isolated), rules.py
                          (notifications.toml: screen | job | action triggers, `when` on the row),
                          events.py (fire_screen_event from the write route, fire_job_event from the
                          runner's on_finished hook, fire_action_rule from `send_notification`)
  plugins/invoke.py       module:function resolution for the apps' Python (allow-listed); a function is handed the registry FOLLOWING THE POOL of the
                          moment (`following_pool`: a multi-pool SQL connector bound to `current_pool` — the page's X-Liberty-Pool or the job step's)
  config_merge.py         per-entity additive merge of a shipped config into the live one (the apps
                          installer + Package & Deploy): override / untouched-vs-.bundled snapshot /
                          custom / withdrawn rules, secrets always from the live connectors.toml; a menu takes the
                          shipment's order when nobody moved an entry, else keeps the operator's (`menu_order`); an application the
                          shipment no longer carries is HANDED OVER (`handed_over` / `keep_handed_over`: left as it is, made a package of
                          the installation — library, `.bundled/apps/<app>/`, choice source=package); what a package CARRIED with the
                          shipment brings (`<wheel>/../packages`, `carried_packages`) is never withdrawn, its jobs left to the jobs merge
                          (`package_jobs` → `skip_ids`). Ownership: `package = "<app>"` on a connector / pool / job wins
                          (`applications.application_parts`; the licence still follows `applications`). Upgrades:
                          `jobs/applications.py` `import_application` (an installed app → `upgrade_schema` = migrate, never its install
                          jobs), `upgrade_all` (job liberty-app-upgrade-all, Overview → Upgrade all, requires first)
  schema_sync.py          create_all + forward-add model columns on the framework's own tables
  observability.py        X-Request-ID middleware (ASGI), request-id log filter, JSON formatter
  logfile.py              the server log on disk (rotating JSON lines, repeats collapsed, `[app] log_levels`),
                          installed by the lifespan; searched / exported / levels set by web/logs.py (/admin/logs)
  retention_center.py     every store's retention in one place (policy, where set, size, dry run / purge) for
                          web/retention.py (/admin/retention, Monitoring → Retention)
  migrations/             v1 → v2 migration + `liberty-migrate diff` (kept for reference)
  sio.py                  Socket.IO: record locks (rooms), technical dashboard, log tail
  web/                    the HTTP layer — see the router table
frontend/src/             see the skill `liberty-frontend` (its map)
config/                   app.toml (committed) + *.toml.example templates; the live per-
                          deployment TOMLs are NOT here (see liberty-apps); auth.toml is local
release/                  docker-compose layouts (light / full / swarm / TLS / apps), `liberty`
                          (the one ops command: install|start|stop|status|doctor|ssl|apps|
                          upgrade|backup|restore|logs|migrate — the compose chain is STATE in
                          .env, only `ssl`/`apps` change it) wrapping install / upgrade /
                          backup scripts, Traefik config
docker/                   entrypoint + vendored Oracle Instant Client zips
tests/                    pytest (asyncio auto mode); SQLite fixtures; no live DB needed
```

### HTTP routers (`liberty/main.py` mounts them; all need a JWT except `/health`, `/ready`, `/info`, `/api/theme`, `/auth/login|refresh|oidc/*`)

| Prefix | Module | What |
|---|---|---|
| `/auth` | `auth/routes.py` | login (throttled), refresh (rotating), me, profile, change-password, OIDC |
| `/api` | `web/connectors.py` | `GET/POST /api/sql/{c}/{q}` (+ `?_stream=1` NDJSON, `_limit`, `_chunk_size`, screen-aware), `/api/http/{c}/{e}`, `/api/connectors`, `_schemas` / `_schema` introspection, `_import` |
| `/api` | `web/menus.py`, `web/screens.py`, `web/export.py`, `web/charts.py`, `web/dashboards.py`, `web/actions.py`, `web/license.py`, `web/theme.py` | permission-pruned catalogs: menus, screens (+ dialog / actions resolved), workbook export, charts, dashboards, shared actions, license status, theme |
| `/api/reports` `/api/views` `/api/plugins` | `web/reports.py`, `web/views.py`, `web/plugins.py` | run / download reports, saved views, invoke app callables |
| `/api/pages` | `web/app_pages.py` | the pages the APPS ship: `plugins/<app>/pages/<page>.js` (built by the app), listed and served — perm `page:<app>:<page>`; opened at the route `/app/<app>/<page>` (a menu entry of type `page`), loaded by `frontend/src/pages/AppPage/` which hands the module the contract of `sdk.ts` (React, the shared components, api, theme, `call` = a function of the app) |
| `/api/notifications` `/admin/notify/test` | `web/notifications.py` | my inbox (list, unread count, mark read); a superuser's test send through the dispatcher |
| `/api/cutover` | `web/cutover.py` | an application's cutover plans: templates (`plugins/<app>/cutover`), plans, tasks, runs (live board, status, notes, end), compare, take durations, people — perm `cutover:{app}` / `cutover:{app}:change`; the owner of a freed task notified |
| `/api/explorer` | `web/explorer.py` | the explorer models the caller may use (perm `explorer:{app}:{model}`), `saved` = every saved analysis / dashboard of those models with its model (the page's *Find*: pages/Explorer/FindSavedModal.tsx), `{app}/{model}/model` with the discovered fields (`?refresh=1`), `POST {app}/query` (aggregate: rows / measures / filters bag / period / sort / limit), `POST {app}/detail` (rows, paged, `drill`), `POST {app}/calc/test`, `GET/PUT {app}/saved/{analyses|dashboards}` + `DELETE …/{id}`, `POST {app}/export` (xlsx / pdf) |
| `/ai` | `ai/routes.py` | `POST /ai/chat` (SSE), `GET /ai/tools` — perm `ai:chat` |
| `/mcp` | `ai/mcp_server.py` (an ASGI mount) | the assistant's tools over MCP for an external client — a personal access token (`POST /auth/tokens`, perm `mcp:use`) as `Authorization: Bearer`; 404 unless `[ai] mcp_enabled` |
| `/admin` | `web/admin/` (the config builders' backend: one module per section — `bundles` (reload), `versions`, `builders` (parsed GET / PUT, `_merge_screens`), `assistant`, `modules`, `theme`, `jobs`, `app_settings`, `usages` (find usages / dependencies, packages), `proposals`, `clone`, `delete`, `rename`… — imported in route-registration order by `__init__`, which re-exports every name), `web/dictgen.py` | reload, `GET /admin/config/schema`, `GET/PUT /admin/config/<section>/parsed`, rename / move / clone / delete-with-deps / find-usages / dependencies / integrity, packages (build / import), versions, AI proposal apply, API test, dictionary scan — **superuser**, or a **developer** (`liberty:develop`, dependency `Developer`) for what builds the applications: the route table is `tests/test_developer_access.py` (a new superuser route must be classified there) |
| `/admin/menus/publish` | `web/admin/menu_publish.py` | a saved, SHARED Explorer analysis or dashboard added to a menu (a `page` leaf: `/explorer/<app>/<model>/a|d/<id>`, shown to who holds `explorer:<app>:<model>`) — **superuser** |
| `/admin/studio` | `web/admin/studio.py` | the Studio: `map` (one application as a whole: menu, screens, the data and services each uses, what nothing uses — pages/Settings/StudioHome.tsx draws it, services/studioMap.ts says what is linked; the editors open in place: `ScreensBuilder embedded`, EditQueryModal, ActionDesignerModal), `overview` (counts, integrity, each application's summary — pages/Settings/LibertyOverview.tsx, the Liberty menu's first page); the flows share pages/Settings/flowKit.tsx (canvas, zoom, wrapping rows): ActionFlow (a service), Nomaflow/JobFlow (a job: the flow is the editor, the picked step beside it), the endpoint editor's four stages, and the shared actions as services (ActionsBuilder + StudioModals; the designer's flow view = ActionFlow.tsx, a structured layout, no graph library): `services` (inputs, endpoints served), `run` (a shared action with inputs → what it returns, `screens/actions.run_shared_action`), `expose` (the endpoint that serves it) — **superuser** |
| `/admin/promotion` | `web/promotion.py` + `promotion.py` | promote to another instance: targets (`[promotion.targets.*]`, password ENC:), `push` (config package or approved change package → the target's preview / apply), history (`<config>/.promotion/`) — **superuser** |
| `/admin/access` `/admin/jobs` `/admin/changesets` | `web/access.py`, `web/jobs.py`, `web/changesets.py` | roles / permissions (a role's `delivery`: follows / adds / withdraws; `DELETE` refused while held; `GET check?user=&app=` = what a person can use entry by entry, `web/access_check.py`), nomaflow jobs + runs + presets + `{job}/upload` / `runs/{id}/files/{name}` + `retention` / `missed` policies, change packages |
| `/socket.io` | `sio.py` | JWT on handshake; locks, dashboard, log rooms |

Row-level scope: a role's `scope` rules (dictionary item `dd` or result `column` → values, from a
user attribute or literal, optional `exclude` / `connector`) are resolved at login into the JWT and applied by
`SQLConnector` to every SELECT as a `lib_rls` wrap (and to writes); a `dd` rule reaches every column
carrying the item — hint `dd`, same name, or name minus the connector's `dd_prefix` (JDE: 2, `ABCO`
→ `CO`); the auth dependency publishes it in `liberty.auth.scope.current_scope` so code without
principal plumbing is covered (`liberty.auth.principal.current_principal` likewise: the AI tools check the caller's
permissions through `liberty.ai.tools.may` / `require`, and `AiAssistant.chat(principal=…)` sets both for the stream); jobs are unrestricted. Attributes come from `liberty-admin`, the
Access API or `[oidc] attribute_claims`. Menus (`web/menus.py`): a dashboard entry needs a readable data widget (or `dashboard:<id>` / the menu allow), the
Explorer page a model of the app, and permission-less links never list an application by themselves — the role editor
mirrors it from `GET /admin/access/menu-rules`. Permission strings: `sql:{connector}:{query}`, `api:{connector}:{endpoint}`, `plugin:{ref}`,
`menu:{app}:{id}` / `edit:{app}:{id}` (a menu folder or entry, read / change: the server gives what its screens need — `auth/implied.py`; what the role editor writes),
`ai:chat` (opens the chat only: each tool then needs the `sql:` / `api:` / `explorer:` / `job:` permission of what it touches; ops tools are superuser-only, scaffold tools a developer's), `liberty:develop` (the Liberty Next workspace without Administer — given BY NAME only, `*` does not give it: `Principal.is_developer`, frontend `services/permissions.canDevelop`; a developer's write may not add a `${VAR}` reference, `require_developer`), with colon-segment globs (`sql:nomasx1:*`, `*`); superusers bypass. The permission
is checked **before** the connector lookup (no name enumeration). A mutating query needs both
`writable = true` in TOML and the caller's permission. DB errors: non-superusers get the
driver line + an `error_id`; superusers the full text; the statement and binds are logged
only when the pool's `debug_sql` is on (`web/errors.py::db_error_detail`). `#LOGIN_USER#` is
still resolved in the browser (a convenience, not a security boundary — the scope is).

### Config files ↔ settings ↔ builders

Every file is validated by a Pydantic model, edited by a Settings builder through
`/admin/config/<section>/parsed`, snapshotted by `versioning/` before each write, and
hot-reloadable (`[app] hot_reload = true`, `web/hot_reload.py`) or reloaded via
`POST /admin/reload`. With `LIBERTY_APPS_DIR` set, every `config_path` default resolves to
`${LIBERTY_APPS_DIR}/<file>.toml` (the apps repo); `auth.toml` always stays local.

| File | Settings section | Model | Builder (Settings tab) |
|---|---|---|---|
| `app.toml` | the whole `Settings` | `config.py` | App (+ Reports → Branding) |
| `connectors.toml` | `[connectors]` | `connectors/config.py::ConnectorsFile` (`[pools.*]`, `[connectors.*]` sql \| api) | Pools, Connectors (Tables · Sequences · Lookups; API editor) |
| `dictionary.toml` | (next to connectors) | `connectors/dictionary.py::DictionaryFile` | Dictionary (Entries · Enums · Lookups · Sequences · Framework) |
| `screens.toml` | `[screens]` | `screens/config.py::ScreensFile` | Screens (list + Visual Designer) |
| `menus.toml` | `[menus]` | `menus/config.py::MenusFile` | Menus |
| `charts.toml` / `dashboards.toml` | `[charts]` / `[dashboards]` | `charts/config.py`, `dashboards/config.py` | Charts, Dashboards |
| `actions.toml` | `[actions]` | `actions/config.py` | Actions (shared workflows) |
| `theme.toml` | `[theme]` | `theme.py::ThemeFile` | Theme |
| `reports.toml` | `[reports] templates_config_path` | `reports/schema.py` | Reports |
| `jobs.toml` | `[jobs]` (default `${LIBERTY_APPS_DIR}/../plugins/nomaflow/jobs.toml`) | `jobs/schema.py` | nomaflow → Jobs |
| `explorer.toml` | `[explorer]` | `explorer/config.py::ExplorerFile` (`[explorer.<app>.<model>]`, perm `explorer:<app>:<model>`) | Explorer (models per app: hub, entities, relations, bundled analyses) |
| `ai.toml` | `[ai] config_path` | `ai/appconfig.py::AiFile` (`[ai.<app>] starters`, `[ai.<app>.screens.<id>] starters`, `.playbooks.<id>`, `.tools.<id>`) | AI (what the apps ship; the operator's `[ai] starters` in app.toml win) |
| `notifications.toml` | `[notify] config_path` (+ the inbox pool and SMTP, edited under App) | `notify/rules.py::NotificationsFile` | Notifications |
| `roles.toml` | `[auth] roles_path` | `auth/role_templates.py::RoleTemplatesFile` (`[roles.<id>]`: what the apps ship) | Access → Roles → *Add a predefined role* (read-only catalogue; the customer's roles live in the auth store) |
| `auth.toml` | `[auth] backend = "toml"` | `auth/authstore.py::AuthFile` | Access |

Secrets: `${ENV_VAR}` / `${VAR:-default}` substitution in every TOML; `ENC:` values decrypted
at runtime with `[crypto] master_key` (`LIBERTY_MASTER_KEY`, same key as v1). Never put a
secret in a committed file.

### Screens are the source of truth for display

A connector holds **queries only** (`sql` as a string or a per-dialect map, `params`,
`writable`). A `Screen` owns everything else: its label and heading per language (`l`, `description_l`; a tab's and an action's `l` — said by the server in the request's language, `web/screens.py` `in_language` / `localize_actions`), `columns` (ColumnHint: dd / label / format /
rule / hidden / filter / filter_from / visible_when / key / default…), `read_query` +
`update_query` / `insert_query` / `delete_query`, `auto_load`, `audit_table`, `max_rows`, `editable_when`
(row-level read-only rule, enforced by the grid, the dialog and the write route), the
`dialog`, `actions`, `row_menu`, lifecycle hooks (`on_insert` / `on_update` / `on_delete`,
dialog `on_load` / `on_save` / `on_cancel`), `export`, `summary`. The web layer looks up the
screen for `(connector, query)` and threads its hints into `SQLConnector.execute()`; a query
with no screen runs bare. The dictionary resolves labels / formats / rules per request
language (`X-Liberty-Lang`). Write conventions the migration established and the UI relies
on: `_get` / `_put` / `_post` / `_delete` query suffixes, uppercase binds, `:<COL>_ORIGINAL`
rebinds on updates, filter-flagged columns wrapped server-side as
`SELECT * FROM (<sql>) lib_flt WHERE …`.

### Frontend (`frontend/src/`, ≈52k lines) — its map is the skill `liberty-frontend`

React 19 + Vite + TypeScript: the providers in main.tsx / App.tsx, every request through api/client.ts (resolveApiPath),
the shared pieces in common/ (SearchSelect, Modal, DataTable…), one folder per page under pages/, plain logic in
services/ (tested, no React) and shapes in types/, locales/{en,fr}.ts, theme.ts tokens. Read the skill before changing
anything there; keep it current like this file.

## The three applications (`../liberty-apps`, private)

`config/` holds the six TOMLs plus `actions.toml`, `theme.toml`, `presets/` (Screen Creation
Assistant catalogs — JDE Address Book so far); `plugins/{nomasx1,nomajde,nomaflow}` the
Python callables, Alembic migrations (nomasx1) and `jobs.toml`; `docs/DEPLOYMENT.md` and
`docs/NOMAFLOW.md` the operator guides. Shipped as a **wheel** (`build-wheel.sh`,
`liberty-apps install`) overlaid on the public image by `release/install-apps.sh`;
distribution of the wheel is the license gate (`licensed = true` connectors need a key).
Dev: `export LIBERTY_APPS_DIR=$PWD/../liberty-apps/config`.

**Release notes and version, every time.** liberty-apps keeps its own notes in
`liberty_apps/RELEASE.md` (EN) + `RELEASE.fr.md` (FR), served at `/admin/release-notes`. Every
new feature or fix in liberty-apps gets a line under the top `## <version> — unreleased` section
in BOTH files, in the same commit, and the version in `pyproject.toml` and
`liberty_apps/__init__.py::__version__` is bumped to that section's number (the three stay
aligned; the heading's date is set when the wheel is built). The framework has the same rule
with `liberty/RELEASE.md` / `RELEASE.fr.md` and `pyproject.toml` (the release workflow refuses a
push to `main` without a real section for the version).

## Run it

```bash
python3.12 -m venv .venv && .venv/bin/pip install -c requirements.txt -e ".[dev]"   # the lock = what the image runs
./start.sh init-db            # first run: auth store + an `admin` user (prints the password)
./start.sh                    # build frontend/dist if stale, serve SPA + API on :8000
./start.sh dev                # --reload   ·   ./start.sh frontend → Vite :5173 with API proxy
.venv/bin/pytest -q -n auto   # ~90 s in parallel (pytest-xdist), no live DB needed   ·   .venv/bin/ruff check liberty tests
(cd frontend && npm ci && npm run lint && npm test && npm run build)   # eslint · vitest · tsc + vite
(cd frontend && LIBERTY_E2E_USER=… LIBERTY_E2E_PASSWORD=… npm run e2e)  # Playwright on a LIVE server (frontend/e2e/README.md):
#   the data screens' saves checked in the database — before / after any change to the grid or the record form
LIBERTY_E2E_USER=… LIBERTY_E2E_PASSWORD=… .venv/bin/python -m liberty.ai.evals ../liberty-apps/tests/ai_eval   # the assistant's
#   evaluation cases on a LIVE server (paid model calls, never in CI) — before / after any change to the prompt, the model or a tool
# CLIs: liberty-next · liberty-app new|export|check|import|pack|build (an application as one package; `python -m liberty.app_cli`
#       in a venv installed before 7.0.132) · liberty-connectors list|describe|run · liberty-admin init-db|create-user [--attribute k=v]|set-attributes|
#       create-role [--scope RULE]|set-scope|list-roles|…|migrate [--dry-run]|record-upgrade
#       liberty-ops status|doctor|start|stop|restart|logs|backup|restore|migrate|upgrade|rollback (Python installs; Docker twin = release/liberty)
#       (migrate = each plugins/<app>/db upgrade_schema / pending_revisions; journaled as <app>-schema)
#       liberty-migrate (v1 → v2, incl. `diff`) · liberty-crypto encrypt|decrypt · liberty-license verify|status
# Dev env (typical): LIBERTY_JWT_SECRET (≥ 32 bytes), LIBERTY_MASTER_KEY, LIBERTY_APPS_DIR,
#                    LIBERTY_APP_CONFIG=config/app-dev.toml, ANTHROPIC_API_KEY
```

## Branches, CI, releases

- `develop` is the working branch; `main` is release-only. CI (`.github/workflows/ci.yml`)
  runs ruff + pytest and `npm ci` + eslint + vitest + the build on every push to develop and PR
  to main.
- A push to `main` runs `release.yml`: the CI checks → version resolution (auto-bumps the
  patch when `pyproject.toml`'s version is already tagged) → **a real `## <version>` section
  in `liberty/RELEASE.md` is mandatory** (the run fails on a missing or placeholder one — so
  write the notes under the *next* version, EN + FR, before merging) → wheel → multi-arch
  image → git tag → PyPI → GitHub release. The bot commits the bump to main; fast-forward
  `develop` afterwards.
- Dependabot: weekly grouped PRs (pip, npm, actions, docker) against develop.

## Conventions worth knowing

- **Reload**: never call `load_connectors` directly from a route or handler — go through
  `liberty.runtime.rebuild_runtime` so every pool holder (auth backend, changesets DB, user
  views, nomaflow job DB + executors, AI tools, reports) is rebound.
- **Tokens**: HS256 via PyJWT; access 1 h / refresh 14 d; refresh tokens rotate (60 s reuse
  grace for racing tabs). A `personal` token (the MCP endpoint only) carries the user id + the password-hash
  fingerprint: the account is re-read at each call; a password change ends every one. Login throttle: 10 failures / 5 min per user, 5× per address.
- **Streaming**: SELECTs stream as NDJSON (`?_stream=1`); writes are plain POSTs.
- **Single-process assumptions**: APScheduler's in-memory jobstore and the Socket.IO lock
  rooms are per process — run one replica (PLAN D3 before scaling out).
- **Audit**: `Screen.audit_table` mirrors writes into `AUD_<table>` in the same transaction.
- **Framework tables** (nomaflow run history, change packages, saved views, the AI usage record, optional `ly2_*` auth):
  every store's `create_schema()` goes through `liberty.schema_sync.sync_tables` — `create_all` plus
  forward-adding the model columns a live table lacks — and returns the changes, journaled as
  `framework-schema` via `runtime.journal_schema`. Adding a column to a model is therefore enough;
  a rename or type change needs a one-off script. The apps' schemas use Alembic (`liberty-admin migrate`).
- **Dependencies are locked**: `requirements.txt` is the pip-compile lock of `.[all]` (image, CI and
  dev venv install with `-c requirements.txt`); refresh it with `pip-compile --extra all
  --strip-extras --output-file requirements.txt pyproject.toml` and drop the `liberty-next`
  self-reference line it emits. Base / service images are version-pinned (Dependabot bumps them).
- **The container runs as uid 1000** (`liberty`): the entrypoint starts as root, fixes the ownership
  of the mounts, drops privileges; `docker exec -u liberty` for anything that writes.
- **Optional features fail clearly**: PDF without the `reports` extra → 503 with the install
  hint; `ldap_sync` without `ldap3` → a StepFailed naming the extra.
- **i18n**: every `t('key')` needs the key in both locale files (fr is typed against en); an
  inline English default (`t('key', 'text')`) is a lint error — add the key to `en.ts` and `fr.ts`.

## Reference

- nomaubl (the model): `../../JavaProjects/nomaubl` — `src/custom/ubl/api/{ApiConnectorClient,
  SqlConnectorClient}.java`, `src/custom/ubl/web/AiAssistant.java`,
  `src/custom/ubl/auth/AuthManager.java`, `src/web-react/src/{common,pages/Explorer}`.
- History: `docs/history/CLAUDE-2026-05-phases.md` (the full build narrative up to 7.0.26).
- Skills (`.claude/skills/`): `build-app` (a new application from a description), `evolve-app` (change, fix, review or move
  an existing one by working on it as a package: export → edit → `liberty-app check` → `import --force`).
- Domain maps moved out of this file (2026-12-20), loaded when a task touches the domain — keep them current like this
  file: `liberty-frontend`, `liberty-connectors`, `liberty-security` (auth, scope, licence, protected pools),
  `liberty-assistant` (ai/, MCP), `liberty-jobs` (nomaflow, etl), `liberty-explorer`.
- Working docs (private, in `../liberty-apps/docs/work/`): `PLAN.md` (the roadmap — read it at the
  start of a session), `shared-components.md` (the nomaubl ledger), `UPGRADE-V1-V2.md` (the v1 → v2
  customer procedure), `archive/` (the October 2026 review and the full plan as it stood).
