---
name: evolve-app
description: Change, fix, review or move an EXISTING Liberty Next application — a screen, a query, a menu entry, a job, a role, a page — by working on it as one package (its manifest, its own configuration files, its code and pages). Use when the user asks to change, fix, review, explain or move an application, to update one on an installation, or to export / check / import / pack a package. Not for a new application from a description (that is build-app).
---

# Evolve an application as one package

An installation keeps every application's configuration in shared files; `liberty-app` cuts one application out as a
package — its own entities, one small file per kind, its code and pages beside them — and puts it back with the rules
of an upgrade. Work on the package, never on the installation's files by hand. This folder's `CLAUDE.md` says where
the installation is (`LIBERTY_APP_CONFIG` / `LIBERTY_APPS_DIR`) and how the workspace is kept.

## 1. Have it in the workspace

The application's folder `<app>/` is here already (kept in git), or take it from the installation:

    liberty-app export <app> --folder .

`<app>/manifest.toml` (what it is: id, label, version, requires), `<app>/config/<file>.toml` (only its entities:
connectors and pools without secrets, dictionary, screens, menus, explorer, ai, roles, interfaces, notifications,
`actions.toml` = the shared actions it calls, `jobs.toml` = its jobs), `<app>/package.json` (what it carries, `uses` =
what it needs from another application and does not carry), its Python and its pages. Read what you need there: it is
the whole application.

## 2. Change it

- Configuration: edit `<app>/config/<file>.toml` (keep the shapes of `../build-app/references/shapes.md`).
- Python: `<app>/*.py`; its database model in `<app>/db/` (a column added to the model is its migration).
- Pages: `<app>/pages/<page>.tsx`, typed by `pages/sdk.d.ts` (the framework's contract — never edit that copy).
- Something the framework cannot do is said to the user, not worked around with code that fights it.

## 3. Check it

    liberty-app check <app>              # what importing it would do, file by file; every file loaded, every reference walked
    liberty-app build <app> --check      # the pages, when they changed

Fix every PROBLEM, read every warning.

## 4. Put it into the development installation

    liberty-app import <app> --dry-run --force
    liberty-app import <app> --force

`--force`: here the package IS the work, so its version wins over what the installation changed (without it, an
entity changed on the installation since the previous version is kept and reported — a customer's protection). Each
file is kept in the installation's history first; an `override = true` entity is never touched. Reload the server
(Liberty Next → Reload), try the change, stop: the user reviews.

## 5. Deliver it

Bump `version` in `<app>/manifest.toml`, then `liberty-app pack <app> -o <app>-<version>.zip`. On the receiving
installation: Liberty Next → Applications → Import an application — it checks first, says new, upgrade or going back, what
changes and what that installation changed that stays, asks to trust the code. Every package imported is kept there
(the library): Liberty Next → Applications → the application → Versions lists them, and going back to one is one
click.

Without a file to hand over: a GitHub repository holding the workspace (or the packages) is a *package source* of
the installation (Settings → App → Package sources): Liberty Next → Applications offers each
application whose version is new or newer there — *Install* or *Upgrade to x*, through the same import.

## Refusals and what they mean

- `not <app>'s: …` — the package carries another application's entity: a package only brings its own.
- `… exists here and is not <app>'s` — an entity of that name belongs to another application: rename yours.
- `is a Python module already` — the application's id would shadow a Python module: rename the application.
- `needs Liberty Next x` / `needs the application X` — upgrade Liberty, or install X first (the manifest's `requires`).
- `older than the installed …: going back` — importing it needs `--allow-older` (the *go back* tick in the page).
- `brings code` — `--trust-code` / *trust its code*: only for a source the user trusts.
- `would not load — <file>` / an integrity error — the configuration is wrong once merged: fix it in the package.
