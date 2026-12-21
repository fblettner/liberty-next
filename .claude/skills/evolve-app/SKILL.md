---
name: evolve-app
description: Maintain, fix or evolve an EXISTING Liberty Next application (nomasx1, nomajde, nomaubl, nomaexch, nomafile, nomahub, nomademo, or a partner's) — a screen, a query, a menu entry, a job, a role, a page — by working on the application as one package instead of the shared configuration files. Use when the user asks to change, fix, review, explain or move an application ("add a column to the nomaexch issues screen", "why does this screen fail", "move nomademo to the test server", "review nomafile", "ship nomaexch to a partner"), or to import / export / check an application package. Not for building a new application from a description (that is build-app).
---

# Evolve an application as one package

An application lives in ~8 shared files (`config/screens.toml` is ~1 MB, `connectors.toml` ~700 KB, `dictionary.toml`
~600 KB) plus its folder `plugins/<app>/`. Reading those files whole is slow and error-prone. The framework can cut one
application out as a **package** (`liberty/app_package.py`, CLI `liberty-app`): its own entities only, one small file
per kind, its code and pages beside them. Work on that, check it, then put it back — the merge rules of an upgrade do
the writing.

Read `CLAUDE.md` first (the hard rules apply: step by step, never commit before the operator reviewed the diff,
tomllib + tomli_w for the big files, release notes EN + FR with the version).

## 1. Cut it out

    cd liberty-next
    export LIBERTY_APPS_DIR=$PWD/../liberty-apps/config     # the installation: the apps repo in development
    .venv/bin/python -m liberty.app_cli export <app> --folder <scratchpad>/pkg

The folder `<scratchpad>/pkg/<app>/` holds `manifest.toml`, `config/<file>.toml` (only its entities: connectors and
pools without secrets, dictionary, screens, menus, explorer, ai, roles, interfaces, notifications, `actions.toml` = the
shared actions it calls, `jobs.toml` = its jobs), `package.json` (what it carries, the digests, `uses` = what it needs
from another application and does not carry), and its code and pages. Read what you need there — it is the whole
application, small enough to hold.

## 2. Change it — in the right place

- **Configuration** (a screen, a query, a menu entry, a dictionary item, a job, a role): edit the package's
  `config/<file>.toml` (tomllib + tomli_w to write; keep the shapes of `../build-app/references/shapes.md`).
- **Code or pages**: edit the real files in `../liberty-apps/plugins/<app>/` (the repo is their source; the package
  only copies them). Pages: `.tsx`, typed by `liberty/app_sdk/sdk.d.ts` — never edit an app's `pages/sdk.d.ts` copy.
- A missing framework feature is a framework change (liberty-next), tested and noted there — not a workaround in the app.

## 3. Check it

    .venv/bin/python -m liberty.app_cli check <scratchpad>/pkg/<app>

What importing it would do, file by file, and whether every file still loads as the server loads it and every
reference holds — only what the package brings is reported (a problem the installation already has is not its).
Fix every PROBLEM; read every warning. Pages: `(cd ../liberty-apps && scripts/build-pages.sh --check)`.

## 4. Put it back

    .venv/bin/python -m liberty.app_cli import <scratchpad>/pkg/<app> --dry-run --force     # say what changes
    .venv/bin/python -m liberty.app_cli import <scratchpad>/pkg/<app> --force                # write it

`--force`: on the developer's own checkout the package IS the work, so its version wins over "changed here" (without
it, an entity the checkout changed since the last delivery is kept and reported — the customer's protection). Each
file is snapshotted in `config/.versions` first; an `override = true` entity is never touched. Code the package carries
is the repo's own (no `--trust-code` needed unless it differs). Then `git diff` in liberty-apps: the change must be
exactly what was asked — nothing else moved. A file is rewritten exactly as a Studio save writes it (tomllib +
tomli_w; connectors.toml through tomlkit): a file not yet in that form is reformatted once by its first save, whatever
tool makes it (in December 2026 `config/screens.toml` was 1,771 lines away — nomasx1's `license_jde_out_bsfn`, written
by hand). Judge the change by the entities `--dry-run` lists, not by the line count.

Then the tests the change touches (`../liberty-apps/tests/test_app_packages.py` checks every application still exports
and re-imports unchanged), the release notes line (liberty-apps `RELEASE.md` + `RELEASE.fr.md`, the version bumped with
them), and stop: report, the operator reviews.

## Moving an application to another installation

`liberty-app export <app> -o <app>-<version>.zip --version <version>` (or Liberty Next → Applications → the application → Export).
On the receiving side: Liberty Next → Applications → Import an application (a superuser) — it checks first, says new or upgrade,
what changes and what this installation changed that stays, asks to trust code — or `liberty-app check` then
`liberty-app import --trust-code`, then `liberty-admin run-install-jobs --app <app>`. A pool's password never travels:
set it in Liberty Next → Administer → Pools. The first package of an application the customer has from the delivery is an ordinary
upgrade (the delivery is its previous version). Every package imported is kept in the library (`<config>/../packages`):
Liberty Next → Applications → the application → Versions lists the versions kept — going back to one is one click (checked first, confirmed).

EVERY application travels as its package (liberty-apps 0.1.95: `APART` in build-wheel.sh = every folder with a manifest
but nomaflow): the wheel carries the shared base and puts the packages into the installation's library;
`publish-wheel.sh` puts them into the distribution repository's `apps/` too, which the package source *nomana* reads
(Liberty Next → Applications: *Install* / *Upgrade to x*). Upgrades: Applications → *Upgrade all* (requires first, migrations
run) or one by one. What several applications share has an owner: `package = "<app>"` (the JD Edwards connections →
the `jdedwards` base; the xref jobs → nomasx1 / nomajde). An installation that had them from an older wheel keeps them
at the upgrade and they become packages there (config_merge.keep_handed_over / carried_packages).

## Refusals and what they mean

- `not <app>'s: …` — the package carries another application's entity: a package only brings its own.
- `… exists here and is not <app>'s` — an entity of the same name belongs to another application: rename.
- `is a Python module already` — the application's id would shadow a module on `sys.path`: rename the application.
- `needs Liberty Next x` — upgrade the framework first.
- `needs the application X` / `needs X 1.2 or later` — the manifest's `requires`: install or upgrade X first.
- `older than the installed …: going back` — a warning; importing it needs `--allow-older` (UI: the *go back* tick).
- Bump the manifest's `version` with every package that leaves for a customer: going back and "same version, another
  content" are judged on it.
- `brings code` — say `--trust-code` (CLI) / tick *trust its code* (UI) only for a source you trust.
- `would not load — <file>` / an integrity error — the package's configuration is wrong once merged: fix it in the package.
