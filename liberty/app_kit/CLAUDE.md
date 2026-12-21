# Liberty Next applications — workspace

This folder holds Liberty Next applications as **packages**, one folder each, kept in git:

```
<app>/
  manifest.toml        what it is: id (= the folder), label, l, version, liberty (oldest Liberty Next), requires, author
  config/              ONLY its own configuration, one file per kind: connectors, dictionary, screens, menus,
                       dashboards, explorer, ai, roles, interfaces, notifications, actions (shared actions it calls), jobs
  *.py, db/            its Python (functions its jobs, screens and pages call) and its database model
  pages/               its pages: <page>.tsx built into <page>.js; pages/sdk.d.ts = the framework's contract (never edited)
  catalog/             what Liberty Next → Applications says of it (catalog.toml: pitch, description, points, needs; pictures)
```

Liberty Next is a low-code framework: an application is configuration (TOML) the server discovers, plus Python and
pages where configuration is not enough. Documentation: https://docs.nomana-it.fr/liberty/.

## The installation

`liberty-app` works on the installation its settings describe — set them before any command:
`LIBERTY_APP_CONFIG=<its app.toml>` and/or `LIBERTY_APPS_DIR=<its config folder>`. Use a DEVELOPMENT installation;
production receives packages through Liberty Next → Applications → Import an application.

## How an application is changed

1. `liberty-app export <app> --folder .` (once, or to take what was changed on the installation through its pages)
2. edit `<app>/` — skills: `build-app` (a new application from a need), `evolve-app` (change an existing one)
3. `liberty-app check <app>` — every file loaded as the server loads it, every reference walked; fix every PROBLEM
4. `liberty-app build <app> --check` when pages changed
5. `liberty-app import <app> --force` into the development installation, reload it (Liberty Next → Reload), try it
6. bump `version` in the manifest, `liberty-app pack <app> -o <app>-<version>.zip`, deliver
   — or push the workspace to a GitHub repository: an installation that names it in Settings → App → Package
     sources offers each application (its manifest's version) in Liberty Next → Applications.

## Rules

- Never edit an installation's configuration files by hand: `liberty-app import` writes them with the rules of an
  upgrade (each file kept in its history first).
- No secret in a package: a password is set on the installation (Liberty Next → Administer → Pools); in a file, use a `${VAR}`
  reference with its default (`${MYAPP_PASSWORD:-}`).
- Names: lower-case letters, digits and `_`; an application's id is never the name of a Python module. Generic English
  names; other languages in `l` (`l = { fr = "…" }`).
- A package only carries its own application's entities. What it needs of another application is said in `requires`.
- One step at a time: change, check, import into development, try — then the user reviews before anything is delivered.
