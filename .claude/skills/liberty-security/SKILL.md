---
name: liberty-security
description: the map of liberty-next's access control (liberty/auth: menu grants → permissions, predefined roles, row-level data scope, auth stores, tokens, login throttle, principal and permission globs, OIDC, OAuth for MCP; liberty/licensing: licence keys and `offered`; protected pools and secrets guard). Read it before changing or reviewing permissions, roles, scope, sign-in, licensing or what a non-superuser may reach.
---

# liberty-security

Moved verbatim from liberty-next's CLAUDE.md map on 2026-12-20 (it is loaded only when a task touches this domain). Keep it current when the code changes — a new module, a route, a rule — as CLAUDE.md is kept.

```
  licensing/              RS256 license-key verification (embedded public.pem); the key's `apps` = the licensed applications it covers (a plan: one, another, all) —
                          SEVERAL keys (`[license] key` + `keys`, one per application sold apart) read as one by `verify_licenses` / `settings_license`
                          (covered when one valid key covers; `.keys` = each key's state; `latest_per_licence`: one key per `jti` at a save) —
                          `offered(connectors, app)` is THE question (registry `.unlicensed` / `.gated`, set by load_connectors): asked by the menus, the apps' pages and
                          functions, the jobs (`Job.applications`), the Explorer, the predefined roles, the assistant tools; a connector's `applications` = the licensed
                          applications it serves (a part follows its application; an application another one reads stays loaded, not offered); usage.py = the daily usage report to the licence
                          tool (environment / version / enabled accounts, NomaUBL's shape; `[license] usage_url`)
  protected.py            the PROTECTED pools (`protected_pools(state)`: the pools of Liberty's own stores — auth, nomaflow, changesets,
                          inbox, views, kept, AI usage, cutover, OAuth): never reached by who is not a superuser (web/protected_guard.py:
                          route checks + `ProtectedConfigMiddleware`, the check after every non-superuser write under /admin, files put
                          back on a violation); a job step on one needs approval. secrets_guard.py: a secret never follows a connector /
                          pool to another server (dropped unless typed anew)
  auth/                   implied.py (what a MENU GRANT gives: a role stores `menu:<app>:<id>` = read, `edit:<app>:<id>` = change, on a folder or an entry;
                          `Principal.has_permission` asks it after the rules held by name; the answer is built from the loaded
                          configuration by web/menu_access.py — the dependency walker's references, read / change by `writable`;
                          a PAGE an app ships gives the functions its built .js names (web/page_functions.py): in read those its
                          module lists in `READ_ONLY`, in change all — a function name built at run time is not seen, write it out),
                          role_templates.py (the PREDEFINED roles the apps ship: `roles.toml` — `[auth] roles_path` —, listed by `GET /admin/access/role-templates`,
                          opened as a new role in Access; a predefined role only gives, so a person's roles add up; merged at an app install;
                          a role saved from it FOLLOWS THE DELIVERY: the store keeps `delivered` = the catalogue's permissions at the save,
                          `effective()` = (stored − withdrawn) ∪ added at sign-in; a role can be deleted unless held — `RoleHeld`),
                          scope.py (row-level data scope: role rules → resolved per user → JWT
                          `scope` claim → SQLConnector wrap / write check), authstore.py (AuthBackend: toml | db), tokens.py (PyJWT access /
                          refresh with rotation), throttle.py (login throttle), principal.py
                          (colon-glob permissions), oidc.py, dependencies.py, routes.py; oauth.py (the OAuth sign-in of the MCP
                          endpoint, stateless) + oauth_grants.py (ly2_oauth_grant: the connected clients, listed and
                          ended — `GET` / `DELETE /oauth/grants`);
                          models.py / db.py / service.py = the DB backend's ly2_* tables
```
