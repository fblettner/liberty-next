---
name: liberty-connectors
description: the map of liberty-next's connectors package (liberty/connectors: connectors.toml models, PoolRegistry and pools, SQLConnector — binds, filter / scope wraps, form rules, streaming, multi-pool, Oracle quirks —, APIConnector — auth kinds, user_jwt, templating, endpoints served by a function or a shared action —, api_rows, the registry and the dictionary, introspection, Oracle thick, LDAP directory and HTTP server pools). Read it before changing or reviewing a connector, a query, an endpoint, a pool or the dictionary.
---

# liberty-connectors

Moved verbatim from liberty-next's CLAUDE.md map on 2026-12-20 (it is loaded only when a task touches this domain). Keep it current when the code changes — a new module, a route, a rule — as CLAUDE.md is kept.

```
  connectors/             config.py (Pydantic for connectors.toml + ParamBind + ColumnHint),
                          db.py (PoolRegistry: lazy engines, ENC: passwords, terminal
                          dispose; a PostgreSQL pool's sessions run with `jit` off unless the pool says `jit = true`; a driver that does not speak asyncio — SQL Server through
                          pymssql, Db2, IBM i through ODBC: the extras `mssql` / `db2` / `ibmi`, not in `all` — runs in threads behind the same interface:
                          `driver_is_async`, the thick Oracle adapter of thick_engine.py), sql.py (SQLConnector: text() binds, filter / summary wraps,
                          form rules, SEQUENCE, audit mirror, Oracle quirks, NDJSON streaming,
                          multi-pool; `:LIBERTY_POOL` = the environment picked, set by the server, for an application's own per-environment tables; the pure SQL-text helpers — ORDER BY split, aggregate / filter wraps,
                          #SCHEMA# / #DBLINK# placeholders — in sqltext.py), api.py (APIConnector: httpx, 6 auth kinds — `user_jwt` makes each call AS THE SIGNED-IN USER: a short-lived token signed with the connector's key names him on the server (`acting_user` from a user attribute, `user_token`, `ApiAuthError`; made for JD Edwards AIS) —, templating — a value stays where its placeholder is: `substitute_path` / `_json` / `_form`, `file_part_path` for a user's values, `call(..., untrusted=True)`; a parameter's help / example / choices; `generators` = the editor's "Create from…", a plugin function run by `web/admin/api_test.py` `POST /admin/config/api/generate`),
                          an endpoint SERVED by a plugin function: `callable` + the body as its arguments, `_call_plugin`),
                          or by a SHARED ACTION: `action` → `_call_action` (screens/actions.run_chain on `registry.state`, the caller's
                          permissions replaced by `*` — the endpoint's permission is the gate —, a cycle guard; a `call_api` step binds a
                          rows endpoint's named rows: `web/connectors.call_http` adds `rows`),
                          api_rows.py (a screen on an API connector — its saves: `api_write`, endpoints marked `writable`, through
                          `web/connectors._run_api`; a screen READ by a query may save through them too: `Screen.save_connector`,
                          `columns_for` = which column feeds a variable (dd / dd_prefix), a save names its screen `?_screen=&_app=`; `query_permission` = api: or sql:; its read: `rows_field` / `row_map` / `labels_field` / `more_field` / `limit_param` →
                          the same StreamMeta / StreamRows / StreamDone as a query, through `web/connectors.select_events`;
                          filters = the endpoint's params, scope on the rows, `read_permission` = api: or sql:),
                          registry.py (ConnectorRegistry + the shared dictionary), dictionary.py
                          (dictionary.toml: labels, enums, lookups, sequences, rules),
                          introspect.py (schema walk), thick.py / thick_engine.py (Oracle OCI),
                          directory.py (an LDAP directory as a pool: a `ldap://` / `ldaps://` URL — `PoolRegistry.directory(name)`,
                          no SQL engine; the POOL field rule = a dropdown of the pools, `DictionaryFile.know_pools`),
                          server.py (an HTTP server as a pool: what an API connector — and each of its `targets` — names as
                          `server`; `with_servers` gives the registry the effective config, address / account / secrets from
                          the pool; a pool that cannot be read = `APIConnector.server_problem`, said on the call)
```
