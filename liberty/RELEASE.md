# Liberty Next — Release notes

## 7.0.136 — 2026-12-21

- **The licence usage report says each application's version.** The applications are upgraded one by one as packages,
  so the wheel's version no longer said what runs: the `liberty-apps` report sends the oldest version among the
  installed applications (NomaLMS shows an upgrade available until every one is up to date) and, in a new optional
  field `applications`, each one's version. A licence tool that does not know the field ignores it; NomaUBL's report
  does not change.

## 7.0.135 — 2026-12-21

- **A package source that cannot be read says so.** An answer that is not the JSON asked for (NomaLMS passing GitHub's
  compressed answer on without saying it is compressed) failed the sources' route, and Liberty Next → Applications
  showed nothing new, silently: it is now the source's error, in the banner, and a failure to read the sources is said.
- **Upgrade all also takes what the package sources offer.** It counted only the versions kept in the library, so a
  new version a source offers (0.1.96 through NomaLMS) showed on each application but no *Upgrade all*: the button
  counts every application with an upgrade waiting, takes the sources' versions into the library (*Taking the
  packages… n / m*), then opens its dialog as before.
- **The package sources are read faster.** Their route read the whole configuration again for each package listed (a
  source lists every version of each application): it reads it once per request.

## 7.0.134 — 2026-12-21

- **An application installs on a new server.** Its import checked that its databases answer before running its
  install jobs, so on a server where its database did not exist yet it stopped before the job that creates it. A
  database one of its install jobs creates (`liberty.connectors.provision:j_create_database`) is no longer checked first.
- **An application without install jobs gets its tables at its first install.** Its import now runs what an upgrade
  runs: its migrations and the tables its connectors declare a structure for (a pool not set up yet is passed over).
  The starter application of *Start in VS Code* is one.
- **`liberty-admin run-install-jobs --app <app>`** runs one application's install jobs, as its import does (the
  command `liberty-app import` advises; the option did not exist).
- **The licence is said right on Liberty Next → Applications.** An application covered by a key without an end date
  said *no licence needed*; it says *In your licence*, and a free application's page no longer says *In your licence*.
  An application the licence does not cover is no longer offered for install: the panel says to ask Nomana. One
  wording everywhere: *Not in the licence*.
- **Developers have Liberty Next → Applications.** They see the applications' content, export one, download its
  workspace or a new one (*Start in VS Code*), open it in the Studio. Installing, upgrading, removing, the package
  sources and the history stay a superuser's.
- **"Delivered by" in the pool and connector editors.** The `package` field (which application package delivers a
  shared piece) was only in the job editor: it is in a pool's *Pool* stage, a SQL connector's settings and an API
  connector's editor too.
- **A dashboard keeps its date bases' labels in other languages** when saved from its editor (a delivered dashboard's
  `l` was dropped).
- **Developer documentation → Impact and the Studio count a query an application's code reads as used**, as
  Integrity and Find usages do.
- **French.** Find usages' group titles and Integrity's categories are translated. The texts that still sent to
  *Liberty → Overview* name Liberty Next → Applications (the import job's message, the package sources' help, the
  workspace README, the kit's CLAUDE.md and skills); messages name *Liberty Next → Administer → Pools*; the licence's
  help speaks of several keys; *paquets de modifications* everywhere; *Licence* spelt one way in English.
- **`liberty-ops backup` keeps the package library of an installation without an apps directory** (`packages/`
  beside the config directory, restored with it).

## 7.0.133 — 2026-12-21

- **An upgrade's log opens where you click.** Liberty → Applications → an application → *History and logs*: each
  upgrade has a **Log** button, and its log opens right under that row (before, it opened after the whole history,
  out of sight). It shows that application's steps only (an upgrade of every application logs them all), with
  **Whole log** to see the full run.

## 7.0.132 — 2026-12-21

- **An application says what it is in its own folder.** `plugins/<app>/manifest.toml` holds its name (`id`, checked
  against the folder), its `label` and `l`, whether it is `optional`, and `liberty`, the oldest Liberty Next it runs
  on. It is the first piece of an application that can be handed over as one package. Its fields win over the
  application's entry in the vendor's `applications.toml` and the `liberty` of its catalogue, which are still read
  when an application has no manifest or leaves a field out.
- **Adding an application to an older Liberty Next is refused.** The application's page already said *needs Liberty
  Next x*; the job `liberty-app-add` now refuses it, before writing anything, when this server runs an older version.
- **An application travels as one package.** Liberty → an application's page → **Export** gives it as one zip: its
  own entities of every configuration file (secrets blanked, its connectors' servers left out), the shared actions it
  calls, its jobs and its folder (code, pages, catalogue, manifest). Liberty → Overview → **Import an application**
  checks a package against this installation before anything changes — new here or an upgrade, file by file what comes,
  changes, goes and what this installation changed that stays — then the job `liberty-app-import` merges it with the
  rules of an upgrade, writes its folder, reloads and runs its install jobs. A package may only touch its own
  application; code it brings (Python, pages) is installed only when the superuser says they trust it; a pool's
  password never travels. The first package of an application a customer already has from the delivery is an ordinary
  upgrade: the delivery is its previous version.
- **`liberty-app`, the command line of an application.** `new` (its folder: manifest, catalogue, Python package, pages),
  `export`, `check` (what importing it would do, and whether every file loads and every reference holds once there),
  `import` (`--dry-run`, `--trust-code`), `pack` (a folder with its `config/` as a package), `build` (its pages,
  `--check` type-checks them first). Files only: no database is opened.
- **A new application is a package from its first day.** Liberty → New application also makes its folder
  (`plugins/<app>`: manifest, catalogue, Python package, pages) and refuses a name a Python module already has.
- **The pages' contract has one set of types, the framework's.** `liberty/app_sdk/sdk.d.ts` (contract version 26)
  describes every field a page receives; the applications' builds copy it instead of keeping their own, and a test
  fails when the contract and its types part.
- **A source checkout says its own version.** A development install read the version of its last `pip install -e`
  (a laptop said 7.0.118 long after); it now reads `pyproject.toml`. An installed wheel is unchanged.
- **An import knows the versions and what an application needs.** A package older than the installed version is
  said *going back* and imported only when that is confirmed (a tick in the dialog, `--allow-older`); the same version
  number with another content is said. A manifest's `requires = ["nomajde>=0.1.90"]` names the applications it needs:
  an import or `liberty-app-add` without them is refused before anything is written, and the application's page lists
  them under *What it needs*, each one installed or not, recent enough or not.
- **The package library: each version of an application kept, to update or go back.** Every package imported is
  kept in `<config>/../packages/` (`/apps/packages` in the Docker layout: in the volume, in the backup); a zip put
  there by hand counts too. Liberty → Overview shows a kept package of an application not installed under *In the
  library*, and *Update to x* on an installed application when a newer one is kept; the application's page lists its
  *Versions kept*, each with Upgrade or Go back — each one opens the import's check first.
- **A kit for building applications with Claude outside Nomana's repositories.** `liberty-app kit` writes into a
  workspace (a folder of application packages, kept in git) its `CLAUDE.md` — the installation, the loop export → edit
  → check → import → pack, the rules — and the skills `build-app` (a new application from a need) and `evolve-app`
  (change an existing one), generic editions shipped in the wheel: a customer's own applications need no key.
- **One licence key per application.** An installation may hold several licence keys (Settings → App → Licence
  keys: one row each, *Add a key*), read as one licence: an application runs when one valid key covers it, so a key
  that ends switches off only the applications it covers. Each key says whose it is, what it covers and until when;
  an application's page says *In your licence, until…*. A renewed key (the same licence) replaces the one it renews
  when saved. The daily usage report is sent under each key. `liberty-license status` lists every key; an
  application's function adds one with `instance.add_license_key` (nomahub takes it from NomaLMS that way). A
  single key works as before; `[license] keys` sits beside `[license] key`, each one encrypted.
- **An upgrade no longer fails on an application this installation does not use.** `liberty-admin migrate` (and the
  upgrade that runs it) says `not-set-up` — and goes on — for an application whose database pool has no address, and
  for a table declared on such a pool, instead of an error.
- **An application that leaves the applications' delivery becomes a package of the installation.** When a delivery
  no longer carries an application an installation has (it travels as its own package now), the upgrade leaves it as
  it is — nothing withdrawn, its jobs and code untouched — and makes it a package of that installation: kept in the
  library at the version last delivered, recorded as installed from a package, that version being the previous one
  of its next package (what the installation changed is kept, as in any upgrade).
- **A package the licence does not cover is said.** The library marks it *Not in your licence*, and importing it
  warns that the application stays hidden until a key covers it.
- **Integrity: a query the applications' code reads is in use.** A query that no configuration names but that an
  application's Python or pages call by its name (with its connector's name) is no longer reported as unused; Find
  usages lists it under *Applications' code*, and deleting it is guarded the same way.
- **Applications installed and upgraded from git, without a command line.** Settings → App → *Package sources*: a
  GitHub repository holding packages (`<app>-<version>.zip`) or application folders (`<app>/manifest.toml`, a
  workspace as `liberty-app kit` lays it out), read with a read-only token of its own (none for a public one) — and,
  by default, *nomana*: the repositories the installation's licence keys open, through the licence tool (a one-hour
  read-only token per key; nothing stored). Liberty → Overview → *From your package sources* lists what they offer
  that is not installed or is newer; *Get* takes it into the library and opens the import's check — the same rules,
  trust and going back as any package. Read through GitHub's API: no `git` on the server.
- **The package source *nomana* through NomaLMS, for a server that cannot reach GitHub.** Its *Read* setting:
  *everything through NomaLMS* sends every read to the licence tool (its `/github/…`, licences-management) with this
  server's NomaLMS token (the pool `nomalms`, where nomahub's enrolment puts it) or the licence keys — only the files
  asked travel, never the whole repository.
- **Start an application in VS Code.** Liberty → Overview → *Start in VS Code* (or `liberty-app new <app> --workspace`)
  downloads a workspace: a small WORKING application to grow — a table created from its structure, a screen on it, a
  menu with a page and that screen, a Python function the page calls, a role —, the skills Claude Code needs, the
  pages' contract and a README (check, build, pack on that machine with `pip install liberty-next`). An application's
  page gives the installed application the same way (*Workspace*), to evolve it there. It comes back as a package:
  Import an application, or a package source.
- **Every application upgraded from Liberty → Overview, its database with it.** *Upgrade all* upgrades every installed
  application a newer package is kept for, one after the other — what an application requires first —: each checked,
  imported as an upgrade (what the installation changed is kept), its database migrations run; one that fails does
  not stop the others. It runs as the job `liberty-app-upgrade-all`, whose log says each step. Each application can
  still be upgraded on its own (*Update to x*).
- **A package that upgrades an application runs its migrations, never its install jobs again.** An application
  already installed gets what `liberty-admin migrate` runs for it (its schema, its declared tables); its install
  jobs (a reference data load, an audit trail's starting point) run only at its first install.
- **What several applications share is delivered by one of them.** `package = "<app>"` on a connector, a pool or a
  job says which application's package delivers it (Settings: *Delivered by*); the licence still follows
  `applications`. An application with no menu of its own (a base others require) counts as installed through what it
  delivers. A package may take over a piece no application owned before; what a package carried with the delivery
  brings is never withdrawn by the delivery, and its previous version is read by its own keys.
- **An application's install job creates its own database.** The job step `liberty.connectors.provision:j_create_database`
  creates the account and the database a pool reaches (PostgreSQL), with no other application's code.
- **Liberty → Applications: install, upgrade and follow every application in one page.** On the left, the
  applications grouped — an upgrade waiting, up to date, available to install (the library, the package sources, the
  delivery); on the right, the picked one's page: *Install* / *Upgrade to x* / *Go back*, its facts (installed, on
  offer and from where, licence, what it needs, its database migrations) and four tabs — *About* (its description,
  what it does, its pictures, what it holds), *What changes* (the import's check before anything runs), *Versions*
  (those kept) and *History and logs* (every install and upgrade, each run's log). *Upgrade all*, *Import an
  application* and reading the package sources again in its header; the Overview, simpler, is about building
  (the Studio, a new application or screen, the applications' maps, the steps) and links to it with the count of upgrades
  waiting; *Start in VS Code*, exporting an application, its workspace, the Studio and removing it moved there
  too; an application's own page shows its content only (*Manage it* opens Liberty → Applications on it). Each package import is now in the upgrade journal (who, from → to, its run). A superuser's.

## 7.0.131 — 2026-12-20

- **The licence usage report goes through a network that re-signs HTTPS.** Where the company's proxy re-signs the
  outgoing connections with its own authority, the daily report to the licence tool was refused (*self-signed
  certificate in certificate chain*) while pip and NomaUBL went through. The report now trusts the server's own
  certificates, as pip does (the operating system's store: the company's authority once added there, the public ones
  too). Where that authority cannot be added, `[license] usage_verify_tls = false` (Settings → App → Licence) sends it
  without checking the certificate — that report only; it carries the licence key.

## 7.0.130 — 2026-12-19

- **An upgrade's schema step reaches an Oracle database that requires encryption.** `liberty-admin` (`migrate`,
  `run-install-jobs` — what `./liberty upgrade` and `liberty-ops upgrade` run) built its connections without
  `[app] oracle_thick`: on an Oracle database that requires Native Network Encryption the thin connection was refused
  (DPY-3001), the application's step said *error*, while the server — in thick mode — worked. It now loads the
  connectors exactly as the server does (the same `liberty.runtime.load_registry`: master key, licence, dictionary,
  language, thick mode).
- **A grid's export imports back when a coded column's label is its name.** The export writes a coded column twice —
  "Active (ID)" with the code, "Active" with its description —, and the import read the second as the column's name
  too: the description overwrote the code and every row was refused (*"Yes" is not an allowed value*). The
  description column is now left aside, the code read from "(ID)", as for any other coded column.
- **A record just added is known to the other screens' lists.** A lookup list (the codes a field may take) was read
  once and kept for the whole session: an application added on one screen was refused by another one's import or
  pick (*"ROOL" is not a valid value*) until the page was reloaded. A write through a connector's query now forgets
  the lists read from that connector; the next check or pick reads them again.

## 7.0.129 — 2026-12-19

- **What the applications' pages had each rewritten, now shared (page contract version 26).**
  - `sdk.fill` / `sdk.when` / `sdk.num`: a sentence's values (`fill('{n} rows', { n: 3 })`), a moment the reader's way
    (today 14:22, this year 3 Dec 14:22, else 3 Dec 2025), a number the reader's way (1 234 / 1,234, '—' for none).
  - `ui.Beside`: a list (a grid) with the picked item's panel beside it, the list taking the whole width when nothing is
    picked; the panel goes under the list on a narrow window.
  - `ui.Finding` with `head` / `actions`: a finding explained at length — its heading line (a code, a name, tags), its
    buttons at the end of that line, the body under it, the whole width. Without them a finding is the line it was.
  - `ui.FigureTile` takes the tone `neutral` (no colour: the card's own edge), as a Tag and a Finding do.
- **An application sold with another is unlocked by that one's licence.** A licensed connector named after its
  application may say `licensed_with = ["<application>"]` (Connectors → Settings, *Licensed with*; the API connector
  editor likewise): a licence key that covers one of those applications unlocks this one too — its menu, pages,
  functions, jobs and roles, and its parts (`applications`). A key naming it still does. Never for nomasx1 / nomajde /
  nomadoc, unlocked by their own name only. The Overview's *Available applications* says it covered the same way.
- **An application's tables completed on Oracle and SQL Server too.** A column added to an application's or the
  framework's table model is added to the live table at the next install or upgrade (`schema_sync`): on Oracle and SQL
  Server the statement said `ADD COLUMN`, which they refuse (ORA-00904 "COLUMN": invalid identifier) — it now says `ADD`
  there, `ADD COLUMN` on PostgreSQL, SQLite and the others.

## 7.0.128 — 2026-12-17

- **A prompt field's empty choice is said in the closed field too.** A field with `empty_label` (*Every company*) showed
  it only once its list was open; closed and blank it said *Pick…*. It now says what a blank means there (*Every company*,
  *Toutes les sociétés*). A list's own description stays in the list only.
- **A dashboard's dates in the reader's language.** A period's date bases (`basis`: *Issue date*, *Update date*…) take
  an `l` (`l.fr = "Date d'émission"`), as a filter's choices do; the picker and the export say them in the reader's
  language.
- **An application's reports in the reader's language.** A report (`ReportDef`) and its parameters take an `l`:
  `l.fr = { title = "…", description = "…" }` on the report, `l.fr = { label = "…", description = "…" }` on a parameter,
  `l.fr = "…"` on a fixed choice. The Reports page, its parameters and the PDF's cover say them in the reader's language.
- **Interfaces: the environment of a preview or a run.** The **{ }** button of a condition or a query offers
  `#ENVIRONMENT.<connector>#` for each connector on several pools, beside the run's dates. An interface that names one
  shows an *Environment* beside *Preview* and *Run*: the preview and the run are on the environment picked (the
  connectors' own when none), the run's confirmation names it, and the watermark shown is that environment's. Until now
  the page always ran on the connectors' own pool. `GET /admin/interfaces/environments` lists those connectors.

## 7.0.127 — 2026-12-17

- **The tests and their results open to whoever holds a tests right.** The Liberty Next pages *Tests* and *Test results*,
  reached from an application's menu, said "Superuser required" to anyone who does not build, though the server answers
  `tests:view` (read), `tests:run` (play) and `tests:edit` (write): they now open for these rights — a reader sees the
  results and the cases, a developer still writes them. Another page refused to who does not build says it is for a
  developer or a superuser (Administer's: a superuser).
- **A screen's action that only reads is given by read.** A function a screen's action calls (`call_plugin`) that its
  module marks as reading only (`READ_ONLY`, as for an application's page) is now given by a role's read grant on the
  menu entry (`menu:<app>:<id>`), not only by read and change: a reader may download, preview or open what a screen
  offers. The other functions of the screen still need read and change.

## 7.0.126 — 2026-12-17

- **A page says when it is reading.** The refresh of a page (`sdk.ui.Refresh`), while the page reads (`busy`), turns its
  icon and says "Reading…" beside the time of the answer shown, instead of only greying the button out: a long reading
  started by *Read again* is seen to run.
- **A PDF table stays within the page.** A long camel-case name in a cell (a JD Edwards business function such as
  `SelectSalesOrderLinesGroupByItem`) breaks between its words, so its column narrows instead of pushing the last columns
  past the right margin; a figure (a right-aligned cell: `828 436`) stays on one line.

## 7.0.125 — 2026-12-15

- **A prompt field says what its empty choice means.** `empty_label` (and `empty_label_l` per language) on an action's
  prompt field: the dropdown's empty choice reads it ("Every company") instead of the list's own description, else
  "(none)". Edited with the action's prompt fields.

## 7.0.124 — 2026-12-14

- **A field cleared in a screen saved through a function reaches it blank.** A screen's change saved through an endpoint
  served by an application's function sends only the fields the user changed; a field the user cleared was left out
  with the ones not changed, so the function could not tell "cleared" from "untouched". It now comes as an empty
  value; a field not sent still means "as it was".

- **An interface follows the environment the job runs on.** `#ENVIRONMENT.<connector>#`, anywhere in an interface (a
  constant, a condition, a query, a parameter, *missing_where*), is the environment of the run — the job's
  *Environment*, a schedule's, the one picked on the page — when it is one of that connector's, else the connector's
  own pool. An application that keeps its rows per environment syncs each one with the same interface: one job, a
  schedule per environment. A delta keeps a watermark per environment; the run's line says the environment. The job
  editor and *Schedule a job* now offer the environments of an API connector with a server per environment (NomaUBL's
  instances), not only a SQL connector's databases, and *Run with parameters* picks the environment of a run by hand
  (left empty: the job's own) — offered for a one-step job too when the installation has environments.

- **A list read in one environment no longer serves another.** The labels of a code column (a dictionary lookup) are
  kept for the session per language and now per environment too: an application that runs on several instances
  (NomaUBL's statuses per instance) showed, after switching, the labels of the first environment read — a code the
  other one lacked stayed a bare code. A list read before its source added a code still needs the page reloaded.

## 7.0.123 — 2026-12-12

- **A page reopened for another environment loads that environment.** Switching the environment of an application
  reopens its pages; a page that reads its data when it opens read them from the PREVIOUS environment (the API client
  learnt the new one only after the page's first call), showed them, and a save then wrote them into the new one — a
  whole NomaUBL UBL defaults file was written from another environment. The environment is now set before the page
  opens.

## 7.0.122 — 2026-12-11

- **`liberty upgrade` no longer reports an application that is not installed as a migration error.** The delivery
  brings every application's plugin; one whose connector the installation does not have (never installed, or
  uninstalled) made the *migrations* line say `error: nomademo: no connector or pool named 'nomademo' … — pass
  --target-connector`. `liberty-admin migrate` now lists it as `not-installed` and goes on (exit 0); a connector named
  with `--target-connector` that does not exist stays an error.

- **A diagram of a large platform reads at a glance.** A line can say how much goes along it (`Link.weight`): it is
  drawn as thick as its share of the largest of its kind, faint under a fifth of it, and past 15 lines only the 8
  largest of each kind keep their label — on the page and in the PDF alike (`line_styles`, its twin `lineStyles`).
  `by_host` gives the same diagram with one card per host: its instances counted by kind, its worst state, the lines
  between two hosts added up. `sdk.Diagram` takes `lines="picked"`: no line until a card is picked, then its own
  (page contract version 25).

## 7.0.121 — 2026-12-10

- **JD Edwards AIS when its WebLogic refuses HTTP Basic.** A WebLogic left at `enforce-valid-basic-auth-credentials =
  true` answers every Basic call with its own *401 Unauthorized* page before AIS sees it. An API connector can now
  sign in the other way AIS documents — the user and password in the body of `/tokenrequest` — and send the token it
  gets in AIS's own header: `auth_type = "oauth2"` with two new settings (API editor → Authentication):
  - **Token sent in** (`auth_token_header`): the header the token goes in, the token alone (AIS: `jde-AIS-Auth`);
    blank stays `Authorization: Bearer`.
  - **Sign in again on** (`auth_token_refresh_on`, default 401): the answers that mean the token has ended — AIS
    answers an ended session with 444 — the connector signs in again and makes the call once more.

  One sign-in serves every call (calls that start together wait for it); the endpoints do not change. A run's own
  session (`session_start` / `session_end`) is started and ended **without** the connector's token: AIS gives the
  session of a token it is sent back, and the run's sign-out would have ended it for every other call. Checked on the
  demo AIS (9.2.26): ten calls in parallel on one session, a run's session beside it, a dead token replaced.
- **API connector Test with `oauth2`**: the picked endpoint is now called after the sign-in (the Test tab stopped at
  the token); a refused sign-in says what the server answered (status and message) — also on a call, which is no
  longer sent without a token. The token request's JSON body keeps a quote in a password inside its string.
- `APIConnector.start_session()` / `end_session()`: a session of the connector's own for an application's code that
  keeps a server state over several calls (nomajde's JDE form flows).

## 7.0.120 — 2026-12-09

- **A screen column shown in the record form but not in the grid** (`form_only`): kept out of the list by default — the
  grid's Columns menu still offers it — and edited in its tab. `hidden` hides a column in both, which left the tabs
  of screens that used it for a detail empty.
- **A `pairs` column holding the parameters of another connector's endpoint**: `params_of` names a column whose
  value may be `connector.endpoint` (`ais_connection.jde_invoice_entry`) — an application's record naming the call
  another connector makes gets one labelled field per parameter of that call.

- **A Service an application runs by its name.** Built for the ERP integrations of nomaubl, usable by any application.
  - A Service's input can be **required** (a tick in the Studio): a run without a value for it — and no default — is
    refused before any step, naming it. An endpoint exposing the Service declares it required too.
  - A Service can carry **tags** (the Studio's *Tags*: `erp`…): an application lists the Services of a tag
    (`liberty.screens.actions.services_tagged`) and runs one by name (`run_service`: as an endpoint serving a Service
    runs it — the caller's right to ask for the run is the gate, the data scope still applies; a job: unrestricted).
  - A `pairs` column whose `params_of` names a Service instead of an endpoint shows one labelled field per input of
    the Service (its purpose under it, the required ones marked).
  - **Lists of rows.** A Service input can be a list (*Fields of each row* in the Studio: `AG, RMK`…) — a step passes
    it to an endpoint as it is (a list or a mapping is no longer turned into text). An endpoint parameter can be *A
    list of rows* (`type = "rows"`): its JSON body repeats `{{#NAME}}…{{/NAME}}` once per row, the row's fields as
    placeholders inside (a field a row lacks: blank), the copies separated by commas — a JD Edwards form's grid filled
    with several rows in one call; `{{#NAME:first}}` / `{{#NAME:rest}}` write the first row apart from the others (a
    grid that opens with one row: changed, the others added). A `pairs` column shows a list input's fields as
    `NAME.FIELD`.
  - **Names to insert, said in words.** A column's `insert_names` may name a dictionary **enum** (each value with its
    label in the user's language) as well as a lookup; on a `pairs` column it offers one *Insert a value* picker that
    puts `{name}` at the cursor of the field last typed in.

- A menu entry can show the **percent** icon (`icon = "percent"`: rates and taxes).

- **An application's page can open a route in its own place** (page contract version 24): `sdk.useOpen()(path, {
  replace: true })` closes the page's tab — a page drilled over another: the drill — and opens the route, as the Back
  button does. A form saved now shows what it made instead of staying open in a tab of its own.

- **A session on an API connector's server, one for a whole service.** For a server that keeps something between calls —
  JD Edwards' AIS keeps the form a button opened, and the next call acts on it.
  - The connector says how a session starts and ends (Connectors → the API connector → Authentication → *Session*): the
    endpoint that starts it (`session_start`, called with the connector's account), where its answer gives it
    (`session_field`, AIS: `userInfo.token`), the endpoint that ends it (`session_end`). An endpoint that writes
    `{{session}}` in its path, body, query or headers is made in a session.
  - A service (a shared action) keeps ONE session per connector and server for its whole run, ended when the run ends
    — finished, refused or failed. An endpoint called on its own gets a session for that call.
  - Such a service runs on the server. From a screen's button the browser, which calls step by step, now hands it to
    the server (`POST /api/actions/{id}/run`): every step is checked against the user's own permissions, as before, and
    what the steps bound and returned goes on in the screen's chain. An endpoint served by the service, the assistant
    and the Studio's *Run* already ran it there.
  - A step that calls an endpoint keeps what the server warned of (`<step>.warnings`), and a condition can now test
    whether a value **contains** another (`contains`, letter case ignored): a form that stopped its OK on a warning and
    is still on top is pressed again by an `if`.
  - The session keeps, from each answer, what the next call must send back (`session_keep`, read as
    `{{session.<name>}}`; AIS: the place of the form stack, which every call moves on) — the steps of a service do not
    pass it from one to the next.
  - A new step, **Stop with an error** (`fail`): the run stops there and fails with its message (`{INPUT.x}`,
    `{step.first_row.col}` filled) — a check after an `if` (the form did not go on to the next one).
  - **What follows an endpoint step, said on the step** (its panel: *Called again when*, *Expect*): called again once
    when a condition holds after the call (a warning held the form — `again_when`, `again_endpoint` + its values, the
    answer called again becoming the step's), then what must hold, else the run stops with its words (`expect`,
    `expect_message`). `this.` in their source is the step's own answer (`this.first_row.currentApp`,
    `this.warnings`). The same on the server and in the browser.
  - *Expect* on a query step and a function step too (`this.rows`, `this.first_row.<col>`), *Called again when* on a
    function step (the same function, the same values). An endpoint step keeps the names its endpoint gives the
    answer (`response_map`): a check reads `this.mapped.<name>` — offered by name (*form on top*).
- **The Studio draws a service top to bottom.** Its own steps numbered one under the other; a step's checks as lines
  under its card, in words (*Again: form on top contains W03B11A → called again stack_press*, *Expect: … else stop
  …*). Nothing is open at first.
  - **A step unfolded is drawn as what follows its call**: the call, the *called again* test with its Yes / No lanes
    and the call again, the *expect* test with the next step on Yes and the stop on No. Clicking a box opens a small
    panel beside it with just its fields (the field of the answer, the test, the value; the endpoint called again
    and its values; the stop's words); *+ Called again when…* / *+ Expect…* add what is missing.
  - A condition, a loop or a group unfolds into its flow, left to right; its condition, or a stop inside it, is set
    in the same small panel.
  - A service called from this one unfolds read-only, with *Open this service* (its own designer, above).

- **Interfaces: the rows no longer in the source, among the interface's own only, flagged as a JD Edwards date.**
  Build → Interfaces, a merge that deletes or flags the rows the source no longer gives has two new settings.
  - **Only the rows where** (`missing_where`): a condition on the target's columns (e.g. `origin = 'jde'`) naming the
    rows this interface brings in. A table that also holds rows typed by hand, or another source's or another
    environment's, keeps them; until now every row of the table was compared.
  - **What the flag holds** (`missing_kind`): the moment the row went (a date-time, as before) or that day as JD
    Edwards' Julian date (`jdedate`), for a table that follows JD Edwards' rules and has no date-time column.
  - The condition is checked: one condition, the values written in it, no statement, comment, `;` or parameter.
  - **A merge keeps the columns the interface does not write.** It rewrote each row whole, so a value set by hand
    on a synced row (a customer's transaction type next to the columns JD Edwards gives) was wiped at every run. Now
    the columns the interface writes are replaced, the others kept; a new row gets the table's own defaults for them,
    and a row back in the source still loses its *gone* flag.
  - **Concatenate leaves out the blank values** (`skip_blank`, a tick on the rule): `GMMCU`, `GMOBJ`, `GMSUB` joined by
    `.` give `61100.5200` when the subsidiary is blank, not `61100.5200.` — JD Edwards' way of writing an account.
- **A database whose driver works in threads (Db2, SQL Server, Oracle in thick mode) can have its tables created.**
  The framework's connection to such a database lacked what creates and completes tables and reads their structure
  (`run_sync`). An application's tables (`sync_tables`), an interface's work table and the reading of a schema failed
  there; they now run as on PostgreSQL and Oracle.

## 7.0.119 — 2026-12-08

- **The interface's libraries up to date within their versions:** React 19.3, React Router 7.18 (the fixes of a CSRF
  risk and of an open redirect), Recharts 3.11, the Socket.IO client 4.8.4 (its WebSocket library raised to the
  version that fixes two memory-exhaustion flaws), Vite 6.4.6 and the build tools.
- **Security of the interface: 22 of its 26 known vulnerabilities fixed**, the 4 left in the test tools only
  (Vitest, never in the page):
  - **PDF.js 6.5** (the PDF viewer of the applications' pages): a malicious PDF could run JavaScript. PDF.js 6 needs
    a recent browser — Chrome / Edge 125 (May 2024) or Safari 18 (September 2024); an older one shows the PDF as
    unreadable.
  - **SheetJS 0.20.3**, the Excel reader and writer (import, export, the pages' workbooks), taken from SheetJS's own
    site: the npm version (0.18.5) is no longer published and had two flaws (prototype pollution, a regular
    expression slowed down by a crafted file).
  - **i18next 27 and react-i18next 18** (the texts in English and French): a denial of service fixed; the
    translations behave as before.
- **The interface's tools at their current versions:** Vite 8 (Rolldown: the interface builds in half a second;
  the libraries still split so the first page loads the same 440 kB — the editor, the charts, Excel and Markdown
  only when used), Vitest 5 and jsdom 31 (the last 4 known vulnerabilities fixed: none left), ESLint 10 and
  TypeScript 6. TypeScript 7 waits for its linter.
- **Columns resized by hand.** In a data grid, drag a header's right border to widen or narrow its column (a dashed
  line shows where it will land). The columns fit their content until then; the first resize keeps every other
  column at the width it had on screen, and the grid scrolls sideways when it is wider than the page. A saved view
  keeps the widths; *Columns → Auto widths* gives the columns back to their content. The header still sorts on a
  click and moves by drag — the border does neither.
- **TanStack Table 9**, the library behind every grid (sorting, filters, grouping, the column order and visibility,
  the pages, the bulk edit): the grids work as before. The features a grid uses are declared once
  (`services/gridFeatures.ts`), so the page carries only those (+7 kB on the first page, its new state store); the
  grid's types in their usual shape in `types/table.ts`.
  Measured on a grid of 39,401 rows (Security → Menus): a sort in 30–50 ms instead of 60–80, a search in
  85–105 ms instead of 135, less memory; scrolling unchanged.
- **Lucide 1** (the icons: the same ones, now hidden from screen readers by default — the buttons keep their names)
  and **Monaco 0.58** (the code and SQL editors, on its new supported imports; its chunk, loaded only with an
  editor, is 2.8 MB); its HTML cleaner DOMPurify raised to 3.5 (two flaws fixed): `npm audit` finds none.
- **Lint without warnings:** of the 90, the keyboard-access rules are off until the keyboard pass (not a priority
  today), a dialog's cursor in its first field is deliberate; each of the React dependency lists was reviewed — a
  file viewer that kept the previous file's layout, a screen run naming the previous screen, the record form's Save
  reading the form of the moment, values computed once instead of at every render; the deliberate ones say why.
  The 5 of the data grid, reviewed with its table library: none left.
- **A reload or a stop leaves nothing open:** the periodic purge (notifications, change packages, AI usage) and a
  reload of the configuration wait for each other; the notifications still being sent finish (10 s at most) before
  the pools close; a job started by hand is waited for at a stop even in its first instant.
- **Node 26** (the current long-term version) builds the interface in the image and the checks: Node 20 is no longer
  maintained since April 2026. The interface's tests run under every Node version.
- **FastAPI 0.165.2** (no longer imports OpenTelemetry's deprecated logs module: the tests run without a warning).
  Dependabot no longer proposes TypeScript 7 while the linter does not support it (its PR could only fail).

## 7.0.118 — 2026-12-08

- **A job saved into `jobs.toml` keeps its step types.** With tomlkit 0.15.3, the version this release brings, a job
  written into `jobs.toml` (a built-in job paused or changed for the first time) got `type = "StepType.PYTHON"` instead
  of `python`, and the file no longer loaded. The framework's enumerations are now written by their value whatever
  the TOML library; a test keeps it so.
- **A stop waits for the jobs running.** When the server stops (an upgrade, a restart), the jobs still running get
  30 seconds to finish (*Settings → App → nomaflow*, `[jobs] shutdown_wait`); the others are cancelled and recorded
  *Canceled — stopped: server shutdown* at once, their connections given back, where they used to be killed and found
  *Failed — abandoned* at the next start. No new scheduled run starts meanwhile. The Docker layouts give the container
  45 seconds to stop (`stop_grace_period`, `LIBERTY_STOP_GRACE` in `.env`): keep it above the wait.
- **Nothing left open.** A file sent to the server — a job's file, a table's data, a configuration package, a
  cutover plan or runbook — is closed as soon as it is read, instead of waiting for Python's garbage collector. Testing
  a directory pool, or an `ldap_sync` step, against a directory that cannot be reached no longer leaves its connection
  open. Dates written to an SQLite database go through explicit converters (the same text as before; Python 3.12
  deprecated the implicit ones). The test suite runs without a warning.
- **Dependencies up to date:** the Python libraries (FastAPI 0.165, SQLAlchemy 2.1.10, httpx 0.29, cryptography 51,
  the Anthropic SDK 2.17, oracledb 26.2, python-socketio 5.19…) and the release's GitHub actions, which now run on
  Node 24. The image is built from the new lock.

## 7.0.117 — 2026-12-08

- **A faster release, the same image.** The image is built and scanned while the checks run; only what cannot be
  undone — its version and `latest` tags, the git tag, PyPI, the GitHub release — waits for them. The image keeps its
  system libraries, its Oracle client and its Python dependencies from one release to the next (only the system
  packages' refresh and the framework itself are rebuilt), and builds the interface once instead of once per
  architecture. The content of the image is unchanged: the same Python and system packages, file for file. The tests
  run in parallel (`pytest -n auto`, pytest-xdist in the `dev` extra).

## 7.0.116 — 2026-12-08

- **The screen audit tells a deletion and keeps the whole row.** A screen's `delete_query` is recorded as a deletion
  whatever its SQL: a soft delete (`UPDATE … SET deleted_at = now()`) no longer reads as a change. An update — a soft
  delete included — records the whole row as it is after the write (the columns set by an expression such as `now()`,
  and those the statement does not touch), as a deletion already recorded it before. The values the statement wrote are
  still recorded, as before, when the table has no primary key, the update changes a key column or matches more than
  500 rows.

## 7.0.115 — 2026-12-07

- **nomadoc is always licence-gated**, like nomasx1 and nomajde: its connector loads only with a licence key that covers
  it, whatever its `licensed` flag says on disk. The framework's checks also run on a pull request to `develop`.
- **Security — what a signed-in user learns of the installation.** `GET /api/plugins/callables` gave any signed-in user — a
  customer of an application included — every application's functions, their descriptions and the server's path to the
  code: a developer (or a superuser) still gets them all, anyone else only the functions they may run, without the path.
  `GET /api/license` gave everyone the licence holder's name and e-mail, the plan, the applications and the expiry: they
  are a superuser's now (the Technical dashboard shows them); everyone keeps whether the licensed applications run and,
  when they do not, why (the banner).
- **A screen's audit works whatever the query names its values.** The audit table (`audit_table = "AUD_<table>"`) took each
  value for the column of the same name, so a query written `SET type = :TICKET_TYPE … WHERE id = :TICKET_ID_ORIGINAL`
  failed its audit and the save with it. The statement now says which column each value fills (an insert's columns and
  values, an update's `SET` and the keys of its `WHERE`); a statement it cannot read keeps the old rule. A value with no
  column in the audit table is skipped (one warning in the server log): the save never fails because of the audit. A
  **deletion keeps the deleted row** — the whole row, copied just before it goes — instead of its keys only.
- **`liberty-admin init-db` leaves connectors.toml alone when `[connectors] pools_path` holds the default pool.** It looked
  at connectors.toml only: with its default pool empty (or an unset `${LIBERTY_DB_URL}`) it wrote a default pool there —
  although the local pools file's is the one that runs — and then created the accounts in that new database instead.
  `set-default-pool` says where the default pool is set and writes nothing.

## 7.0.114 — 2026-12-07

- **Saving the connectors no longer rewrites the whole file.** The editor gets the connectors back without their default
  values and sends them so; compared with a file that spells them out (`method = "GET"`, `params = []`…) every such connector
  looked changed and was rewritten — one endpoint saved, thousands of lines changed. Connectors are now compared as the
  configuration they mean: only the one really changed is rewritten, the rest of the file stays as written.
- **Single sign-on: one account per person, and the roles the identity provider sends.** *Administer → App → OpenID
  Connect*, any provider. A person who already has a Liberty account is now **linked to it** at the first sign-in
  instead of getting a second one (`name-2`): the account of the same username — it then signs in through the SSO only:
  its local password, if it had one, goes (it could no longer be changed) —, else the one account whose e-mail is the provider's verified e-mail (without case; an e-mail the
  provider marks unverified is not matched). An account already linked to another identity, or two accounts with that
  e-mail, are refused with the reason — never guessed. Otherwise the account is created as before (**Create the
  account at the first sign-in**, `[oidc] auto_create`, on by default; off: only people with an account sign in) — the
  username from the username claim, the name and e-mail from theirs, no local password —, now bounded by the
  **e-mail domains** an account may be created for (`allowed_domains`: a person outside them, without an e-mail or
  with one the provider marks unverified gets none), with the **roles given to a created account** (`default_roles`)
  and those the provider maps; without any, an account without roles can sign in but sees nothing until a role is
  given in Access. **Roles from the provider**: `roles_claim` names the claim (`groups`, `roles`, a nested one by its dotted
  path, `realm_access.roles`; a list, or a string separated by spaces or commas), `role_map` maps each value onto
  Liberty roles (an Entra ID group id → `admin`), `match_role_names` takes a value equal to a role's id as that role.
  Roles are defined in Liberty, never created from a token. At every sign-in, before the session's tokens are made,
  the roles the provider gives are added, those it gave and no longer sends are taken away, the roles given in
  Liberty stay; a mapped role Liberty lacks is ignored and logged once; when Entra ID leaves the groups out of a token
  (too many), the roles stay as they are. What the provider gave is kept on the account (`idp_roles`: in auth.toml,
  or a column `liberty-admin init-db` adds to `ly2_users` — the image runs it at each start); *Access → Users*
  marks those roles and the single sign-on accounts *SSO*. A refused sign-in says why on the page it comes back to,
  in the user's language (or a 403). The username, e-mail, name and attribute claims read a nested claim by its
  dotted path too. Examples (Entra ID groups, Keycloak realm roles) in `config/app.toml`.
- **A user is duplicated, disabled and removed in Access.** A user's dialog (*Administer → Access → Users*) has three
  actions beside its name. **Duplicate** asks the new account's user name, display name, e-mail and password (none:
  an account that signs in through single sign-on, as when adding one) and says what is copied: the roles (the
  developer's access with them), the data-scope attributes (the companies…, the accounts on the applications'
  servers) and the superuser flag; not the password, the tokens or connected clients, the saved views or
  notifications — the new account is enabled. **Disable** / **Enable**: a disabled account signs in no more — the
  password, OIDC, a refresh token, a personal token (MCP) or an API token and the clients connected through the OAuth
  sign-in are all refused at their next use, so an open session ends within the hour; the list marks it *disabled*
  and unticking *Show the disabled users* hides them. **Remove**, once confirmed: the account goes with the clients it connected;
  its saved views, notifications and the cutover tasks naming it stay. Refused for your own account and for the last
  enabled superuser (disabling or demoting it too). Routes: `POST /admin/access/users/{username}/duplicate`,
  `DELETE /admin/access/users/{username}` (superuser), disable / enable through `PATCH /admin/access/users/{username}`
  `is_active`; `liberty-admin duplicate-user <source> <username>`, `disable-user`, `enable-user`, `delete-user`.
- **An account removed and made again under the same name is another account.** Each new account gets a key of its
  own (`account_key`: a field of the user in auth.toml, a column of `ly2_users` added at the next start), carried by
  its refresh, personal (MCP / API), password-reset and OAuth tokens and compared at their use: the tokens of a
  removed person are refused by the account made again under their name (with the TOML store the name is the
  token's subject; on SQLite an id can come back) — the new person makes their own. Accounts made before keep no key,
  as their tokens: those keep working until the account is removed.
- **The Excel runbook of a cutover plan, for who follows the cutover in Excel.** The plan's **Excel runbook** button
  now downloads a workbook built by the server (it was a flat list of columns). The *Runbook* sheet: every task under
  its phase and its section (banner rows, grouped — Excel's 1 2 3 buttons fold it to the phases or the sections), with
  its owner, contributors, referent, application, entity, what it waits for, its duration, its planned start and end
  (dates from T0, or `T0+h:mm` while T0 is not set; a task before or after the window shows its due date), whether it
  is on the critical path (its code in red), its status picked from a list, the start and the finish to type and the
  time it took (a formula, red when over the plan), its comments and its file as a link; the header and the first two
  columns stay in view, a filter on every column, the done / in progress / failed rows coloured, printed on A3
  landscape one page wide. The *Summary* sheet: the plan's facts (T0, end, window, margin, critical tasks, notes) and
  its progress by phase, team and owner — formulas on the Runbook, so what is typed there counts at once. In the
  page's language, the times in the reader's time zone. Route: `GET /api/cutover/{app}/plans/{id}/runbook?lang=&tz=` (read).
- **The Excel runbook comes back into the plan once filled.** A plan's page has **Import the runbook** (who may change
  the plan): the runbook downloaded with **Excel runbook**, filled in Excel — statuses picked from the list, start and
  finish typed, durations, comments, owners, contributors, referent, application, entity — is read by the server and
  the dialog shows what it changes, task by task, each field *before → after*, before anything is written; **Apply**
  writes it in one transaction. Tasks are matched by their code; the plan's tasks the workbook does not list stay as
  they are, a row without a code is ignored (counted), a code that is not in the plan is named and left out. A blank
  cell clears the value; a column removed from the workbook changes nothing. The times are read in the time zone the
  runbook was written in and stored in UTC; a duration as `[h]:mm`, a fraction of a day or typed (`1:30`, `1 h 30`,
  minutes). A status that is not in the list, a date or a duration that cannot be read, a task twice: the import is
  refused, each cell named by its row, until the workbook is fixed. The workbook describes itself (a marker in its
  hidden Lists sheet: `liberty-cutover-runbook` v1, the application, the plan, its language, its time zone, the column
  keys): a header reworded or a column inserted does not lose a column; a file that is not a runbook, or a runbook of
  another application, is refused; one downloaded from another plan of the application is applied only once
  confirmed. Not taken: the code, the title, the kind, what it waits for, the planned dates, the critical path, the
  time it took and the file. Routes: `POST /api/cutover/{app}/plans/{id}/runbook/preview` and `…/runbook/apply`
  (change; the workbook uploaded, field `file`, at most 10 MB; `other=true` for another plan's runbook).
- **A cutover plan moves to another Liberty installation.** A plan's page has an **Export** button: the plan as a file
  (`<plan name>.cutover.json`) — its window, notes, phases and tasks in plan order, each with its team, owner, kind,
  minutes, what it waits for, status, comments, due date; not its runs, nor when its tasks were started or finished.
  The plans list has **Import a plan**: the file picked, the dialog says what it holds (phases, tasks, owners) and
  makes a new plan of it in the application and the environment picked, under the file's name or another one. Its
  statuses go back to *To do* by default — a plan moved to another platform starts afresh; a tick keeps them. The
  file is checked whole before anything is written and every problem is named with its task (an unknown phase, kind
  or status, a wait for a code that is not in the file, a code used twice, negative minutes, a text too long, a wrong
  date); a file of another application is refused. Routes: `GET /api/cutover/{app}/plans/{id}/export` (read),
  `POST /api/cutover/{app}/plans/import` (change; the file uploaded or as the JSON body, `name`, `reset`).
- **A cutover task says the application it touches, its referent, its contributors, the entity and its file.** Five
  optional fields beside the team and the owner, no longer buried in the comments: *Application* (JDE, Excel…),
  *Referent* (who validates it), *Contributors* (who works on it with the owner, separated by commas), *Entity* (ALL,
  a company…) and *File* (a setup file or script: a name, a path or a link — shown as a link that opens in a new tab,
  under its name). The tasks list and the run's board filter on the application and the entity and show them on each
  row; a long list of codes a task waits for stays on one line (its first codes and *+n*). When a task may start, its
  contributors who are Liberty users are told as its owner is (once each). The Excel runbook and a plan's file carry
  the five fields (a file without them still imports). A template sets them on a section or by an inline table ending
  a task's row: `["DBA", 60, "manual", "Backup", "Sauvegarde", {application = "JDE", entity = "ALL"}]`.
- **A cutover plan has its Resources: the project's people, and who is told.** A fifth tab, **Resources**: each person
  of the project with their organisation, role, e-mail, phone and the Liberty user they are; the list says how many
  tasks name them (owner · referent · contributor) and how they are told when a task of theirs may start — *Liberty +
  e-mail* (linked to a user, or their name is a user name), *e-mail only* (their own address), *not told*. **Take the
  names from the tasks (n new)** makes a resource of every name the tasks hold, linked to the Liberty user it is (its
  user name, display name or e-mail); an unlinked person shows the user with the same e-mail or name, linked in one
  click. A name is unique in the plan whatever its case; renaming a person renames them in every task of the plan
  (owner, referent, each contributor); removing one that tasks name asks first and leaves the tasks' texts as they are.
  The task editor picks the owner, the referent and the contributors (chips) among the plan's people, each with how
  they are told; a name typed that is none becomes one on *Save* (a plan without resources yet still offers the
  Liberty users). When a task may start, its owner and contributors are told through the resources: a person linked to
  a user in the inbox and by mail, a person with an e-mail and no user by mail alone (each once). A plan's file
  carries its people (a person's Liberty user kept where the installation has it; an older file imports as before) and
  the Excel runbook has a *Resources* sheet after the Summary (the import does not read it). Table
  `ly2_cutover_resource` (created at start-up); routes `GET|POST /api/cutover/{app}/plans/{id}/resources`,
  `PUT|DELETE …/resources/{rid}` (`force=true` while tasks name it), `GET|POST …/resources/from-tasks` (read lists,
  change writes).

- **A dashboard's links card opens a page of Liberty on something, and an application's function may give its
  links.** A link may be a **route** (`route = "/app/nomafile/files?space=3&path=invoices"`): a path inside Liberty,
  opened in a tab like a menu entry — the page reads what its address says; only a path from Liberty's root (never
  `//host`, a scheme or a backslash) is accepted, and needs a label. A links card may name a **function**
  (`callable = "<module>:<function>"`, an application's `j_` function): when the dashboard is opened, it is asked for
  the reader and answers `{links: [...]}` in the same shape (menu / route / url, label, description, icon, `l.fr`),
  added after the card's own links — which are then optional. Who may open the dashboard (`dashboard:<id>`, what its
  menu entry gives) or run the function (`plugin:<module:function>`) reads them; for anyone else the card keeps its
  own links only. The licence and the allow-list hold as for any function; a link that is not one is left out
  (logged); a function that fails says so on its card and the rest of the dashboard loads; a card the function gives no
  link (and that holds none of its own) is left out — no empty card. *Settings → Dashboards*:
  the links card's editor has *Links from a function* (the shared function picker) and *Page of Liberty* per link.

## 7.0.113 — 2026-12-07

- **Saving connectors rewrites only what changed.** The connectors editor (and every save going through it) rewrote the
  whole `connectors.toml` with tomli_w: comments gone, layout changed, a 6 000-line diff for one endpoint. It now edits
  the file with tomlkit and replaces only the connectors that differ — the others, the pools, the comments stay as
  written (~0.3 s on a 600 kB file); a save that changes nothing writes nothing.
- The assistant runs an API endpoint that changes data with the write tools on, as it writes through a screen: `api_run`
  proposes a card the user applies (the endpoint's own `api:` permission), and `list_connectors` lists the API endpoints
  for it — it no longer needs `[ai] api_tool`, which now only adds `api_call` (reading an endpoint). Before, with
  `api_tool` off, the assistant said it had no tool to run an endpoint that was not behind a screen.
- **A JD Edwards form reads the dates Liberty sends it.** The assistant's sales order was refused — *Date -
  Order/Transaction is invalid; Date - Requested is invalid*: the AIS connector's date format was blank, so the date
  went as `2026-12-07` while a JDE form reads a date only in the format of the account the calls are made as. A blank
  **Date format** is now detected on the server: an API connector's new **Date format detected by**
  (`date_format_from`) names the application's function that asks it — called once per environment (per user when
  each call is made as the signed-in user), kept until the next reload, asked again a minute after a failure. A
  date format written in the connector always wins. The connector editor says what was detected under the blank field
  (*detected: MM/dd/yyyy*, asked again on demand), and the Test tab writes the dates the same way.
- **A date the server refuses is explained.** When a call is refused and the refusal speaks of a date, the error
  adds how each date was sent (as given, or in which format, written or detected) and the setting that decides it —
  in the user's language. The assistant's tools return that text, so it explains instead of trying again.
- **Never missed again:** the integrity check warns on an API endpoint with a date variable whose connector neither
  writes nor detects a date format (*Date format not set*), and the endpoint editor says the same above its
  variables.
- **Saving the menus no longer writes every default.** The menu builder wrote `applications = []`, `screens = []`,
  `params = {}`, `override = false`, `roles = []` and an empty translations table into every entry: the file now
  keeps what each entry says, as the other sections do — an unchanged menu is written back as it was.
- **An application's assistant tool may change something — through a card.** A tool of `ai.toml` marked **writes**
  (`[ai.<app>.tools.<id>] writes = true`, the tick *Changes something* in Liberty Next → Logic → AI) has a function
  that takes `apply`: in the chat it is called with `apply = false` to check and say what it would do, and its answer
  becomes a card (its `summary`, its `notes`); nothing is done until the user applies it — `POST /ai/app-tool` calls
  the function again with the card's arguments and `apply = true`, every permission checked again, the change kept in
  the AI usage record. Over MCP (changes allowed) it is done at once. Offered only with `[ai] write_tools` on and to
  who holds `ai:write` besides the tool's own permission; the permission `liberty:develop` makes a tool a developer's,
  as the builders' pages are. A function's own card (files to download) is passed on as it is; its function may be
  handed the application's state (`app_state`). Saving `ai.toml` no longer writes `writes = false` on every tool.
  Such a function adds endpoints to an API connector as an applied `api_build` card does
  (`liberty.web.admin.assistant.add_endpoints`) or replaces one in place (`replace_endpoint`: only that endpoint
  rewritten in `connectors.toml`, validated, snapshotted, then reloaded) — a developer's.

- **The assistant's change of an endpoint is made — and a card that changes nothing says so.** The assistant built
  `form_P4210_W4210A_add_row` again with a branch/plant input, the user applied the card, and the endpoint was left as
  it was: `create_from_server`'s card KEPT an endpoint of the same name already on the connector (the scaffold's
  `existing_endpoints = "keep"`), and the apply answered "applied" with the card's own summary. Now an endpoint built
  again that differs from the one there is refused with what would change, unless `replace_existing = true`: the card
  then REPLACES it (said on the card: variables added / removed, body, path, labels). `change_endpoint` changes more
  than names: `set` (path, body, method, headers, labels…), `params` (a variable added or changed), `remove_params`,
  besides `rename_variables` (two names merged into one); applied, the endpoint is replaced by its changed self in
  `connectors.toml` as it is written — only that endpoint rewritten through tomlkit, the comments, the other
  connectors and the pools as they were, validated, snapshotted, reloaded —, and the answer says what changed. Every
  card applied through `POST /admin/config/apply-proposal` is compared with the configuration before it (the files
  as they load): one that changed nothing answers `applied = false`, "Nothing changed — …" with the reason, the card
  shows it as not applied and the assistant is told to say so. The scaffold route says which endpoints it added,
  replaced or kept (`kept_endpoints`, `replaced_endpoints`) and no longer rewrites `connectors.toml` when it keeps them
  all.
- **The assistant deletes an endpoint nothing uses.** `delete_endpoint` proposes a card deleting an API connector's
  endpoint; it is refused while anything uses it — what *Find usages* finds (a screen reading or saving through it, an
  action, a lookup, a notification rule, a playbook) and the application's test suites calling it —, the refusal
  listing them. Checked again when the card is applied, then removed from `connectors.toml` as it is written
  (snapshotted first). A developer's tool (`liberty:develop`) for who also holds `ai:write`, in the chat only (a card),
  as the other scaffold tools.

## 7.0.112 — 2026-12-04

- **A dashboard or a chart can be deleted again.** Deleting one rewrote the whole file from what was loaded, dropping
  every value equal to its default — a widget's `type` with it when it was its kind's own — and the file it left no
  longer read: *delete leaves dashboards invalid … Unable to extract tag using discriminator 'type'*, nothing deleted.
  The entry now goes from the file as it is written, the others stay exactly as they were; cloning a dashboard or a
  chart works the same way. Deleting a screen no longer writes every default of the other screens into screens.toml.
- **A screen or a menu entry the assistant proposed is applied without touching the rest.** Applying one rewrote all
  of screens.toml (or menus.toml) with every default spelled out: nothing shipped looked untouched afterwards, so the
  next upgrade refreshed none of the application's screens or menus — each one kept and listed as changed locally.
  The entry is now added to the file as it is written, the others stay exactly as they were. A screen the assistant
  proposed was also refused (*merged screens invalid … id Field required*): it is checked as the file reads it now.
- **A blank bind row is no longer saved.** Add in a list of binds (an action's arguments, a lookup's, a nested tab's
  filter) left `{param = "", source = ""}` in the file when nobody filled it; a bind naming no parameter is dropped
  as it is read, the next save leaves it out.
- **The assistant's transcript reads in the order of the turn:** the fold of the tools it used sits above its answer,
  no longer below it.

## 7.0.111 — 2026-12-04

- **An application can be removed although a predefined role grants on it.** The Liberty developer role (every
  application's menus) or another application's role naming it refused the removal (*roles.toml — role_template:
  liberty_developer (names 'menu:nomaubl:*')*). A role only gives: its grants on the application give nothing while
  it is away and work again when it comes back. The role now stays as delivered, listed among what stays, and the
  removal goes on.

## 7.0.110 — 2026-12-04

- **An endpoint exported for another tool.** An API connector may declare `exports`: a function of an application
  that writes one of its endpoints as files another tool imports (nomajde: a JD Edwards form endpoint as an Orchestrator
  Studio orchestration). In the API editor, an endpoint offers **Export…** when its connector has one: the function asks
  its questions first, then writes the files, each downloaded or all at once. The endpoint is sent as it is edited,
  saved or not; Liberty writes nothing on the server. The connector's *exports* are listed and edited beside its
  generators. Route `POST /admin/config/api/export` (a developer's), in two steps — options, then build; the files are
  checked (a relative path, text or base64, 5 MB in all).
- **The assistant exports an endpoint too.** `export_endpoint` (a developer's, in the chat) asks the same questions
  and proposes the files as a card: *Download* hands them to the browser, nothing else is applied.
- **Experimental: the files imported into the other tool from Liberty.** An export may also hand its files to the
  other tool itself, when its application can — turned on per connector (*Also import into the other tool*, beside the
  export in the API editor; off by default, because the other tool may only offer an undocumented service for it).
  Export… then shows, after the files, **Check** (how the tool reads each file: new, exists already, refused —
  nothing created) and the import, offered only once every file is new. Steps `check` / `deliver` of
  `POST /admin/config/api/export` (refused while the export's `deliver` is off), each import written to the log
  with who asked it.
- **A card applied while the assistant is still writing: it goes on.** Applied before the turn's text ended, a card's
  *Applied — continue with the next step* was dropped, and the assistant waited to be told *continue*; it now waits
  for the turn to end, then goes on (a Stop or a new conversation drops it).
- **create_from_server asks the options again for a form picked.** The choices that follow another answer (the fields
  of the form a record is edited in) are those of the default: the assistant now asks the options again with its own
  pick before building, instead of building with the default's names.
- **The assistant shows what it is doing.** While it works, a card replaces the "…": *Working*, the time taken, each
  step in words (*Searching the catalogue*, *Reading data*, *Preparing a screen*…) ticked once done, crossed when it
  failed, the one under way turning, with what it was given beside it; then *writing the answer…*; Stop at hand. The
  detailed tool calls stay folded under the answer once it is complete.
- **The assistant where you want it.** Three places, switched from its header and kept on the browser:
  **beside the page** (the default — the page makes room instead of being covered, the edge is dragged to widen it),
  **a window** over the page (moved by its title, resized by its corner, minimized to a pill that says when it still
  works — the answer goes on), or **a full page** as a tab (`/assistant`: the conversations and notes on the left, the
  conversation beside them). Between the side and the window, an answer under way goes on; the full page is another
  view, offered once the answer is complete. A question sent from a screen or a page opens the assistant where it is
  wanted. On a phone, it still covers the page.
- **Suggested questions, only when they help.** The installation's starters show on an empty conversation only; once
  it has begun, the follow-ups the last answer proposed fold to one line (*3 suggestions ▸*), unfolded on a click. A
  lightbulb in the assistant's header hides them all, for those who only ask their own questions — kept on the browser.

## 7.0.109 — 2026-12-04

- **Access → Roles, rebuilt to be found and read.** The roles are grouped by the application that ships them (Liberty
  Next's own first, your own roles last), with a search and how many people hold each one. The role opens beside: its
  label, a *From the delivery · follows each upgrade* mark on a predefined role, Duplicate and **Delete** (refused while
  someone holds the role, naming them), and four tabs — Menus, Other access, Data scope, People. Each menu entry says
  in words *Hidden / Read / Read and change* (or *As its folder*, *By entry*), and *works* when the role's holder will
  see it; folders and applications start folded; one short line of help, the rest under *more*.
- **Ticking a page is enough.** A menu grant on a page an application ships now gives the functions the page calls,
  read from the built page: in **Read**, those its module marks as reading only (`READ_ONLY = frozenset({...})` in the
  module), in **Read and change**, all of them. A function its module does not mark needs *Read and change*: a
  forgotten mark refuses, it never exposes. No more `plugin:` lines to add by hand for a page to work.
- **A predefined role follows the delivery.** Added from the catalogue, a role keeps a reference of what the delivery
  gave when it was saved: what a later upgrade adds to it or withdraws reaches the people who hold it, and what you
  changed yourself is kept. A role added before says what following the delivery would add and take away, and
  follows it in one click (*Follow the delivery*).
- **Access → Check a user.** Pick a person and an application: their menu as they will see it, each entry saying
  *works · read*, *works · read and change*, or what is missing in words, and which of their roles gives it; a picked
  entry is explained beside, with the role to open to give more. The answer is the server's own (`GET
  /admin/access/check`).
- **A dashboard on an API connector is shown to whom its menu entry gives it.** Its widgets were checked with `sql:`
  permissions even when they read an API endpoint (`api:`), so a role with the entry saw the dashboard refused; the
  charts likewise.
- **Another person signing in starts from their own home page.** Signing out and in as someone else in the same
  browser tab reopened the previous person's tabs and page (an Access tab then said "no right to read"). The tabs and
  the page to go back to are now the person's who opened them; the same person signing in again finds them.
- **The assistant builds a screen on an API server itself.** A new building tool, `create_from_server`, runs an API
  connector's "Create from…" generators (for JD Edwards: an application, a form, a report version, a table, a business
  function, an orchestration): it finds the candidate, says what it found and what to answer, then proposes the
  endpoints, the screen and its menu entry as one card, applied through the editor's own validated route. It no longer
  answers that the connector must be written by hand. The connector search also matches the connector's name
  ("ais orchestration").
- **A save no longer fails on another screen's selection actions.** The actions on several rows
  (`selection_actions`) lost their type when the screens were written back, so a save that checks the whole screens
  file — applying the assistant's card among others — was refused ("Unable to extract tag using discriminator 'type'").
  Every action list of a screen now keeps it.
- **The assistant finds a record where a user would.** Asked for a customer by name or an item, it looks for the
  subject's screen or Data Explorer model first and reads it with a filter, instead of answering that nothing searches
  it. The connector search also finds a query by the screen that reads it ("address book" finds the Address Book
  screen's query).
- **A cut connection to Anthropic no longer ends the assistant's turn on a blank error.** When the connection drops
  before the answer of a round has started, the round is asked again (twice at most, after 1 then 3 seconds); when it
  still fails, the error says the connection was cut, that what was applied stays applied, and to ask again — not
  "ReadError:" alone, and names what lies under the SDK's "Connection error." — the failure is also in the server's log
  (attempts, the conversation's size). A cut seen only when the stream is closed (an `SSLWantReadError` under httpcore's
  `ReadError`, which httpx does not wrap there) is also asked again, and an answer that had fully arrived is kept. Without the API tool, a developer still sees the API connectors' endpoints in
  the connector list, to build on them.
- **The assistant filters an API endpoint on any of its columns.** A filter on one of the endpoint's parameters goes to
  the server as before; one on another column (an order date on a JDE list) is applied to the rows the endpoint answered
  — at most 1 000 read —, the result saying so and warning when the endpoint answered its maximum. It was refused.
- **Applying an assistant's card no longer cuts the conversation that proposed it.** The card reloads the configuration,
  which built a new assistant and closed the old one's connection under the turn still running ("Cannot send a request,
  as the client has been closed"). The running turn now goes on with the new assistant — its connection, its tools on
  the reloaded configuration — and the old connection is closed when that turn ends.
- **An API server's date format.** An endpoint's variable may be a date ("Date" in the endpoint editor) and an API
  connector says how its server reads one ("Date format" in Connection: MM/dd/yyyy, dd.MM.yyyy…): an ISO date given to
  that variable (2026-12-04 — what the assistant and Liberty's date fields give) is sent in that format, any other
  value as given. JD Edwards refused the assistant's order dates ("Date - Order/Transaction is invalid").
- **The assistant changes what exists instead of sending the user to an editor.** Two building tools, each proposed
  as a card: `change_screen` changes part of a screen (the endpoint it adds / changes / deletes through, columns set,
  added or removed by name; its form, actions and other columns kept) and `change_endpoint` renames an endpoint's
  variables — every `{{OLD}}` of its path, body and headers with it; two renamed alike are merged. A screen gives each
  variable the value of the column of the same name, so an endpoint built from another form (JD Edwards W4210A's ALKY
  for the list's AN8) is wired to the screen in two cards. Applied through the builders' own validated saves.


## 7.0.108 — 2026-12-02

- **Security — a superuser approves the job steps that reach the server.** Whoever edits jobs (`nomaflow:edit`) may
  still save a job holding a `python` step (a function run in the server's process) or a `file_load` reading a server
  `path` / `watch_dir` outside the jobs' work area (`[jobs] files_dir`); the job is then *Awaiting approval* and does
  not run — not by hand, from a menu, the assistant or MCP (`job_run`), another job (`call_job`), as an application's
  install job, nor on a schedule (the fire is recorded as a cancelled run saying why; no missed or late alert for it).
  A superuser sees the steps to approve — their function and arguments, their folders — and approves them; the
  approval is bound to a digest of exactly those steps (kind and whole definition, `enabled` left out), so a later
  change to one of them asks again while a change to the job's other steps does not. A job saved by a superuser is
  approved at once; the jobs an application delivers (as in the last shipment, `.bundled`) and the framework's
  built-in jobs count as approved until one of those steps is changed. The approvals live in `ly2_job_approval` on
  the nomaflow database, never in `jobs.toml`; the jobs in place when this version first starts are taken as approved.
  `GET /admin/jobs/approvals`, `POST /admin/jobs/{id}/approve` (superuser, bound to the digest shown); the job list,
  the editor and the user's job page say the state (`approval`, `awaiting_approval`), a refused run answers 409
  naming the steps; the superusers get a portal notification when a job starts awaiting. Jobs page: an *Awaiting
  approval* tag (list, editor, schedule), a status filter, Run disabled with the reason, *Approve* for a superuser in
  a confirm dialog listing the steps (liberty.jobs.approval, services/jobApproval.ts).
- **Security — a python step runs an application's function only.** Its `callable` must be a module of the
  applications' plugins or one of the framework's job functions (`liberty.kept:j_keep`, the built-in jobs', the
  dictionary refresh, the versions purge, the cutover samples) — never the standard library (`os:system`,
  `subprocess`, `shutil`, `builtins`, `importlib`…) nor an installed package. Refused when a job is saved (a job left
  as it is on disk is not asked again) and when the step runs (liberty.jobs.allowed).
- **Security — `${VAR}` never sent resolved.** `GET /admin/config/jobs/parsed`, `GET /admin/jobs/{id}/definition`,
  the job list and the user's job page give the jobs as the file writes them: a `${VAR}` reference (a description,
  a step's argument) is no longer filled from the server's environment (a `${LIBERTY_MASTER_KEY}` showed the key).
  The editor sends it back as written; the runner resolves it at run time.
- **Security — run overrides for who edits jobs.** `POST /admin/jobs/{id}/run` takes arguments, step switches, a log
  level, undeclared parameters or a file path only from a superuser or a holder of `nomaflow:edit`; who holds only
  `job:<id>` runs it under the user route's rules (the declared parameters within their choices, a file only from the
  job's uploads) — anything else is refused (403).
- **Security — what the server hands an application's function is never the caller's.** The framework's names
  (`connectors`, `ctx`, `settings`, `changesets`, `instance`, `uploads`, `app_state`, and an endpoint's own
  `connector`) given by a caller — `/api/plugins/run`, `/upload`, `/file`, a screen's `call_plugin`, an endpoint served
  by a function, an assistant tool, a job step's arguments — are refused (400, in any case), whether that run hands
  them or not: `params.uploads` named any file of the server as one sent (nomafile copied it into the caller's
  folder). A parameter that only shares the name and says a plain value (`instance: str`, a JD Edwards instance) stays
  the caller's, and the installation object is no longer handed to it (liberty.plugins.invoke.build_kwargs).
- **Security — a function pointed at another connector asks that connector's grant.** A caller giving a function a
  connector other than its own (`connector`, `…_connector`, or any parameter whose default is a connector) must hold a
  query or an endpoint of it (by name, a glob or a menu grant); a superuser may any (`Principal.may_use_connector`; the
  routes of `/api/plugins` and the assistant's application tools).
- **Security — `/api/plugins/file` sends a file only when the answer names one outside the installation.** An absolute
  `path` with its `filename` (a relative path was read from the server's folder: `config/app.toml`, `liberty.db`; a
  bare `{path}` is a place of the function's own), links followed, a regular file, never under the configuration
  (`app.toml`'s folder, the connectors' and accounts' files', `LIBERTY_APPS_DIR`, the plugins), the folder the server
  runs in, the framework's code, `/proc` `/sys` `/dev` — unless in the temporary folder (`servable_file`).
- **Security — the application tests call only the endpoints the tester may.** `/admin/tests/try`, `/starter` and a
  suite's run need `api:<connector>:<endpoint>` for each call they would make (asked before the connector is looked
  up); `tests:run` plays the tests, it does not give their endpoints.
- **Security — an action notification is fired by who may read a screen sending it.** `POST /api/notify/fire` needs
  a screen whose actions send that rule (a chain's step, a shared action included) that the caller may read; a
  superuser may any.
- **An API connector may never act as some users.** Beside the acting-user header (API connector → Authentication →
  Acting user): *Never named: these roles* (`acting_user_skip_roles`, the Liberty roles picked from Access, or typed)
  and *Superusers* (`acting_user_skip_superusers`). Their holders' calls carry no acting-user header — the connector's
  own account acts — on every endpoint, one marked `acting_user = true` included: the skip wins, for a server that
  refuses to be acted as an administrator (NomaUBL refuses an account whose role has Settings). The other users are
  named as before; a call for nobody (a job) is unchanged. `APIConnector.never_acts_for(roles, is_superuser=…)` gives
  the same answer to an application's code (a job keeping the server's accounts in step).
- **A developer builds the applications without being a superuser.** A new permission, `liberty:develop` (Access →
  a role → Other access → *Liberty Next*), opens the Liberty Next workspace without *Administer*: Overview (read),
  Studio, New application (its database and its pool included), Interfaces, the Screen Assistant and the assistant's
  scaffold tools, Connectors (queries, endpoints, the SQL and API tests, the pools' schemas), Dictionary, Screens,
  Menus, Actions, Tests (as `tests:edit`), Notifications rules, AI material, Dashboards, Charts, Explorer models,
  Report templates, Integrity, Package (built), Change packages, Versions, the Developer reference, the Release notes,
  the API docs — and Operate in read: Test results, Monitoring (the live view, the server log searched), Databases
  (the list and the figures), Jobs (editing them stays `nomaflow:edit`, with the superuser's approval of the steps
  that reach the server). It is given by name only: a role's `*` does not make a developer. Stay a superuser's:
  App settings, Pools, Access, Theme, installing or removing an application, a database's backup or drop, a log level
  changed or the log exported, a retention purge, the AI usage, a package imported or a change package applied (and
  its post-apply steps), promotion to another instance, the job approvals. Every route that was a superuser's is
  classified, and a new one must be (`tests/test_developer_access.py`: the route table, 131 a developer's, 36 a
  superuser's); the developer reference says `liberty:develop` on the developer's routes. What a developer is shown
  never carries the server's secrets: the pools without their passwords (nor the one in a URL), an API connector's
  `${VAR}` secret as its reference, the history of app.toml / the pools' file / auth / theme / roles neither listed
  nor read nor restored (a connectors.toml holding the pools is restored only when the version leaves them as they
  are); and his change may not bring a new `${VAR}` reference — the configuration is read with them resolved, so one
  would put the server's environment (its signing secret, its master key) where he reads it back: a superuser writes
  them (`liberty.auth.dependencies.require_developer`, `Developer`; `Principal.is_developer`; frontend
  `services/permissions.canDevelop`, `services/libertyMenu.libertyMenuFor`).
- **Security — Liberty's own pools are a superuser's.** The pools holding the framework's stores — the accounts and
  roles, the nomaflow runs and job approvals, the change packages, the saved views, the inbox, the kept answers, the
  AI usage, the cutover plans, the OAuth grants (`[auth]` / `[jobs]` / `[changesets]` / `[notify]` `pool` and every
  store found on the running installation: `liberty.protected.protected_pools`) — are never reached by who is not a
  superuser: the SQL test, a table's structure (plan, apply, read, load), an interface (its source or its target:
  preview, columns, run, save), a pool's schemas and tables, the dictionary scan, an Explorer entity or preset, a
  report's columns, the Screen Assistant and the assistant's scaffold tools refuse them (403), and the Interfaces page
  does not list them; a connector on one (its queries, its tables) is not added, changed, moved there or away, nor
  removed; New application is not made on one. A developer's SQL test stays read and write on the business pools.
  Every write under `/admin` by who is not a superuser is checked once done (`ProtectedConfigMiddleware`): a
  connector, an interface or an Explorer entity (a raw table read) on those pools changed, a pool that was there changed or removed, a secret sent elsewhere
  — whatever route wrote it, every configuration file is put back as it was, the runtime rebuilt, and the answer is a
  403. A job step that reads or writes one of them (`sql_query`, `sql_copy`, `file_load`, `file_export`, `interface`,
  `ldap_sync`) needs a superuser's approval, as a `python` step does (`needs_approval(…, protected=…)`): a
  `nomaflow:edit` holder cannot write `ly2_user` from a job.
- **Security — a secret never follows its server elsewhere.** When who is not a superuser points an API connector at
  another place — its `base_url`, its token endpoint, an absolute endpoint path, its `server`, an environment's
  (`targets`) — the secrets he did not type anew are dropped (`ENC:` values, `${VAR}` references, passwords, tokens,
  signing keys): he types that server's own; the save says which (`dropped_secrets`, said in the Connectors editor). A
  new connector or a new pool (New application, the pool test) does not take a secret already written for another
  server; one of a pool at the same host, port and database stays. The pools are never written by a developer's
  connectors save (`pools` in it: 403) — the Pools page is a superuser's (`liberty.secrets_guard`).
- **Security — no new `${VAR}` from who edits jobs or tests either.** The check a developer's writes have applies to a
  `nomaflow:edit` holder's job saves (and every write under nomaflow) and a `tests:edit` holder's suites: a reference
  to the server's environment not already written at the same place is refused (403) unless a superuser writes it.

## 7.0.107 — 2026-12-02

- **Back on every page opened from another one.** A page reached from a dashboard card, a row, a link or a button
  shows *Back* (it returns there and closes the tab it opened), not only those whose source said where it came from;
  a page opened from the menu, the tab strip or a typed address shows none (services/opener.ts). The Overview's
  installed cards have an *About* link beside *Studio* (the application's page, which now holds on one screen); a
  small card's buttons stay small, so a strip of compact cards keeps its height; in a reader, *Ask the assistant*
  shows the assistant's mark.

- **Liberty → Overview: the available applications, each with its page.** Under the installed applications, a card per
  application of the delivery not installed here — its picture, its name, *Ready to install* or *Not in your licence*,
  one line of what it is for and its size (*12 screens · 3 jobs*); a click opens its page (`/liberty/applications/<app>`,
  Back returns to the Overview): its pictures (← →), what it does, what it brings, what it needs (the Liberty version
  and the licence checked), what installing it does, its figures — screens, pages, menu entries, dashboards, Explorer
  models, jobs, predefined roles, assistant procedures — counted from the delivery, never typed. *Install* runs the add
  flow the Overview had (what it brings asked first, the job followed in its window); not in the licence, a disabled
  *Ask Nomana*. An installed application has the same page (its card's "…" → *About the application*): *Open it* (the
  Studio) and *Remove…*, the same remove flow; Liberty's own (nomaflow) is not removed, and says so. An application
  says what it is in `plugins/<app>/catalog/catalog.toml` (pitch, description, points, needs, the Liberty it needs,
  pictures with their caption; other languages under `l.<lang>`, as `environment.toml` does), its pictures beside it —
  `liberty.app_catalog`; one without a catalogue still shows, with a cover drawn from the theme. `GET
  /admin/applications` gives each line its `state`, `catalog` (pitch, cover) and `figures`; `GET
  /admin/applications/{app}/catalog` the page, in the request's language; `GET
  /admin/applications/{app}/catalog/pictures/{file}` a picture the catalogue lists — png, jpg, webp, from its folder
  only (superuser). The release notes page opens on the applications' notes from there.

- **A dashboard's own buttons, in its bar.** A dashboard may carry `actions` (`[[dashboards.<app>.<id>.actions]]`):
  the screens' actions — a confirmation, a plugin function, a message, a job followed in its window — drawn before
  the exports and run with no row (a *Recompute* that has the source count its figures again); every card is read
  again after. Only the buttons the reader may run are sent, in his language; edited in the dashboard editor (*Buttons
  in its bar*).

- **A screen's views as ways of reading the list.** A shared view may set parameters of the screen's read
  (`params = { WHOLE_INVOICES = "true" }` beside its grouping, columns and sort): picking it reads the list again with
  them — only when a value changes — and a parameter a view sets is no longer offered as an input. A view is named per
  language (`l`, the name staying its identity). A screen may offer its views as a switch at the left of the grid's
  toolbar, one click each (`views_switch = true`, the screen designer's *Views*; the Views menu stays) — *Events / By
  invoice*, *Steps / Flat*.

- **Ask the assistant about a row.** A screen's action may ask the assistant (`type = "ask_assistant"`): a row-menu
  entry such as *Ask the assistant* opens the chat and sends a question filled from the row like a message
  (`question = "Help me understand this error: rule {RULE}, message {MESSAGE}, document {DOC} {DCT}"`, `{INPUT.x}`,
  an earlier step's answer, `#POOL#`; per language in `question_l`), in a new conversation — the one under way stays
  in the chat's history — with the page's context as any question; `send = false` puts it in the chat's input for the
  user to complete. It ends the chain there. Offered only to who may chat (`ai:chat`) on an installation whose
  assistant is on (and has its key) — on a toolbar, a row menu, several rows, a form tab's buttons (now also pruned by
  permission, as the toolbar was) and a dashboard card; the assistant's own run of a screen action (`screen_action`,
  MCP) skips it as for the browser only. Application pages: `sdk.askAssistant(question, { send })` (page contract
  version 23). A nomaflow run that failed offers *Ask the assistant* beside its state, and each failed step a small
  button of its own: the chat opens on why that step (else the run) failed, with the job, the run, its start, its
  environment and the error's telling line — to who may chat.

- **An API endpoint's largest answer.** An endpoint may say the largest answer it takes (`max_answer_mb`, the API
  connector editor's *Largest answer (MB)* beside its timeout): a larger one fails the call, its size said
  (`ApiResult.too_large`), its body not kept — for an answer handed on whole, such as a file a page shows inside the
  reply. Blank: no limit, as before.

- A tick box in a record form or an action's prompt says *Yes* / *No* beside it, not *enabled* / *disabled* (which read
  wrong on a question such as *Only say what it would do*).

- **Other languages entered the same way everywhere.** The generated forms (screens, actions, the dictionary, menus,
  the Explorer) no longer have a *Translations* tab of language / text lists: a record's texts in the other languages
  are one *In the other languages* block under the texts themselves, in their own tab — every language listed, the
  text in the configuration's language shown greyed in an empty field — as the menu, job, interface and dashboard
  editors already did. With several other languages the block starts folded, its heading saying how many texts
  are given (*3 of 8 given*); with one it stays open. Nothing changes in the files (`l`, `description_l`, `message_l`… as before).

- **The bell lists every application's own notices beside Liberty's.** One list, newest first: Liberty's notifications
  and the notices an application keeps itself (NomaUBL's inbox), each row tagged with whose it is, with the first line
  of its message, its facts (an invoice's `doc · dct · kco`) and what its actions did (*2 actions ran*, *1 of 2 actions
  failed* in red). The badge counts the unread of all — the applications' read again every 30 s, each in the
  environment picked for THAT application. A click marks the notice read in its application and opens its link (an
  invoice's tab); *Mark all read* marks Liberty's and each application's; ↻ reads again; the footer links to Liberty's
  inbox and to each application's own. An application whose notices cannot be read is skipped, the others stay.
- **Notice sources** (`[sources.<app>]` in `notifications.toml`, Liberty Next → Build → Notifications → *Add source*):
  the application's functions that list the user's notices (`limit`, `before`, `lang` → `{items: [{id, subject, body,
  at, read, link, meta, failed, ran}], unread, next_before}` — every field defaulted, a link kept only when it is a
  route of Liberty), mark one read (`id`) and mark all read, its label per language and its inbox. Only a source whose
  application the licence offers and whose list function the user may call (`plugin:<module>:<function>`) is shown.
  Routes: `GET /api/notifications/sources`, `GET /api/notifications/sources/{app}?limit=&before=`,
  `POST /api/notifications/sources/{app}/read` (`{id}`) and `/read_all`.
- `notifications.toml` is merged per entity at an upgrade (`notifications.<rule>` and `sources.<app>`, `override` =
  kept), instead of being kept whole once present; a source goes with its application when it is added or removed.
- A request may name its own environment (`api.get(path, {pool})`, `api.post(path, body, {pool})`), over the one picked
  for the application on screen.
- **A screen opens on its application's own list view.** `view_from` (Screen designer → General → *From the
  application*): an application's function gives the grid its default view as the application is set up — the columns
  shown and their order, their titles in the reader's language, widths, wrap, alignment, the sort, a row cap
  (`{columns: [{name, label, l, hidden, width, wrap, align}], sort: {column, dir}, max_rows}`). It takes the place of the
  default shared view; a user's own view still wins; columns it does not name are hidden, still in the column chooser.
  A function that fails leaves the screen's own view, said quietly beside the row count.
- **A screen's actions follow the user's rights in its application.** `rights_from` answers the user's rights
  (`{rights: [key, …]}`, kept a minute per user and environment); an action carrying a `right`, and adding / changing /
  deleting (`add_right`, `edit_right`, `delete_right`), are offered only when granted — to a superuser too — and refused
  to the assistant likewise. Rights that cannot be read hide what asks one. `GET /api/screens/{app}/{id}/rights`, and
  `sdk.rights(screen)` for a page (page contract version 21).
- **The builders' generated forms speak French.** Every field label and its one-line help (pools, connectors,
  dictionary, menus, screens, services) has its French beside the English in `liberty/field_labels.py`;
  `GET /admin/config/schema` answers in the interface's language. The longer "more" text stays in English.
- Fix: a counted group with several values ticked on a SQL screen finds their rows — the grid sends them as one of
  these values (`in`: `column IN (…)`, each value bound and typed), where an `equals` on `a,b` matched nothing; an
  endpoint screen reads it the same way.
- Fix: the screen designer saves *One record* (Grid → Views: `single_record` was shown, never written).
- Fields that were missing from the editors: a screen's *Read again every (seconds)* (`refresh_seconds`); an endpoint's
  *Timeout (seconds)*; a dashboard card's actions — a stat card's buttons (`actions`), a list card's line menu
  (`row_actions`), edited with the screen designer's action editor; a chart series' theme colour by name (it follows
  the light / dark theme). A card reads an API connector's endpoint too: the card editor offers them. Fix: saving a card
  in the editor kept neither its `actions` nor its `row_actions`.
- An application page's figure (`sdk.ui.Kpi`) takes `small`: a compact card, as a dashboard's `compact` stat card (page
  contract version 22).
- The Data Explorer in every language: a model's, an entity's and a delivered analysis' or dashboard's label and
  description take their translations (`l = { fr = "…" }`, `description_l`, as a screen's), shown in the user's language
  — the list of models, the model's entities, the saved analyses and dashboards, the Excel / PDF export; a delivered one
  is named in the reader's language while nobody changed it (a copy someone saved keeps his name; no new `version`
  needed); edited in Liberty → Explorer (the model, the entity, each delivered object: *In the other languages*).
- One wording per thing: a connector's `home` is *Home page* (*Page d'accueil*) in the SQL and the API connector editors
  alike, with *Home page per role*; in French, an interface's *Run full now* is *Tout relire maintenant* (as its hints
  say), a screen's summary *un résumé*, the scheduler *n'est pas actif*; a refused configuration save names its fields in
  the user's language (`X-Liberty-Lang`).

- **An API connector may act as the signed-in user on every call.** New connector setting *Every call as the
  signed-in user* (`acting_user_all`, API connector → Authentication → Acting user, beside the header): with an
  acting-user header set, every endpoint names the signed-in user — the server applies his rights everywhere — not only
  the endpoints marked *acting user*. An endpoint may say no (`acting_user = false`, the endpoint's box unticked): it
  stays the connector's own account (an account kept in step by a job). A call made for nobody — a scheduled job, a
  server-side check — carries no header: the connector's own account acts. `APIConnector.account_name(username,
  attributes)` gives a Liberty user's account on the server by the same rule the header follows (the attribute, else
  his Liberty name), for an application's own code.
  A job started by hand (*Run now*) acts as the person who started it, as before; a scheduled one, as the connector's own
  account.
- A job's parameter that picks among the databases (`choices_from = "pools:<connector>"`) lists an API connector's
  environments too: its own pool, then each target's.

## 7.0.106 — 2026-12-02

- **An interface copies a table in full or in delta, and removes what the source deleted.** *Rows read* (Liberty Next →
  Build → Interfaces): *Every row* as before, or *The rows changed* — only the rows changed since the last successful
  run of that interface started (its watermark, kept in `ly2_interface_mark` on the framework's pool), by the column
  that says when a row changed: a date, a date and time, or a JD Edwards Julian date (CYYDDD) with its time column
  (HHMMSS — `UPMJ` + `UPMT`), less an overlap in minutes. The condition is written by the framework with bound
  parameters only, so it reads the same on Oracle, SQL Server, Db2, PostgreSQL. A delta merges or adds (never replaces);
  its first run reads everything; *Run full now* on the page, or `full = true` on the job step, reads every row once and
  sets the watermark anew; the outcome says full or delta and from when; an API source reads in delta through `{{SINCE}}`
  in a parameter (the watermark's day). *Rows no longer in the source* (a merge): **kept** (the default — a source
  purged, the target keeps them), **deleted**, or **flagged as deleted** (`missing = "keep" | "delete" | "flag"`; the
  flag = a date-time column, `missing_column`, `deleted_at` by default, added when the target lacks it, set to the moment
  the row went and emptied when it comes back). The keys read go to a work table and the rows whose key is not there are
  deleted or flagged in the same transaction — nothing when the source gave no row; a delta checks them on its full runs
  only (the first, *Run full now*, a job step marked full). A source table may be read through a database link (`#DBLINK.<KEY>#` after its name, the source pool's
  `dblinks`, picked beside the table), and `{{TODAY}}`, `{{TODAY-n}}`, `{{SINCE}}` in a condition or a query are bound
  parameters. `interfaces.toml` is merged per interface at an application's upgrade (`override = true`: *Kept at
  upgrades*), like the screens.
- **Interfaces: the application first, a search, the columns ticked.** The page lists the interfaces of one application
  (picked as in the Studio) with a *Find an interface…* box, each line saying source → target and how it writes; a new
  interface is made in the application listed. A table source's columns are a step of their own in the flow (SOURCE →
  **COLUMNS** → TRANSFORM → TARGET): two lists, the table's columns not read and those read, read from the database
  with their label in the dictionary (on a JD Edwards connector: the column minus its prefix, `ABALPH` → *Alpha
  Name*); a click moves one across, All / None per table, a joined table's under its own heading, a search, and *An
  expression* for the rare `t.ABAN8 AS PARTY`; none read = every column. `GET /admin/interfaces/columns` gives each column's
  `label` (`app` = the interface's application).
- **An interface's source may be an API endpoint.** Its kind *An API endpoint* (Liberty Next → Build → Interfaces) reads
  an endpoint that gives rows (`rows_field`, its `row_map` applied, as a screen reads it) with the parameters set in the
  studio — `{{TODAY}}` / `{{TODAY-7}}` in a value is the day of the run —, every page when its server pages
  (`page_param` + `limit_param`), up to 100,000 rows a run (the outcome says when it stopped there). *One call for each
  row of a query* (a SELECT on a pool) binds the endpoint's parameters by column name and adds the row's columns to the
  rows the call returns: an invoice's lines, VAT and lifecycle carry its keys. The rest is an interface's as before —
  mapping, append / replace / merge / recreate, one transaction, the preview (the first calls' first rows), the job
  step; the outcome counts the calls. Data a customer only exposes through an API is copied into tables without code.
- **A page opened from a grid's row steps through the rows.** The bar above it says where it stands ("3 / 50", in
  the grid's order — its filters and sort, every page) with previous / next, and the arrow keys step too (not while
  typing): an invoice opened from the list goes to the next one without going back. Any screen whose row opens a
  page or another screen in place has it.
- A table inside a record's window shows what its read says beside its rows (an endpoint's `message_field`: "no line
  kept for this run"), as a screen does above its grid.
- **A screen's page for some rows only.** `row_click_route_when` (the screen designer, under *Page route*: *The page only when*):
  the page opens for a row where the rules hold; any other row opens the screen's own record — an event naming its
  invoice opens it, one naming none its detail. A dashboard list's lines may each lead to their own place:
  `open_column`, a column of the row holding its route, over the card's `open` (the widget editor: *Or each line
  opens the route in column*).
- **Files in and out of an application's functions (page contract version 20).** `POST /api/plugins/upload` hands a
  function the files a page sends (several, a folder with its sub-folders, each with its path inside it): written
  first to a temporary folder — at most `[app] upload_max_mb` each (1024 by default, App → Display) —, given to the
  function as `uploads` (name, path inside the folder sent, where it is on disk, size, type), the temporary folder
  removed after the call; a path that tries to leave its folder is refused. `POST /api/plugins/file` answers the file a
  function names (`path`, `filename`, `media_type`, `delete_after` for a zip it made), to see in the page or to
  download, sent so that a browser never runs it. Both are the same gate as `/api/plugins/run` (`plugin:<function>`,
  the licence, the allow-list). For the pages: `sdk.upload(fn, files, params, onProgress, signal)` (the progress of the
  bytes sent, stopped by an `AbortSignal`), `sdk.fetchFile` / `sdk.downloadFile`, `sdk.fileKind` / `sdk.sizeText`,
  and three shared components — `ui.DropZone` (drop files or folders on any part of a page, said by an outline while
  they are dragged over), `ui.pickFiles` (the picker, files or a folder) and `ui.FileViewer` (a PDF drawn, an image, a
  text — XML, JSON, CSV, a log, code — in the read-only editor, XML and JSON laid out by default, "As it is" one click
  away; anything else says it has no preview). With an API token, another system deposits a file the same way
  (`curl -H "Authorization: Bearer …" -F callable=… -F files=@invoice.xml`).
- An application's functions may tell someone (`instance.notify`: the portal, an e-mail with files attached, as the
  notification rules do) and list who may be told (`instance.people()`: the active users with their roles and whether
  they have an e-mail, and the roles).
- The menus' icons gain `download`, `eye`, `folderplus`, `folderup`, `messagesquare`, `harddrive` and `send`.
- A dashboard card offers only the buttons its reader may run; a `follow` step's functions count among the permissions
  an action needs.
- **A dashboard card acts on what it counts.** A stat card takes `actions` and a list takes `row_actions`: the
  screens' actions (a confirmation, a plugin function, a notification…) as buttons under the figure or on each line,
  run with the card's row as their context — `{COUNT}` in a label ("Resend all {COUNT}"), `source = "PID"` in a bind,
  `visible_when` on that row; the card is read again after. A new action step, **`follow`**, follows a long job an
  earlier step started: a window with a bar, what is processed / succeeded / failed and the line its state function
  says, read again every few seconds until the job ends; **Cancel** (with `cancel_callable`, after a confirmation)
  asks it to stop; **Run in background** closes the window — the job is still followed, its card shows it and opens
  the window again, and a toast says when it ends. Usable from any action (a screen's toolbar or row menu too).
- A plugin function's argument given under another case reaches it (`WHICH` for `which`: the action editor writes a
  bind's name in capitals), when that exact name is not declared.
- The tick cards (`TickCards`: a job's statuses, its checks…) read as calmly as a role's pages: a ticked card says it
  by its box, its frame only a shade apart instead of filled with blue.
- **A token for another system calling `/api`.** A user holding the new permission `token:api` (Access → a role →
  API, first line) creates, in their profile's Access tokens tab, a token *for another system* — an interface, a
  script, a partner's server — sent as `Authorization: Bearer …` (`POST /auth/tokens` with `use = api`; the longest is
  `[auth] api_token_max_days`, 366 by default). It is taken on the `/api/…` routes only — never the administration,
  `/auth` or the assistant — and acts as the account as it is at each call: the permissions its roles give and its
  data scope, **never as a superuser**. It ends at its expiry, when the account is deactivated or loses `token:api`,
  and when its password changes. Kept apart from the Claude (MCP) token: each is refused where the other goes.
- An action that only opens a page or a screen (`open_url`, `navigate`) no longer says "<action> · Done" when the user
  comes back to the screen.
- **A document designer for the applications' pages (page contract version 19).** `sdk.PdfView` draws a PDF page by
  page (pdf.js, loaded the first time a page draws one) and lays over it the regions a server says it drew, clicked to
  pick one, the page fitting its frame; `ui.DocDesigner` is a designer's frame — the whole document's settings in a
  strip, its sections in print order (dragged, added from a palette, removed), the preview in the middle, the picked
  section's settings beside; `ui.BlockTree` an outline of nested parts. `sdk.parseRegions` reads a server's regions
  (NomaUBL's X-Pdf-Regions). An API connector's call now keeps the response's headers (`ApiResult.headers`).

- **The API reference from the Liberty menu.** Document now opens the HTTP API's reference in a new tab: to try a
  route (`/docs`) or to read it (`/redoc`) — what an outside program calls.
- **The application picker shows more at once.** It opens up to 640 pixels tall (the window allowing), every
  application at a glance; the shared dropdown takes `panelHeight` for a long, often-used list.

- **An editor or reader view opens nothing by itself.** A screen shown as an editor or a reader used to open its first
  record on arrival. It now starts with nothing picked ("Pick a record, or add one." / "Pick a record to read it.")
  until the user picks one.

- **The Schedule page no longer calls active schedules "disabled".** When the scheduler is not running on the server,
  the active schedules have no next run. They are now listed apart ("Active, no next run"), with one notice saying
  the scheduler is not running, instead of being tagged disabled among the switched-off ones. The lists are ordered by
  the job's name.

- **A step left out of a run on purpose shows as Skipped.** A step not picked in *Run with parameters*, or turned off
  for this installation, showed as "Canceled" with "skipped: disabled" as its error. It now shows a neutral *Skipped*
  tag with no error text. What the run stores is unchanged.

- **The job editor's retry policy shows the defaults the server applies.** A job that only says `attempts = 2` showed
  an empty backoff and base seconds. They now read *fixed* and *60*, and are not written into the job unless changed.

- **An SQL screen no longer offers `LIBERTY_POOL` as an input.** The server sets it to the environment picked. Like
  `LIBERTY_LANG`, it is no longer shown as a "(null if blank)" field.

- **An SQL screen is titled by its label.** As on a screen that reads an endpoint, the title is the screen's label
  (in the reader's language). The description goes under it only when it differs from the label, and the query's
  technical name is no longer shown there. This ends "Users Management / Users Management".

- **Opening a role no longer marks it as changed.** In Access → Roles, a role stored in an older shape showed "unsaved
  changes" (and the tab its dot) as soon as it was opened. It is now compared with the role as the editor writes it,
  so only a real edit marks it.

- **A screen's tab names its application.** The tab showed the application's id (`nomasx1`); like a page's tab, it now
  shows the application's name from its menu (`NomaSX1`).

- **A link that gives values runs its screen.** A screen opened from a link that sets its filters or parameters (the
  SoD page's "conflict lines") now shows its rows at once, even when the screen waits for *Run* (`auto_load = false`).
  Opened without values, such a screen still waits for *Run*.

- **An application's function may take an argument typed `Any`.** A page sending a list of rows to a function whose
  parameter is annotated `Any` was refused ("typing.Any cannot be used with isinstance()", Python 3.11+): the value is
  now passed as it is.

- **A screen's tick list is calmer to read.** A ticked card of a checklist field (a role's pages, its features) says it
  by its box; its frame is only a shade apart instead of filled with blue.

- **`sdk.CodeEditor` compares two texts (page contract version 18).** `original={text}` shows the two side by side,
  the original on the left and the value on the right, the differences marked (read only) — Monaco's diff view, as
  Liberty's own config versions show it.

- **`sdk.CodeEditor` gives its cursor (page contract version 17).** `caretRef={ref}` hands the editor's cursor in a text
  field's shape, so `ui.PlaceholderPicker targetRef={ref}` puts a name where the cursor is in a query or a JSON body, as
  it does in a text box.

- **An application's pages read their texts from its `locales` (page contract version 16).** `sdk.useTexts(section)`
  gives a page the section `[<section>]` of its application's `plugins/<app>/locales/<code>.toml` in the language
  picked, every text missing there taken from English, and draws the page again when the language changes or the
  installation's texts arrive. An installation that adds a language or rewords a text in its own `locales` folder
  (under `[apps.<app>.<section>]`) now reaches the applications' pages too, without a rebuild.
  A page is opened once the installation's texts are read (at most five seconds), so it never first draws without them.

- **Another environment picked, the application's open pages read again.** An application whose connectors span
  several environments (pools) offers them under the application picker; picking another one now draws that
  application's open tabs again — its screens, dashboards and its own pages — so each reads from the environment picked
  instead of keeping what it loaded from the previous one (a page could otherwise show a file of one environment and
  fail to read it in the other). When one of those tabs holds unsaved changes, the switch asks first, as the language
  switch does. An application's own pages (`/app/<app>/…`), its cutover plans and its screens' list now belong to it:
  a switch of application that closes the other applications' tabs closes them too.

- **Languages are something an installation holds, no longer a list in the code.** The interface offers every
  language it has texts for: the ones the product ships (a locale file each: English and French today) and the ones
  an installation adds — one file per language in its `locales` folder, next to the other config files
  (`[app] locales_dir` in app.toml for another place), named by the language's code (`es.toml`, `pt-BR.toml`) and shaped like the
  interface's own texts. A file may hold a whole language the product does not ship (what it leaves out falls back to
  English) or a few texts of a shipped language said the installation's way. An application ships its own texts the
  same way (`plugins/<app>/locales/<code>.toml`, served under `apps.<app>`), and the installation may reword those
  too. The language switch is drawn from that list (each language under its own name), the choice is kept per
  browser, and the editors of a record's texts "in the other languages" offer the same list. Nothing to rebuild: the
  files are read when a page loads (`GET /api/locales`, public like the theme, so the sign-in page follows). Not in
  this step: the texts written inside the applications' pages and functions, and the documents the server writes
  (reports, e-mails), which still know English and French only.
- **A list on an API connector, level with the server's own.** An endpoint that answers rows now says what its server can do, and the screen uses it: `total_field` (where the answer says how many rows the server holds — the screen then says "300 of 12 480" instead of only "truncated"), `sort_param` / `sort_dir_param` (the grid's sort is done by the server, on everything it holds, not on the rows returned; `sort_asc` / `sort_desc` / `sort_map` for its own words), `filter_op_suffix` (the filter's operator — contains, equals, starts with, empty… — sent beside the value to a server that takes it; `filter_ops` for its own words). A filter on a column the server does not filter also takes *empty* / *not empty*, as on a SQL screen. All set in the API connector editor (the endpoint's Rows group); an endpoint that sets none behaves as before. The parameters the screen fills by itself (the sort, each filter's operator) are not shown among its inputs, and the server's total is said only when the rows shown are the server's own (not after a filter applied on what came back).
- **Every row of a paging server can be reached.** An endpoint says which parameter carries the page asked for (`page_param`, with the row limit as the page's size and `total_field`): the screen's pager then shows the server's pages — "26–50 of 48 000" — and asks for each, instead of stopping at the first rows. The sort and the filters stay the server's, on everything it holds; the grid's own search and grouping act on the page in view. Set in the API connector editor (Rows → *Page parameter*).
- **A screen remembers what its reader chose.** The period at the top, the date it is on and the choices beside it are kept for each user and each screen (on the server: they follow the user to another browser) and the screen opens on them the next time — a period picked as *last 30 days* stays the last 30 days; a screen opened from a link keeps what the link says. And a saved grid view now keeps every choice with the layout: the period, the choices at the top, the filters, the groups ticked — applying the view sets them and reads the list.
- **Actions on several rows.** A screen can carry `selection_actions`: the grid then shows a box to tick on each row and, once rows are ticked, a button per action with the count of the ticked rows it applies to; the action runs once and its steps read `SELECTION.keys` (the rows' keys as JSON), `SELECTION.rows` and `SELECTION.count`. In the screen designer: Actions → *On several rows*.
- **An action offered only on some rows.** Any action takes `visible_when` (a column of the row equal to a value, or one of several): a row-menu entry is shown only on the rows where it holds, an action on several rows counts only those. The row menu no longer keeps the previous row's error.
- **Choices at the top of a screen.** A column's filter is now one choice — *No filter · In the filters · At the top* (`filter_place`) — and a screen names the parameters shown on the same top line (`top_bar`), where a parameter takes its label, its list or its yes / no box from the dictionary entry of its name, in the reader's language. A choice made there re-reads the list on a screen that loads by itself. An address of the application opened by a toolbar action stays inside the application. The generic settings form can draw a fixed choice as a row of segments.
- **Counted groups above a screen's list.** A screen can show the values of one filter column gathered in a few groups, each a chip with its count (statuses as *To correct 26 · Processing 46 · Completed 96*): a click on a chip filters the list on the group's values, its arrow opens them with a box to tick and a count each; several values are sent together. The groups and counts come from a read query or an endpoint answering one row per value (`GROUP`, `GROUP_LABEL`, `TONE`, `VALUE`, `LABEL`, `COUNT`), read with the screen's own period and choices. Set in the screen designer (Grid → Views → *Counted groups*), where *Period at the top* now is too. On an API screen a period the endpoint takes as parameters is left to its server, even on a date the rows do not carry.
- **A coded column as ONE grid column, as in the Data Explorer.** A screen column takes the Explorer's choice for a coded field, `show`: *both* (the code and its label, `RI · Invoice`), *label* or *code* — one column instead of the code column and the label column (*Shown as* in the screen designer's column settings; blank keeps the two columns). Fixed: a lookup whose static parameter is not a column of its result (an endpoint that takes the name of a value list) lost every row in the browser, so its labels never showed.
- **Editors: an API connector's endpoint wherever a query is picked.** The screen designer's edit button on a read or save query opens the endpoint editor when the screen sits on an API connector (it answered "Query not found"; clone and add are no longer offered there, an endpoint being made in its connector's editor); the Dictionary does the same in place, and its clone / add / generate lead to the connector's editor; a job parameter's choices can be picked from an API connector's endpoints that answer rows.
- **A notification's tone is honoured after a row or toolbar action**: a `notify` step set to *warn* or *error* shows as a warning or an error (the strongest tone of the chain wins) — every message was shown as a success.
- **A period picked at the top runs the list** on a screen that loads by itself (`auto_load`): no click on Run after choosing a period or the date it is on.
- **Dictionary: a lookup read from an API endpoint is set and edited in the editor.** A lookup's (and a sequence's) *Query* dropdown now offers an API connector's endpoints that answer rows, and its edit button opens the Connectors page on that endpoint (a link that opens an endpoint: `/liberty/connectors?connector=<name>&endpoint=<endpoint>`) — it answered "Query not found", so such a lookup could only be written by hand. Fixed: the Checkbox used styled components as selectors, which this build cannot compile — the dev server failed on every page showing a checkbox, and the built app silently lost its hover border and focus ring.
- **A screen's period at the top.** A screen names the date columns its period applies to (`period_columns`, *Period at the top* in the screen designer): one period picker is shown above the filters — presets, calendar — and, with several columns, the choice of the date the period is on (archived on / document date). Those columns leave the filter panel; the period it opens on is the column's own `filter_period`.
- **A coded value shown as a coloured tag.** An enum value takes a `tone` (neutral, blue, green, red, orange, purple, yellow); a lookup names the column of its list that says each value's colour (`tone = "<column>"`) — a status list whose query says which statuses are errors. The grid's label column and the read-only form then show the value as a tag in that colour. Both are set in the Dictionary (*Colour*, *Colour column*); without them nothing changes.
- **What a save said stays on screen.** After a record is saved through an API endpoint, the form closes and a notice appears at the bottom right with the server's own words on what it did (the endpoint's new `message_field`) and what it warned about (`warning_fields`), one line each. A plain message goes by itself; one with warnings stays until closed. The messages of a form's on-save steps, which only reached the browser's console, are shown the same way. `message_field` is set in the API connector editor (Answer → Message field). The notice is a shared component (`useToasts`). A refused save's message, and an action's, now sit between the form's body and its buttons, always in sight — below a tall field they were scrolled out of view.
- **A `download` step in a screen's actions.** It hands a text to the user as a file — what an earlier step returned (a function that converts a document, an endpoint that answers an export) or a column of the row: `source` says where the text is, `filename` is a template like a message's (`{DOC}_{convert.first_row.suffix}`). In the action designer: *Download a file*.
- **A row action opens another screen's record form.** A `navigate` step with `record = true` opens the target screen's form over the current screen, on the record the values handed over find (a new record when none is found), instead of its list — to edit one related record in one step. In the action designer: *Open its form*.
- **A long text shown as code in the record form.** Two new formats for a dictionary item or a screen column, `xml` and `code` (a log, any text): the field is shown in the editor with line numbers and, for XML, its colours — laid out one element per line when it is read-only —, with **Copy** and **Download** (the file is named after the record's key and the field: `8001_RM_00020_ubl.xml`; what is copied, downloaded and saved is the stored text). Editable like any field when the screen saves it. The editor is loaded when such a field is first shown.
- **A screen's actions: offered to who may run them, said in the reader's language.** A button or a row-menu entry that calls an application's function or an API endpoint is shown only to a user who holds its permission (`plugin:<function>`, `api:<connector>:<endpoint>` — a chain needs every one of its steps); it used to be shown to everyone and answer a refusal. A confirmation's and a notification's text take a translation per language (`message_l`, and `confirm_l` for the confirm button), set in the action designer like an action's label.
- **A job's parameter takes its choices from an API endpoint too**: `choices_from = "query:<connector>/<query>:<value>:<label>"` now reads an API connector's endpoint that answers rows as it reads a SQL query (never a writable one) — an application whose data is an API offers its job parameters the same way.
- **A `pause` icon** among those a menu or an application's page can name (`sdk.icon('pause')`).
- **Fixed: saving a pool that is written with `${VAR}` references.** An environment saved by its address alone (its
  pool kept as the file holds it) was refused when the pool wrote a boolean as a reference (`verify_ssl =
  "${X_VERIFY_SSL:-true}"`: not a boolean until resolved) — the pool is now checked with its references resolved; and
  a reference that resolves to the model's default was dropped with the defaults at the next save — it is kept.
- **An application's function can set the installation's licence key or a pool's secret.** It declares `instance`
  (`liberty.web.instance`), which goes through the Settings pages' own code: the key verified offline first, secrets
  encrypted, the configuration snapshotted, the runtime rebuilt. Superusers only.
- **Forms take less room.** A field's explanation (`GridField`'s `help`) takes one line, cut with an ellipsis: the
  whole of it on hover, unfolded by a click (`brief={false}` writes it in full). A dropdown no longer draws over the
  next field when its choice is long: it is cut with an ellipsis inside its column.
- **App pages: a figure's change in points, and a value written its own way** — `sdk.Kpi` takes `changeIn="points"` (a
  rate going from 80 % to 90 % reads "10 pts", not "12.5 %") and `shown` (what is written in place of the formatted
  value: a net shown without its sign, its change still computed on the signed figure).
- **An application on an API alone can let its users pick the environment.** An API connector with a server per
  environment (its `pool` and `targets`) now says its environments, and the picker under the application list offers
  them like a SQL connector's pools; the calls follow the pick (`X-Liberty-Pool`), as they already did.
- **An endpoint can receive the reader's language.** An endpoint that declares the parameter `LIBERTY_LANG` gets
  `en` / `fr` from the server when a screen or a lookup reads it (the server's value, never the caller's, as
  `:LIBERTY_POOL` for a query): a lookup on an endpoint whose labels come in two languages lists them in the
  reader's.
- **An application's page can be opened on something.** The values of its link (`/app/<app>/<page>?doc=9012&dct=II`)
  reach the page (`sdk.useParams()`, page contract version 11), one tab per set of values, titled by them — a grid's
  row opens the page on its record (`row_click_route`).
- **A menu grant follows a row to the page it opens.** Whoever reads a screen whose rows open an application's page
  (`row_click_route = "/app/<app>/<page>?…"`) may open that page; what the page reads through its functions stays
  their own grant.
- **An application whose home is a page opens on it.** A page entry as an application's home (`home`) led to a route
  that did not exist (`/http/<connector>//app/…`) for an application on an API connector, and the landing sent the
  browser back to it endlessly — the whole window froze. The home is the page's own route now; and a path no route
  knows, the home included, no longer sends the landing round again.
- **An API endpoint can answer a file.** A PDF, an image or an archive comes back as its bytes and its type
  (`ApiResult.content` / `content_type`) instead of text that spoiled it — an application's function hands it to its
  page.
- **An application's page draws charts and names its tab** (page contract version 12):
  - `sdk.Chart`: rows as bars (stacked or not, upright or lying), lines, areas, a pie or a donut, with the look of
    the screens' and dashboards' charts (one shared module, `common/chartLook.tsx`: palette, soft gradient fills,
    rounded bars, light grid, round legend markers), colours named from the theme, values written in the reader's
    language, the legend in the page's order of the series, whole numbers on the axis of a count, a click handing back
    the row; the chart library is loaded only when a page draws one;
  - `sdk.Kpi`: a figure with its change against the previous period, good or bad as the page says, or `neutral`;
    written as a number, an amount, a percentage, or by the page's own function (as `sdk.Chart`);
  - `sdk.usePeriod`: the page's period as the user left it, kept per user on the server (a saved view of kind
    `page`), so it follows the user to another browser and survives single-tab mode; for a user without a pick of
    their own, the page's menu entry says the period it opens on ("Opens on", Settings → Menus), else the app's
    default period (Settings → App), else the page's own;
  - `sdk.useTitle`: the page names its tab by what it shows (an invoice by its number) rather than by its link;
  - `sdk.Pivot`: rows as the Data Explorer's pivot (its own PivotView: foldable hierarchy, one dimension as columns,
    share of the level above, totals, Excel), the reader picking the grouping dimensions and the measure; a blank
    value ends a line at its parent (a status without a reason stays one line). In the Data Explorer's pivot too, the
    values of a column now line up whatever their share reads.
  - `sdk.useOpen` opens an application's page OVER the page in the same tab when the app drills in place
    (`[app] drill_inline`, as a screen's drill) or when the call says `inline`: the opener stays as it was left behind
    it (its view, filters, rows), the crumbs above lead back — single-tab mode included; `sdk.useBack` closes such a
    page from the page itself (after a delete);
  - `sdk.ui.FilterOp`: the operator of a filter field, for a page filtering through its own API;
  - `sdk.Grid` `selection`: rows the user ticks, a box per row and one in the heading for every row the search and
    filters leave; the page holds the selected keys, so a selection outlives a sort or a filter (common/selectColumn).
- **An API endpoint may wait longer, and take a file as its body.** An endpoint's own `timeout` replaces the
  connector's for its calls (a server that answers when its work is done: a processing run of minutes). A body that is
  one placeholder whose value is bytes (a file a plugin hands over) is sent as it is, raw — a server taking the file
  itself as its body (`application/octet-stream`).
- **A menu entry may open an application's page on one of its parts.** A page entry's `params` become its route's
  values (`/app/<app>/<page>?view=jobs`, read with `sdk.useParams`), as a screen's do: several entries share one page,
  each named in its tab by its own label, and only the open one is marked in the sidebar.
- **Pages draw their tasks as the editors do:** `sdk.ui.StageStrip` (a thing as its stages, the screen designer's and
  the pool editor's) and `sdk.ui.FlowCanvas` / `FlowRows` (the flows' dotted canvas) are shared components now.
- **One list to pick from, everywhere:** `common/NavList` — `sdk.ui.NavList` / `NavPanel` / `NavSplit`: grouped lines (icon,
  title, what it holds, a dot for unread, something at the end) and the picked one in a panel with its heading, the App
  settings' look; the App settings builder uses it.
- **The pages' small pieces are the framework's:** `sdk.ui.Chip` / `Chips` (a filter's pill with its count, the scope
  bar's look), `sdk.ui.Facts` (label → value as a list, a grid, tiles or one line), `sdk.ui.FieldGrid` / `GridField`
  (the App settings' field grid: labels, controls and explanations aligned), `sdk.ui.Refresh` (the refresh icon and
  "Updated 10:11"), `sdk.ui.PickCards` (cards to pick one thing from, filtered when there are many), `sdk.ui.Toolbar`
  (a page's bar) and `StageStrip`'s `end` (the task's action at the end of its stages). The builders use them too: the
  scope bar, the integrity checks, the App and Pools editors, the Explorer builder and the Developer pages.
- **More of them:** `sdk.ui.Stats` / `Stat` (a page's key figures as tiles, a tile that opens what it counts),
  `sdk.ui.Panel` (a card with its heading strip and a step number — `NavPanel` is it beside a list),
  `sdk.ui.Segmented` / `Segment` (two to a few choices side by side; the builders' nine copies are gone),
  `sdk.ui.SectionTitle` / `Section` / `Hint`, `sdk.ui.Meter` (a usage bar), `sdk.ui.SimpleTable` (a small read-only
  table with its total); `Refresh` says the server's time of a kept answer (`at`); `NavList` takes a `header` that
  stays at its top (a search, chips), a `footer`, content after a group, code-font titles and data attributes.
- **And the rest the pages kept redrawing:** `sdk.ui.Findings` / `Finding` (what a check found: a dot or a card with a
  coloured edge, the area, the sentence), `sdk.ui.TreeRows` / `TreeRow` (a tree as rows), `sdk.ui.LineButton` (a line of a
  card that opens what it says) and `EventLine` (a line of a history), `sdk.ui.StackedMeter` (parts of a whole on one bar,
  with its legend; `Meter` takes a tone); `Panel` gets a plain heading with a subtitle, a toolbar and a footer; `NavList`
  groups fold (a heading kept, its count); `Chip` may be removed by its ×; `ViewCards` takes a number of columns;
  `Tag $sans`; the menus' icons add plus, zap, bell ring and bell off. The builders use them: Developer (command line,
  impact), Connectors, Dictionary, Databases, Cutover, AI usage, package, tests. `sdk.useDirtyGuard` (a page with unsaved
  changes asks before its tab closes). A list's search kept at its top is opaque (the lines no longer show through).
- **An API connector names the signed-in user to its server:** `acting_user_header` (NomaUBL: `X-Acting-User`) — beside
  the connector's own sign-in, on the endpoints marked "acting user", a short-lived token signed with the server pool's
  key (or `acting_user_key`; HS256 to RS512) names the user, from an attribute or his user name: the server works for
  him (his inbox, his rights). Nobody signed in (a job), or no key set up yet: the connector's account acts, as before.
  Each user's account on that server is set in Access → Users ("Accounts on the applications", one field per
  application naming its users: the attribute the connector reads — `GET /admin/access/user-accounts`); empty, his
  Liberty user name.
  Set in the API connector editor (Sign-in → Acting user) and on each endpoint.
- **An application's environments, set up from one form** (`liberty.environments`, `/admin/environments`): an
  application ships what ONE of its environments is made of (`plugins/<app>/environment.toml`: its parts — a database,
  the servers it calls —, each a pool bound to some of its connectors); `GET /admin/environments` lists, per
  application, the environments set up (read from the connectors: a SQL connector's `pools`, an API connector's
  `targets`) with each part's pool (address without secret, user, password / key set); `PUT /admin/environments/{app}`
  adds or updates one — its pools written where the Pools editor writes them, their secrets encrypted, the database
  added to the SQL connectors' pools, each server a target of the API connectors (connectors.toml: comments kept,
  checked as the runtime reads it), the config snapshotted, the runtime rebuilt; `DELETE …/{app}/{name}` unbinds one
  (its pools removed when asked). The Pools editor and this service share one writer.
- **The environments editor** (`sdk.ui.EnvironmentsEditor`, `common/EnvironmentsEditor.tsx`): per application, its
  environments; the picked one's parts (its database, the servers it calls) drawn as stages, and the picked part's pool
  whole in the Pools editor's own form — **`common/PoolEditor.tsx`, lifted out of the Pools editor and shared by both**:
  database, account, schemas, database links, tuning, options, Test connection. A new environment starts as a copy of
  the first one's pools (schemas, links, tuning, options) without their secrets: the address, the schema names and the
  password are what changes. `PUT /admin/environments/{app}` takes each part's whole pool (`parts.<id>.pool`; a password
  or signing key left blank keeps the one stored), or as before its address and secrets. Remove unbinds (and deletes
  the pools when chosen). A page may open it on a new environment, filled in (`prefill`), or show that form alone in
  its own panel (`formOnly`, `onSaved`) — nomahub attaches a hub environment in place.
- **A page's own buttons in its header, everywhere**: every `PageLayout` offers the place `HeaderActions` fills (a page
  setting its own keeps it) — an application's page puts its Discard / Save there as the builders do;
  `sdk.ui.EditorModalShell` (the editors' dialog: Cancel / Save, what else on the left). The environments editor
  follows the same rule: Discard / Save in the page header (Discard drops a new one), Cancel / Save when shown inside
  another page (`onCancel`). French: « Annuler » for Discard (was « Abandonner »), « Annuler les modifications » in the
  leave-with-unsaved-changes dialogs.
- **`sdk.ui.TickCards`**: cards to tick several of (a report's sections, the parts of an export) — a box on each, how
  many are ticked, All / None; the cards of `PickCards`, its description wrapping.
- **A grid inside a row's detail keeps its cells' padding** (the detail row's `padding: 0` reached every cell inside
  it: an application page's `sdk.Grid` in another grid's `detail` had its columns run together).
- **A menu entry about several applications follows the licence of any of them** (`MenuItem.applications`: shown when
  the licence offers one — JD Edwards environments for nomasx1 or nomajde); an application's own database is an
  environment model with `single = true` (changed, never added); `GET /admin/environments/{app}`.
- **A panel may fill the height** (`Panel` / `NavPanel` `fill`): beside a list, down to the page's bottom, its body
  scrolling — a page no longer caps its list and panel at a fixed height; a panel among others keeps its own height.
- **A pool's signing key is encrypted when saved** (the key that signs a token per user — JD Edwards AIS, NomaUBL's
  acting-user secret): it was written as typed.
- **The application switcher is ordered and grouped**: an application's menu says its `order` and the `group` it sits
  under (with its name and group per language: `l`, `group_l` — set in the Menus editor); the switcher shows each
  application under its menu's name, in that order, under its heading, Liberty Next last under Administration.
- **`./start.sh` listens where App settings says**: without `HOST` / `PORT` it takes `[app] host` / `port` as Liberty
  reads them (`0.0.0.0` = every address: another machine — a Tailscale peer — reaches it; `127.0.0.1` = this machine
  only); it always listened on 127.0.0.1, whatever the setting said.
- **A free application whose connector names it stays offered** — an unlicensed connector with `applications =
  ["<itself>"]` (an administration application such as nomahub) was left out as if it served no offered application.
- **Pools: an HTTP server says it is one** — its first stage is *Server*, and its *Account* stage says "token set" when
  it has no user (a server that takes a token: the password field holds it).
- **`sdk.Markdown`** (page contract 12): a page draws markdown text as the framework does (release notes, a flow's
  description); the markdown library is loaded with the first page that draws some.
- **The server log writes each line once.** Started by `start.sh` or the image (uvicorn directly), every `liberty.*`
  line was written twice, the second as "(previous message repeated 1 times)": the file sits on the `liberty` and
  the root loggers and the record reached it through both.
- **A screen's filters: a value list included or excluded, any field empty or not.** The operator picker the text
  fields had now stands before a list too (*include* / *exclude* / *is empty* / *is not empty*), and a text gets
  *is empty* / *is not empty*; these two need no value (a text of blanks counts as empty, a JD Edwards date of 0 as no
  date). *Different from* now keeps the rows with no value, on every database (it used to drop them, and on Oracle
  with `trim_strings` a blank-padded column as well). The screens' drill crumbs and the pages' share one component.
- **A function of an application answers at once.** Each call of an application's function — a page's `call`, an
  endpoint served by a function, so every read of a screen on such an endpoint — read and parsed every plugin file
  again to know what may be called: about 200 ms a call on an installation with 390 functions. The list is now kept,
  and a file is parsed again only when it changed (a new or changed function is seen within two seconds, without a
  restart). Measured: a screen's read through a function from 260 ms to 40 ms, the source's own time.
- **A link that opens a screen may carry its period.** `<COLUMN>_from` / `<COLUMN>_to` in the link become the
  screen's period on that date; on a screen with a period at the top, the link's period replaces the reader's own
  (a link without a period shows every date).
- **A screen can be READ: the reader view.** A screen's `reader` (designer → Views) shows its rows as cards and the
  picked one as a page: chips with their counts and a search at the top, the cards grouped under a column's values,
  each with a coloured badge (its list's colour, or a column naming it), then on the right the record's tags, its
  short values as tiles, each text under its heading (paragraphs kept, `-` / `•` lines as a list, a `pairs` column as
  a tag and its text) and a note last, followed by the record form's lists of related rows. The screen opens on it;
  the Table view stays one click away. Made for references, catalogues and rules, which a grid lists but nobody reads.
- **A screen's header says what it is for.** It shows the screen's description, in the reader's language, instead of
  the query's technical name and kind (still shown for a query opened bare, and as the description's tooltip).
- An endpoint's `LIBERTY_LANG` parameter is no longer offered as an input on a screen: the server fills it.
- **A page can show a screen: `sdk.Screen` (page contract version 13).** `<sdk.Screen app screen values />` shows a
  framework screen inside an application's page, opened on the values given (its parameters and filters): its grid or
  reader, record form, saves and actions, without a header of its own; the values the page gives are not offered again
  at its top. A page keeps its own frame (a catalogue, a list beside a panel) and stops re-making lists and forms.
- **A choice at the top can be a lookup.** A parameter shown at the top whose dictionary entry is a LOOKUP is a
  searchable list of its values with their labels (it was a plain field).
- **A toolbar button acts on what the screen shows.** Its binds read the screen's parameters and filters as last run
  (a list picked at the top, a company), where they used to find nothing.
- **A column can hold several codes.** `multiple` (with its `separator`, `,` by default) on a LOOKUP / ENUM column of
  a screen: the grid shows one tag per code with its label and colour, the record form a list to tick several, the
  value written back with the codes in the order ticked. Set in the designer with the column's rules.
- **A screen can stay live.** `refresh_seconds` reads the list again every so many seconds while it is shown (not while a
  window is open over it, nor while it is being read); a Live switch beside the row count stops it. For a scheduler, a
  queue, a monitor.
- **A short fixed list at the top is a row of segments.** A filter column placed at the top whose dictionary entry is
  an ENUM of up to seven values is drawn as *All · value · value…*, one click filtering on it (it was an operator and a
  dropdown).
- **One figure card everywhere, and it opens what it counts.** A dashboard's figure and stat widgets and a page's
  `sdk.Kpi` share one card: a coloured edge (`tone`: blue, green, red, orange, purple, yellow, muted), a small
  uppercase label, the figure, its change and a line under it. `open` on a figure or stat widget makes the card a link:
  a route (`/screen/<app>/<screen>?STATUS={STATUS}`) filled from the first row, the dashboard's filters added — the rows
  behind the figure, one click away. Both set in the dashboard editor.
- **Dashboards: what a synthesis page did, configured.** A filter can offer a few fixed choices (`choices`, up to four
  drawn as segments; `allow_all = false` always picks one); a stat card compares with the previous period
  (`compare_previous`, `lower_is_better`, `change_in_points` for a rate); a click on a chart's bar, point or slice, on a
  list's line or on a bars row opens the rows behind it (`open`, a route filled from what was clicked, the filters
  added); a filter reaches an endpoint's parameter of its item's name. Everything edited in the dashboard and card
  editors.
- **An endpoint read by a dashboard speaks the dictionary.** Read without a screen, an endpoint's columns that the
  connector's dictionary names take their entry (label in the reader's language, format, list): a chart's legend and a
  list's columns read as on a screen. A chart's colours may be the theme's by name (`green`, `orange`…), and a bars
  widget draws its bars with a gradient, as a chart does.
- **A link can give a month.** `<COLUMN>_month=2026-04` opens a screen on that whole month (a chart's bar per month).
- **A list card can show its total** (`total`, `total_tone`): a work queue's size in its heading, coloured when not
  zero. A chart's click fills its route from the whole clicked row (a week's last day as well as its first).
- **A dashboard can hold a pivot.** The `pivot` widget shows its query's rows as the Data Explorer's pivot: the
  `dimensions` as a foldable hierarchy with subtotals, a `column` spread across, the `measures` to choose among, each
  value's share (`percent`), a total row and Excel. A bars widget may colour each bar from a column (`tone_column`).
  Both edited in the card editor.
- **A screen can be a list, the nomaflow way: the rows view.** A screen's `rows` (designer → Views) draws its rows as
  nomaflow draws its jobs: folding groups under one or two columns, each row its title over a mono line, chosen columns
  as text or coloured tags, and the row actions that have an `icon` as buttons at its end (the others in the row's
  menu); a click on the title opens the record. Search, filters and the toolbar stay; the Table view is one click
  away. Dates read in the reader's time zone there and in the reader view.
- Fixed: a role given a screen's menu entry could not read the screen's counted groups (its chips stayed away), nor
  the dictionary entries of the choices at its top; its actions on several rows were not counted among what changing
  the entry gives. All three now follow the entry (read for the chips and choices, change for the actions).

- **The reader view is drawn by the screen's grid.** A screen's reader (`reader`: cards beside the picked record) now sits
  under the grid's own toolbar, as the rows view does: its search, filters, row limit, the screen's toolbar actions and live
  refresh apply to it. The row actions offered on the picked record are buttons above it (an icon when the action has one).
  A new setting, *When a record is picked* (`on_pick`), names a row action run without a word when a card is picked: a
  message is marked read as it is opened. Its conditions and the reader's permissions apply (an action he may not run is
  not offered, so not run). The reader's own search box is gone: the grid's search does the same.
- **What an endpoint says about its list is shown above it.** An API endpoint read by a screen may answer a sentence with
  its rows (its *Message field*, `message_field`): it is now shown in a banner above the list. Examples: a scheduler that is
  off, an inbox that is shared, an account the server does not know.
- **Dates read as a reader reads them** in the reader and rows views: *Today* and *Yesterday* by their word, another day
  as the language writes it (*24 Oct 2026*), with the time when the column has one. The grid keeps its sortable form.
- **Four more row-action icons:** check, trash, open mail, external link.
- **Integrity: a dashboard widget or a chart may read an API endpoint.** A widget reading an endpoint that returns rows was
  reported as a missing query. It now passes, as a screen on that endpoint does. An endpoint without rows, or one that does
  not exist, is still an error, said as such.

- **A page opened from a screen comes back to it.** A screen's action that opens an address of the application in the
  same tab (`open_url` without *new tab*, or the row click's route), when that address is an application's page
  (`/app/<app>/<page>?…`) or a screen (`/screen/<app>/<id>?…`), now opens it in place over the screen, like an in-place
  drill: the bar above it says *Back · the screen › the page*, and Back returns to the screen as it was left (its rows,
  its picked record, its filters). Before, a row action reloaded the whole application and a row click opened another
  tab. Another address opens as before.
- **Integrity: a connector serving an application is in use.** A connector that names the applications it serves
  (`applications`), one of them with a menu, is no longer reported as unused: that application reads it through its own
  functions (a licence server read by a page, for example).

- **Light lists under a picked record.** In the reader view, a record's related lists (its form's list tabs) that are
  read only and hold at most 15 rows are drawn light: no toolbar, no pager, as tall as their rows. A longer list keeps
  the whole grid (search, filters, export) in a box of its own. A grid without its chrome that fits one page no longer
  shows a pager.

- **A prompt's date may default to a day relative to today.** An action's prompt field may say `today`, `today-7` or
  `today+30` as its default: the field opens on that day (a check's first day a week back, for example).

- **Live dashboards.** A dashboard may read every widget again every N seconds (*Read again every*, `refresh_seconds`)
  while it is on screen; a *Live* switch in its bar turns it off, and a hidden tab does not read. A widget may have a
  rhythm of its own on top (a live feed read every 5 seconds on a dashboard read every 30). A figure card may take its
  colour from a column of its row (*Colour from a column*, `tone_column`): red when issues are found, green when all
  runs. A figure card may be *small* (`compact`): consecutive small cards make a strip at their natural height, with a
  smaller figure (a row of health tiles). All are set in the dashboard and widget editors.

- **The editor view: records edited beside their list.** A screen may open on an *Editor view* (`editor`: card title,
  second line, badge, grouping): the rows as cards on the left (*New* at their top when the screen can add), the picked
  record's form on the right, drawn in place, with its Save, Cancel, Delete and Duplicate. Moving to another record with
  edits not saved asks first. The record form's tabs may be drawn as **stages** (*Tabs drawn as stages*): a card each with
  its icon and a line saying what the tab holds (its *Stage line*, `{FIELD}` placeholders filled from the record), in
  order, the picked one below — the look of Liberty's own editors, now for an application's screens. All in the screen
  designer.
- **Names inserted in a text.** A text column may offer names to insert (*Names to insert*, `insert_names`: a dictionary
  lookup): a chooser under the field, the name picked put in braces where the cursor is (`{doc}`) — a message whose
  names are filled later.
- **An answer read in a panel.** A *Notify* step may show its text in a panel (*Read in a panel*, `panel`): a dialog with
  the text laid out as Markdown, for a long answer — what a dry run would do — rather than a passing message.

- **Choices as cards to tick.** A column holding several codes may show its choices as cards in the record form
  (*As cards to tick*, `checklist`): grouped by a column of its lookup (*Cards grouped by*), each with a hint under its
  label (*Card hint*), "n of m ticked" and All / None per group — the way an access editor grants pages and actions.
  In the editor view, a long list of stages fits beside its list (narrower cards, the list narrower too).

- **Several screens as the tabs of one page.** A menu entry of type *page* whose target is `/screens/<app>/<entry>` and
  that names its *Screens* opens them as the tabs of one page (users and roles under one Security entry): each tab the
  screen as a page draws it, kept as it was left when another tab is picked. The entry is shown to whoever may read one
  of its screens, or is given the entry; giving the entry gives its screens. Set in the menu builder.

- **A field says what it is for.** A dictionary item, or a screen column, may carry a help line (*Help*, `help`, with
  its translations `help_l`): the record form says it under the field, on one line, the whole text on a click; the
  column's own wins over the item's. Set in the dictionary builder and the screen designer. A form drawn as stages says
  each stage's line as a card does: a code as its label, a day as it reads (no longer the raw code).

- **A screen that holds one record shows its form alone.** A setting — a few values NomaUBL or an application keeps
  once — no longer needs a grid with its toolbars for a single row: a screen marked *One record* (`single_record`)
  opens on that record's form, saved in place (Save / Cancel under it), read again after the save. Set in the screen
  designer's views.

- **A record form's buttons and lookups read the whole record.** A tab's button with a condition (*Shown when*,
  `visible_when`) is offered only when it holds — it was always offered —, on the record with the form's values over
  it; a list in the form bound to a column the form does not show (its hidden key) is read with that column's value.
  Two endpoints of one name in an API connector are refused when the configuration loads (a call reached only one of
  them, without a word), as a SQL connector refuses two queries of one name. Icons *arrowup* / *arrowdown* for actions.

- **A filter bar's switches line up with its fields.** In a dashboard's filter bar and a screen's top line, a few
  choices shown as a switch are as tall as the period beside them, so their labels and edges are on one line; a switch
  takes its own width (a list keeps its minimum). The shared switch has the height as an option (`Segmented tall`).

- **A screen inside a page can be drawn quietly** (`sdk.Screen light`, page contract version 14): one toolbar line — the
  screen's own buttons (add, bulk edit, its actions) and the search —, the grid's tools (run again, rows read, views,
  filters, group, columns, export, the view switch) folded behind one "⋯" button that unfolds them in place, the "n
  rows · ms" line left out unless it has a warning to give. Every grid inside follows, a form's nested grid too.
  A panel with nothing to say in its heading (no title, badge, step or icon) draws no heading strip.

- **A row's menu appears where the eye is, on the hovered row.** The bordered "⋯" box in its own first column, on every
  row, is gone: a hovered row shows a small bar at the visible left edge of the grid — however far a wide grid is
  scrolled sideways — with "⋮" for the whole menu, then a button for each of its row actions that has an icon (one
  click: move up / down, open…; only those offered on that row). A right-click still opens the menu anywhere on the row.
  Without hover (a touch screen) only the "⋮", faint; at phone width it starts the card's heading as before.
  The menu opens under the "⋮", towards the right; a menu opened by a right-click is kept inside the window (to the
  left or above when it would cross an edge). Its entries say their label only — no longer the action's id as a tooltip, nor
  its kind (chain, navigate…) beside it.

- **A page can show a text as code** (`sdk.CodeEditor`, page contract version 15): Liberty's Monaco editor, themed, with
  line numbers and folding — an XML, a stylesheet, a JSON —, loaded the first time a page draws one.

- **A screen can list its rows by subject, beside them** (`side`): the values of one filter column in groups, each a
  line with its label, its count and a short note (*135 · 26 gaps*); a click lists the rows holding that value, *All*
  lists them all. Its query answers the rows of `facets` (`GROUP`, `GROUP_LABEL`, `VALUE`, `LABEL`, `COUNT`) and
  `NOTE`. Set under the screen's views, beside the counted groups.
- **A grid column says more of its row** — `sub`: another column said under the value, smaller (a label with its help
  under it); `tone_from`: a column of the row giving the value its colour, shown as a tag (a state the query has
  judged, a method); `tags`: a value holding several, comma-separated, shown as a tag each — and an *equals* filter on
  one of them finds the rows holding it. Set in the column's Display settings.
- **A filter on the rows of an endpoint** takes several values on an *equals* (`a,b`: one of them — what a counted
  group ticks), and compares each value of a column holding several.
- **An application added or removed from Liberty → Overview** — each application's card has *Remove the application…* (its
  "…"), and the applications delivered but not installed here (optional, or removed) are listed below with *Add*; the
  page says first what goes or comes, where the data stays and what uses it (`GET /admin/applications`), then starts
  the framework's job and follows it in the shared follow window — no nomaflow needed.
  An application the licence key does not cover is marked *not covered by the licence* and not offered (added, it would
  stay hidden); without a delivery on record (a development checkout) the page says so. Another application's entry
  *about* the one removed (NomaHub's entry managing its pools: `applications` lists it) stays — NomaHub's own.
  The two jobs are the framework's
  (listed under Framework on the Jobs page), a superuser's only (no role gives them,
  `job:*` included): *Add an application* (`liberty-app-add`) takes it from the last delivery (`<config>/.bundled/`,
  no wheel needed), writes what the configuration lacks, reloads, checks its database answers, then runs its install
  jobs one after the other; *Remove an application* (`liberty-app-remove`) takes its menu, screens, models,
  dictionary, connectors, the pools nothing else uses, roles and jobs out — each file kept in its history first —,
  keeps its data (the log says where) and lists the users' roles that still name it. Refused for an application
  another one uses (the log says which). The choice is recorded in `applications.local.toml`.
- **The applications' installer honours it**: an application the delivery declares optional (`applications.toml`)
  is left out of an installation that does not have it, one removed here is not brought back — configuration and
  jobs alike; an installation that has it keeps its upgrades.
- Fix: `import liberty.plugins.invoke` (an application's code, a test) loads on its own in a fresh process — it was
  a circular import with `liberty.jobs`, hidden by the order the server loads things in.
- Liberty → New application (Build, and a button on the Overview): one page that makes an application from nothing,
  in six stages — its name in each language; where its data lives (a new PostgreSQL database created on the server of
  an admin pool, a pool that exists — its database created when missing —, or another database, a new pool with its Test
  connection); its tables, typed, started from a file's header (the types guessed from a few rows, the rows loaded when
  ticked) or read from the database, each column with its label in each language, its type and size, key, required and
  its list (another table, or fixed values); a screen per table (a grid and its record form); its menu, in folders and in
  the order given (who may open it stays Access's: a role may open several applications). Create shows each step as it runs and stops on a failure,
  saying what was done (nothing is undone); then *Open in the Studio*. New routes: `POST /admin/applications/new` (the
  pool, the connector and the menu, each file kept in the history, then a reload) and
  `POST /admin/config/pools/{pool}/create-database`; the scaffold takes a table's structure, lists of values / from a
  table and a table without a screen; a table may be read on a pool alone. The Screen Assistant builds its payload with
  the same code (`services/scaffold.ts`).
- Fix: Pools — a saved PostgreSQL pool has *Create its database…*: the database and account its URL names, with its own
  password, created on the server of an admin pool (*New database…* refused a name a pool already had, and now says so).
- Fix: a switch of choices (`Segmented`, `sdk.ui.Segmented`) is a field's height (32 px) by default, so it lines up with
  the input, list or button beside it (Data Explorer, an application's pages); the Data Explorer's bar is 32 px throughout.

## 7.0.105 — 2026-11-29

- **A job's interface step lists the interfaces for whoever edits jobs.** It read them through a superuser's route: a
  role with `nomaflow:edit` saw an empty list. Its own route now (`GET /admin/jobs/interfaces`), a problem said.
- **An interface a job runs is not deleted.** The studio names the jobs that run it, and the save refuses its removal
  (409) until their steps are gone.
- **The mode *Drop and create anew* is refused on a table Liberty or an application owns** at the save and at the
  preview too, not only at the run.
- **Interfaces:** their application, their name in the other languages, the rows written per batch and a text
  column's size when the table is created are set in the studio (they were only in `interfaces.toml`); the studio's
  list groups the interfaces by application. A run's figures are written in the reader's language (3,4 s).
- **A table's Structure works on the database picked** when the connector serves several (the check, the apply, the
  read and the file load); an upgrade still applies the structure to each of them.
- **Databases:** the drop is not offered for PostgreSQL's own databases (postgres, template0, template1); its message
  says *Administer → Pools* and one pool or several as it is.
- **`--any-framework` reaches the apps installer from every way in:** `./install-apps.sh` and `./liberty upgrade
  --apps` (Docker), `liberty-ops upgrade --apps` (Python). When `install-apps.sh` has to fall back to the plain Python
  image, the bundle's minimum framework is now checked against the image tag the platform runs (when it names a
  version).
- French: an interface's labels reworded (*Une requête SQL saisie*, *Condition de jointure*, *Mode d'écriture* and its
  choices, the new interface's prompt), and *Lecture arrêtée après…* for a stopped read.

## 7.0.104 — 2026-11-29

- **Databases, in Liberty Next → Operate.** The analysis of the PostgreSQL databases the pools point at — size and
  growth, largest tables, autovacuum, connections, the jobs of the last days, and what a rule says of each — is a
  page of the framework (`GET /admin/databases`, `liberty.databases`), on every installation; it was the nomaflow
  application's "Liberty databases". Its daily snapshot is the framework's own job `liberty-databases-snapshot`; the
  history already taken is kept (same table). A **Backup** button per database downloads a `pg_dump` of it (custom
  format, `GET /admin/databases/{pool}/backup`), where the server has `pg_dump`; in the Docker image `./liberty backup`
  stays the way. A **Drop** button drops a database from its server, its name typed to confirm, the sessions on it
  ended (`POST /admin/databases/{pool}/drop`); its accounts and its pools are kept. Liberty's own databases — those of
  the `default` pool and of the accounts, the job history, the notifications and the change packages — are never
  offered, and the server refuses them.
- **A new database from Settings → Pools.** *New database…* creates, on a PostgreSQL server reached through an
  existing pool, the database, its owner account and, if asked, a read-only account (connect, read every table, the
  tables to come included), then adds the pool to the draft with its password encrypted
  (`POST /admin/config/pools/create-database`, `liberty.connectors.provision`). An existing account or database is
  kept, its password set.
- **A table declared in the configuration.** A table of a connector may carry its `structure` (columns: type, size,
  key, required, default, dictionary item; indexes), edited in the table's new *Structure* stage: *Check* says what
  the database lacks, *Apply* creates the table or adds what is missing — a column, a wider size, an optional column,
  an index — and refuses, saying why, what would lose data (a narrower column, a type changed, a key changed); a column
  the database has and the structure does not is kept. *Read from the database* fills the structure from a table that
  exists. `liberty-admin migrate` (and so `liberty-ops upgrade`) applies the declared tables too. A file (xlsx / csv)
  can be loaded into the table from the same stage: all its rows or none. A table an application owns — declared in
  its models (`plugins/<app>/db`, nomasx1 / nomajde) — shows those columns there, read-only, with the application
  named: its upgrade changes them (`GET /admin/config/tables/owned`, `liberty.app_schemas`).
- **A long query can be stopped.** A data screen's read shows a *Stop* button while it runs; closing the tab or leaving
  the page stops it too: the server now cancels the query in the database when the browser goes away (it ran on
  before, until its end).
- **Interfaces: a small ETL in Liberty Next → Build.** An interface reads a source — a table with its joins, the
  columns and rows to take, or a query of one's own — from one pool, transforms each column by a rule or not at all
  (trim, case, fixed value, default, columns joined, part of a text, replace, values mapped, JD Edwards date, implied
  decimals, number or date from text) and writes it to a table of another pool: added, replacing its rows, merged on
  keys — in one transaction, the table created from the mapping when it is missing — or dropped and created anew at
  each run (never one of Liberty's own tables nor one an application's models declare). A table is picked by its schema —
  the pool's own `#SCHEMA.<KEY>#` first, so a JD Edwards interface follows the environment as a query does — with what
  a connector on the pool says of it; the source's columns are offered as soon as it is complete, and *Auto map* pairs
  the columns of the same name. Each value is written as its column takes it (a number into a text column as its
  text; a text kept as read, leading spaces included); a table created for a plain copy takes its column types from
  the rows read. The studio draws it as a flow
  (source → joins → transform → target), previews the transformed rows without writing, and runs it
  (`interfaces.toml`, `[interfaces] config_path`; `/admin/config/interfaces/parsed`, `/admin/interfaces/preview|run`;
  `liberty.etl.interfaces`). A nomaflow job runs interfaces on a schedule with the new step type **interface**.
- **The Jobs page lists a job under the application it names.** Its *Applications* field now decides; the tags and
  the id's prefix only when it names none (a job given an application after its creation stayed under Framework).

## 7.0.103 — 2026-11-29

- **A table reloaded by a job is analysed at once (PostgreSQL).** `liberty.etl.copy_query_to_table` — the bulk copy
  of the collection steps — runs `ANALYZE` on its target after loading it. Until autovacuum got to it, the next step
  was planned on the counts of before (a table emptied then refilled looked empty), and a join could run for minutes;
  cancelling and starting again "fixed" it because autovacuum had passed in between. The same for the statements
  that fill a table inside the database (`liberty.etl.run_query`, an `INSERT … SELECT`: the security rights, the
  segregation of duties, the menus): after an insert, the table is analysed when the planner believes it empty
  (truncated, never analysed) or the insert alone outgrows what it believes — once when a step refills a table role by
  role, not at each role.

## 7.0.102 — 2026-11-29

- **`./liberty upgrade` keeps one rollback image.** Each upgrade tagged the image that ran before it
  (`rollback-<stamp>`) and never removed the older ones: a server upgraded every week filled its disk with them, and
  an upgrade then failed to pull. Only the newest stays — the one `./liberty rollback` goes back to.
- **`liberty-admin migrate` (and so every upgrade) repairs an application's schema even when no revision is
  pending.** It skipped the application then; but a revision recorded without having run (a database brought over
  from v1, a `--stamp` past what really ran) left its table missing for good — *relation "jde_sec_rows" does not
  exist*. The application's upgrade now always runs: it creates a table it lacks and adds a column a table lacks, and
  does nothing on a database in step (said "up-to-date", nothing journaled).
- **`liberty-ops status`: a `/ready` answered by a page says it in one line** — its HTTP code and title ("an HTML page:
  not this server's answer"), not the whole page (a proxy's, Squid's error page filled the screen).

## 7.0.101 — 2026-11-29

- **A cloned job does not run with the original.** Its schedules stayed with the copy, and a schedule fires whether
  the job is enabled or not: the copy ran at the same time as the job it came from. A clone now has no schedule.
- **Deleting a preset deletes the schedules that run with it**, and the confirmation names them. They used to stay,
  naming a preset the job no longer had, and the job could no longer be saved.
- **Schedule a job: "Only when started by hand" is no longer offered.** A schedule says when the job runs; that
  choice could not be saved. A job run only by hand is a job without a schedule.
- **The licence usage report job stays the framework's own.** The jobs editor lists it with the others, and saving
  any job wrote it into `jobs.toml`, a copy that then outlived the framework's definition. It is written only when it
  was changed (paused, its schedule moved…).
- **The SQL steps follow the environment.** A `sql_query` or `sql_copy` step whose connector runs on several
  databases now runs in the environment the job runs in (the job's, the one picked by whoever started the run) when it
  is one of the connector's pools, as a function's connectors already did; they used to run on the connector's
  default database whatever the job said. A step's own `pool` still wins.
- **`sql_copy`: a schema as the pool names it.** `schema = "#SCHEMA.CTL#"` is the pool's name for it, instead of
  one installation's name written in the job.
- **A read-only record is titled "View", not "Edit".**
- Help texts brought up to date: what an application upgrade keeps of a job, the jobs search (the name too), the
  dashboard's pause button (all of a job's schedules).
- **Cutover plans: a comment on a task during a run.** The comparison of the runs lists the tasks' comments as
  lessons, but the live board had nowhere to write one: each task of the run now has its comment, written while the
  run is on. A comment alone leaves who did the task as it was.
- **Cutover plans: a template's card names a data migration once**, not once per object.
- **A report that refuses says why.** A report's own refusal (no application picked, a value it cannot use) is
  answered with its sentence (422), not "report failed: ValueError: …".
- The job editor's environment help names the SQL steps.
- **A schedule that would start without a required parameter is refused.** A switched-on schedule whose run leaves
  a required parameter (`user_params` with `required`) empty — from the job, the step, its preset and its own values
  — failed at each fire. The save, the switch that resumes it and the *Schedule a job* dialog now say which; a
  switched-off one is saved as it is, and a file saved before still loads.
- French: Nomaflow says *tâche* (no more *job* / *traitement*) and *préréglage*, its statuses agree with it; the next
  runs are dated in the reader's language; *Schedule a job* names the jobs in it; the cutover durations (*j*) and the
  live board's wording; the *Pool* label of the environment picker is translated.

## 7.0.100 — 2026-11-29

- **Run with parameters: a ticked application runs alone.** A job whose saved value was not one of the choices
  (`apps_id = 1` on an install whose applications are 10 and 11) kept that value hidden in the selection: ticking
  application 10 sent `[10, 1]`, and the job ran for 10, then failed for 1. A value that has no box is no longer
  counted nor sent once something is ticked.
- **Saving Administer → App no longer switches the accounts to the file.** On an install whose accounts backend comes
  from the environment (`LIBERTY_AUTH_BACKEND=db`, no `[auth] backend` in `app.toml` — a pip / pipx install), the App
  page showed the default `toml`; saving it (the licence, say) wrote `backend = "toml"` into `app.toml`, which wins over
  the environment: at the next reload every account was read from an empty `auth.toml` and nobody could sign in. The
  page now shows the backend in force, the environment's included, and a save keeps it.
- **Cutover plans: a new timeline.** Each section a heading with its span as a capped bar and how many of its tasks
  are done; each task a bar — done, the part in progress, what is still to do (review and failed in their colour) —
  with its duration and its owner (or team) as initials; the links to what a task waits for as right-angle arrows; a
  milestone as a diamond with its moment; the days as bands under an axis in the browser's clock; *now* as a dashed
  line and the end the plan must reach, what runs past it shaded; a legend. *Highlight the critical path* dims the
  rest. Narrower / Fit / Wider change the scale (remembered); a bar opens its task.
- **`liberty-ops backup` / `upgrade` no longer stop on a password prompt.** On a PostgreSQL install the backup ran
  `pg_dump` with the default pool's url, which never holds the password (it is kept apart, encrypted): `pg_dump`
  asked for it and the upgrade waited. The backup now hands the pool's password over (decrypted with the master key)
  and `pg_dump` never prompts — a wrong password fails the backup with its message instead.

## 7.0.99 — 2026-11-29

- **The framework alone opens on its own workspace.** With no application installed (a pip / pipx install before the
  licensed apps, a framework-only install), a superuser saw an empty menu: the workspace picker shows only with two
  choices, and the first pick went to an application. It now opens the Liberty Next workspace (Overview, Build,
  Administer…), where the licence, the pools and the access are set.
- **`liberty-ops status` behind a proxy.** The `/ready` check went through the shell's `http_proxy` when `no_proxy`
  did not name `127.0.0.1` — the proxy's error page was shown as *NOT READY*. It never uses a proxy now.

## 7.0.98 — 2026-11-28

- **A pip / pipx install works from its environment alone.** The install page could not work: the server read
  `LIBERTY_JWT_SECRET` / `LIBERTY_MASTER_KEY` only through `${…}` lines of an `app.toml` such an install does not
  have, so `init-db` started with no signing key and no master key and left the `default` pool empty
  (*Unknown pool 'default'*). The server now takes `LIBERTY_JWT_SECRET`, `LIBERTY_MASTER_KEY`,
  `LIBERTY_LICENSE_KEY`, `ANTHROPIC_API_KEY` and `LIBERTY_AUTH_BACKEND` (`db` = the accounts in the database) from the
  environment (or a `NAME_FILE`) when `app.toml` does not set them; a value `app.toml` sets still wins.
- **`init-db` no longer needs the applications.** It creates `connectors.toml` with the `default` pool when the file
  is not there yet — a framework without applications installs on its own; `liberty-apps install` afterwards adds its
  connectors and keeps that pool. The run that wrote the pool no longer stops on *pool registry is closed*.

## 7.0.97 — 2026-11-28

- **A pip / pipx install has its web interface.** The PyPI package held the server but not the built interface: a
  Python install answered the API and `/ready`, but `http://<host>:8000/` showed `{"detail": "Not Found"}` — no
  sign-in page, no screens. The release now builds the interface into the package (`liberty/static`), and the server
  serves it when there is no `frontend/dist` beside its working directory. Every install and every
  `liberty-ops upgrade` serves the interface of its own version. Docker and a source checkout are unchanged (their
  `frontend/dist` still wins). The release refuses a package without it.

## 7.0.96 — 2026-11-28

- **Cutover plans: the go-live of an upgrade or a project, task by task — planned, rehearsed, run live.** A new page,
  `/cutover/<app>`, opened by a menu entry of type page: who may open it reads the application's plans
  (`cutover:<app>`), who may change it changes and runs them (`cutover:<app>:change`).
  - A plan is made from one of the templates the application ships (`plugins/<app>/cutover/*.toml`) or empty, then is
    its own: phases before the go-live, in its window, after it; sections and tasks in English and French, each with a
    team, an owner, a kind (manual, check, job, go / no-go), minutes, what it waits for, a due date, a status.
  - The window is computed from T0: when each task starts and ends, the critical path, whether the plan fits the time
    it must end by. Overview (figures, phases, teams, what needs attention, what comes next), tasks (searched,
    filtered, changed beside), timeline, and the plan as an Excel runbook.
  - Runs: a rehearsal on a lower environment, then the go-live. A run copies the window's tasks and is followed live:
    the clock, ahead or behind, the end expected from the real durations, what may start, Start / Done / Failed /
    Review / Skip, notes and the log. When a task is done, the owners of the tasks it frees are notified (the inbox, a
    mail) when they are Liberty users. Runs are compared with the plan phase by phase, with the lessons; a run's real
    durations can become the plan's.
  - Kept on the framework's pool, per application and environment (the database picked).
  - Sample plans for a demonstration or a test: the job step `liberty.cutover.samples:j_sample_plans` (`app`) makes one
    plan per template of the application, its go-live two weeks ahead, the past-due preparation done and a rehearsal
    under way; run again, it replaces its sample plans only.

## 7.0.95 — 2026-11-28

- **Jobs: a name and a category.** A job was listed by its id followed by a long description, in one flat group per
  application. A job now has a short **name** (per language) and a **category**: the Jobs page shows, inside each
  application, the categories in order — Daily work, Data loads, Analyses, Reports, Monitoring, Tools,
  Installation and maintenance, Demonstration — then each job by its name, its id under it. *Installation and
  maintenance* and *Demonstration* open closed; a search or a filter shows what it finds whatever is closed. Both
  fields are in the job editor (the category is picked from the list, or typed for one of your own; the name has
  its translations); a job without a name is listed by its id, a job without a category under *Other*. The page a
  user runs a job from shows the name too.
- **Kept answers for every environment.** An answer is kept per environment since 7.0.94, but the job step that
  prepares them (`liberty.kept:j_keep`) kept the one of its run only: a page opened on another database read
  everything again. The step takes `every_pool_of = "<connector>"` and then keeps one answer for each database of
  that connector; an environment that cannot be read is said and the others are kept. A run that has its own
  environment keeps that one. The connector's main database is always kept as a page asks for it — a job whose
  environment named the main database by its name used to keep an answer no page found.
- **A schedule is a thing of its own.** A job ran on its own schedule (switched on by its *Enabled* tick) and on
  the schedule of each of its presets: a preset was both a set of parameters and a schedule, and a second schedule
  meant a preset or a copy of the job. A job now has **schedules**, each with a **name**, the **preset** it runs
  with (or the job as it is), its own values of the job's **shared parameters**, its **environment**, when it runs
  and whether it is **active** — as many as needed (*Production nightly*, *Test weekly*), no copy. A preset is only
  a set of values and steps, picked by its name by hand, from a menu entry or by a schedule.
  - **Schedule a job**, one dialog: from the Schedule page (each line opens its schedule), from the *when* column
    of the Jobs page (its existing schedules), from the calendar button of each job line (a new one, the job
    already picked), and from the job editor's new *Schedules* section. The job editor loses its Schedule and
    Enabled fields; the Jobs page shows when each job runs instead of an Enabled switch.
  - The presets of the job editor fold to one line each — the name and what it changes —, opened on a click.
  - **Nothing to redo on an installation.** A jobs file written before is read as it was: a job's own schedule
    becomes a schedule named after the job (switched off when the job was), a scheduled preset a schedule of the
    same name that runs with it. The run history, the missed-schedule and deadline checks, the upgrade merge (the
    schedules stay the installation's own) and a deployment package's import follow the schedules.
- **`:LIBERTY_POOL` in a query.** An application that keeps rows of its own per environment of another connector
  (a history of the system it reads) names this bind in its queries: the server sets it to the environment picked
  on the page — blank for the main database — whatever the caller sends for it.
- **A dropdown opened before its list arrived says it is loading.** The spinner was on the closed field only: opened
  early, a long list showed an empty panel until it came, as if nothing would.
- **"Open as a table" is a real table.** The list a dropdown opens as a table had the dropdown's own search and
  chips, and nothing more. It is now drawn with the app's shared grid: a filter per column (a pick list of values
  for a column the dropdown offers chips for), sorting by a heading, grouping, the columns shown, paging.
- **A job's parameter can list the databases or the connectors.** Two more sources for the choices a user picks
  from when running a job (job editor → *What the user may set when starting it*): **The databases** (every pool, or those a connector
  runs on) and **The connectors** (every one, or only the SQL or the API ones).

## 7.0.94 — 2026-11-28

- **An application's pages follow the pool picked.** A connector that runs on several databases (one per
  environment) was followed by the screens' queries and by the API connectors, not by the applications' functions:
  a page read the connector's main database whatever was picked. A function is now handed each such connector
  bound to the pool picked on the page (or named by the job step); a pool that is not one of the connector's
  leaves it on its main database. An answer kept for a page is kept per pool, and an open page starts again when
  another pool is picked. The Data Explorer and the reports follow the pool picked too. A page can ask which pool
  is picked (`sdk.pool()`, page contract version 10), to keep apart what it holds in the browser.
- **An API connector with several servers follows the main database.** With no pool picked, the SQL connectors read
  their main database while an API connector with one server per environment called its own server — another
  environment when its `pool` was not that main database. It now calls the server of the SQL side's main
  database; the log says so at start when the two differ.
- **A job has its environment.** The function, report and API steps of a job work on the step's own pool when it
  names one, else on the job's (**Environment**, new on the job), else on the pool picked on the page the job was
  started from; a scheduled run with none of these reads each connector's main database, as before. A job is
  copied for a second environment by setting that one field, instead of each step's. The run history says which
  environment each run was for (in the list and in the run's detail).
- **The pool list names the main database.** The first choice read "Default" and the main database appeared a
  second time under its name; it is now listed once, under its name.
- **An apps upgrade keeps a connector's databases.** *Database* and *Other databases* of a SQL connector are the
  installation's choice, like the pools themselves: an upgrade of the applications (`--force-config` included, or
  the first one after 7.0.58) refreshed the connector and put the shipped database back, dropping the others.

## 7.0.93 — 2026-11-27

- **A schema name the database need not define.** A connector can declare a schema name as optional
  (*Optional schema names*, `schema_defaults`: `UDO_SEC = "SY"`): `#SCHEMA.UDO_SEC#` is then the pool's `UDO_SEC`
  when the pool sets one, and its `SY` otherwise — the database links follow the same rule. For a table that sits
  in its usual library on most installations and elsewhere on a few: the queries name it once, and only the
  installation that differs adds a line to its pool.

## 7.0.92 — 2026-11-27

- **A screen's heading is the screen's.** The title of a data screen came from the description of the query's table
  in the connector; it is now the screen's own description, in the user's language, and the query's only when the
  screen has none.
- **The function picker offers the framework's own function.** `liberty.kept:j_keep` — the job step that keeps a
  page's answer — is listed with the applications' functions, and no longer flagged "check the name" once typed.

- **Writes and filters on SQL Server and Db2.** Before a write, empty values become a blank or a zero for the
  columns that refuse NULL, and a value is padded to a fixed-width column: the column types were read from Oracle's
  catalogue whatever the database, so on SQL Server or Db2 this was skipped with a warning. Each database is now
  asked through its own catalogue (a SQL Server table named with its database included); Oracle is asked the very
  statement it always was. A *contains* / *starts with* / *ends with* filter on a column is written for SQL Server
  its own way (it joins text with `CONCAT`); nothing changes for the other databases.
- **The Data Explorer on SQL Server and Db2.** A model whose data is on SQL Server or Db2 failed on a text filter
  (*contains*, *starts with*, *ends with*), on a calculated field that joins texts, counts days or reads the year,
  month or day of a JD Edwards date, and on *Test* of a calculated field. Each is now written the way that
  database takes it; on SQL Server a page of rows also puts the empty values where the other databases put them,
  so a page holds the same rows everywhere. For Oracle, PostgreSQL and SQLite nothing else changes than the next
  point. One thing differs by nature: on SQL Server `length()` of a fixed-width column counts the text without its
  trailing blanks (Oracle and Db2 count the column's width).
- **A JD Edwards date left blank is no date.** A calculated field that read the year, month or day of a JD Edwards
  date, or counted days from one, made Oracle (and PostgreSQL) refuse the whole request as soon as one row had the
  date blank (0). On every database such a row now simply has no value there.

## 7.0.91 — 2026-11-27

- **Licence: one application, another, or all.** A licence key may name the applications it covers (its `apps`
  list — what a plan of the licence tool sells); a key that names none covers every one, as before. An application
  the key does not cover is no longer only "not loaded": nothing of it is offered — its menu, its pages, its
  functions (run by name: refused with "the licence does not cover the application"), its jobs, its Explorer
  models, its predefined roles, its assistant tools, and the entries of another application's menu that open one of
  its pages. Two settings say what belongs to what. A connector has **Serves the applications** (`applications`): a
  connector that is a part of an application (its services, a second database) follows that application's licence,
  and a licensed application whose data another one reads stays loaded for it, without being offered itself. A job
  has **Applications**: it is listed, scheduled and run when the licence covers one of them; a job that names none
  is always offered. A licence change moves the jobs at once. The technical dashboard shows the plan and the
  applications covered.

- **A form's opening actions run again on Duplicate.** *Duplicate* turns the record into a new one in the same
  form; the actions set to run when the form opens (`on_load`) now run for that copy too — so a value they fetch for a
  new record (an identifier asked of another system) is fetched again instead of being left blank. And when the
  form opens on an existing record, those actions now see that record's values from the start: an action that tests
  whether a field is empty no longer answers yes on a record being edited.

- **Lists: a long one opens as a table, and a parameter can have one.** Every dropdown whose list is long (40 lines
  or more) or has several columns now ends with *Open as a table*: a dialog with the code, the description and each
  column under its heading, the same search and filter chips, and room to read — on every screen, form, filter and
  application page, with nothing to configure. And a declared **parameter** of a query or of an endpoint can name a
  **lookup of the dictionary**: where the parameter is filled — a screen's parameter form, the HTTP runner, a test
  step — its value is picked in that list instead of typed, with the lookup's columns and filters. *What narrows the
  list* binds a parameter of the lookup's query to another parameter (the UDOs of the kind picked, the columns of the
  table picked) or to a fixed value; the list waits for the parameter it depends on. A value that is not in the list
  can still be typed (a captured value in a test). Set in the endpoint editor's parameter card (*List to pick in*,
  *Connector of the lookup*, *What narrows the list*), and on a query's parameters.

- **Licence usage report: an upgrade no longer looks like a new installation.** Where the accounts are kept in a file
  (the default), the report identified the installation by its host name — in a container, the container's id, which
  changes each time it is recreated. The licence tool therefore listed a new environment after every upgrade. The
  installation now keeps its own identity in a file next to the accounts file (`.installation`) and reports that. It
  changes one last time at this upgrade; the earlier lines can be deleted in the licence tool.

- **The Liberty overview opens faster.** Its integrity figures looked for unused queries by reading the whole
  configuration again for each query — over a second on a full installation with a fast processor, several on a small
  server. The configuration is now read once for all of them: about a tenth of a second for the same answer. *Find
  usages* and the Integrity page use the same reading and say exactly what they said before.

- **Lookups: a dropdown can hide an unreadable code.** A lookup whose value is a generated identifier (a JD Edwards
  task id) listed that identifier first, in a wide column, with the name cut off beside it. The lookup's new setting
  *Hide the code* (Dictionary → Lookups) lists the label and the extra columns only, in the label's order — in the
  record form, the grid's edit cells and the filters — and the grid starts with the code column hidden (it stays in
  the column chooser and in an export of all columns). The value saved is unchanged.

- **Menus: a page can name the screens it works through.** A page an application ships may read and save through a
  screen's own queries. Its menu entry can now list those screens (*Screens the page works through*, under Advanced):
  whoever is given the entry is given what the screens need — read, and change with the entry's change grant — the
  screens count as reached from the menu, *Find usages* lists the entry, and the integrity check says a screen that
  does not exist.

- **Application pages: a screen's record form can be opened from a page.** The page contract (now version 8) gains
  `sdk.Record`: a page adds or changes a record through a screen's own form — its fields, its rules per value, its
  lookups, its defaults, its save — without sending the user to the screen:
  `<Record app screen mode="add" values={…} onClose onSaved />`.

- **Import: a row's list of values is its own.** The import's check asked for a column's whole list of values when the
  list is narrowed by other columns of the row (a child task by its view and its parent): on a large table the check
  never ended. A result column now says what narrows its own lookup (`lookup_param_binds`), and the check asks for each
  row's list — as the form does.

- **Integrity: a connector that serves, or that the tests call, is not "unused".** An API connector nothing of the
  configuration names was reported as unused even when one of its endpoints is served by a function or a shared action
  (it is there to be called from outside) or when a test suite calls it. Both now count as a use.

- **Application pages: the screens' import, an Excel workbook, the grid's own buttons** (page contract version 9).
  `sdk.Import` opens the data screens' import dialog from a page, for one screen or several (a workbook with a sheet
  per screen): same modes, same check against the rules then the database, each row saved through its screen.
  `sdk.workbook(name, sheets)` gives the user an Excel file of several sheets. `sdk.Grid` gains `toolbarEnd` (buttons
  at the end of its toolbar) and `noExport` (the page gives its own export).

- **After an upgrade, a browser no longer keeps the old application.** The application's entry page was served without
  telling the browser to ask for it again, so a browser could go on running the previous version against the upgraded
  server for hours — a new button doing nothing, or doing what it did before. The entry page is now always re-checked;
  the build's own files keep their caching.

- **Image: the Db2 driver is 3.2.8.** IBM's driver 3.2.9, which the image was built with, is no longer on PyPI; the
  image now installs 3.2.8.

## 7.0.90 — 2026-11-25

- **Pools: *Test connection* works on an LDAP directory.** The test answered *required argument is not an integer*
  before the directory was even asked: the waiting time was handed to the LDAP client as a decimal number, which it
  refuses. It is now given in whole seconds.

## 7.0.89 — 2026-11-24

- **Cards no longer disappear on a long page.** On a page listing many cards (Performance, a review, a dashboard), some browsers
  left cards as empty bands that came and went while scrolling. Each card carried a background blur, which made it a
  graphics layer of its own; the blur showed nothing on the page's plain background, so it is removed.

## 7.0.88 — 2026-11-24

- **A page that reads a lot opens at once: the server keeps its answer.** Some pages an application ships read a whole
  platform or every user and every rule before they can draw, and what they show changes when a collection runs, not
  while one looks. The function behind such a page may now be asked for its **kept answer**: what it answered before
  comes back at once, with the moment it was computed — which the page shows, so an old figure is never taken for the
  present — and the page's *Read again* computes anew, however long, and replaces it for everybody. A job prepares it:
  the step `liberty.kept:j_keep` (`function = "module:j_function"`, the function's parameters next to it,
  `langs = "en,fr"` for one answer per language) runs the function and keeps what it answers, so the first person to
  open the page after the night's collection does not wait. An answer is kept per function, parameters **and data
  scope**: what a user with a row-level scope computed is never given to another scope, and a job's answer goes to the
  users who have none. The permission on the function is checked before anything is read. For the applications' pages:
  `sdk.callKept(fn, params, refresh?)` (page contract version 7); for anything else, `kept: "use" | "refresh"` on
  `POST /api/plugins/run`. One table, `ly2_kept_answer`, created at start-up next to the accounts.
- A pool on Db2 or an IBM i is named `db2` / `ibmi` everywhere: once connected, the pool took the name IBM's driver
  gives itself (`ibm_db_sa`, `sqlalchemy_ibmi`), so a query written with a variant per database under `db2` or `ibmi`
  fell back to its default text. **Not run against a Db2 or an IBM i: checked on the names alone.**
- Monitoring → Direct: a pool's *Overflow* is never negative (a pool with fewer connections open than its size showed
  `-4/0`).
- Settings → Pools: the kinds that are not a product's name (*LDAP directory*, *HTTP server*) are in French too.

## 7.0.87 — 2026-11-23

- **A pool may point at SQL Server, Db2 and an IBM i (AS/400).** Liberty opened its pools through drivers that speak
  asyncio only, which neither IBM's Db2 driver nor the plain SQL Server one does. A pool whose driver does not is now
  run in threads behind the same interface — what the *thick* Oracle pools already ran on — so queries, screens, jobs
  and the applications read it like any other pool; a driver that speaks both ways (Oracle's, PostgreSQL's) keeps its
  asyncio path. The image carries the SQL Server driver, and the Db2 one on amd64 only (IBM publishes none for arm64 Linux); elsewhere they are optional: `pip install 'liberty-next[mssql]'` (SQL Server,
  `mssql+pymssql://` — nothing else to install), `liberty-next[db2]` (Db2 for Linux / UNIX / Windows, `db2+ibm_db://`
  — IBM's driver has no wheel for arm64 Linux), `liberty-next[ibmi]` (Db2 for i, `ibmi://` — through ODBC: it also
  needs unixODBC and IBM's *IBM i Access ODBC Driver* on the server). A pool whose driver is missing says which of the
  three to install instead of a bare import error. Checked on a SQL Server 2022 and a Db2 12.1 run locally; **no IBM i
  was at hand: the `ibmi` path is not tested.**
- The image always takes the system packages' latest security fixes: the build step that upgrades them was kept from the
  build cache, so a fix Debian published after that cache was made was missing (the release's image scan refused it).
- Settings → Pools: *SQL Server* starts from the driver that needs nothing installed (`mssql+pymssql`; the ODBC one is
  still offered), and *Db2* and *Db2 for i (IBM i, AS/400)* are kinds of database of their own, with their usual port.
  *Test connection* asks Db2 the one statement it accepts (`SELECT 1` has no meaning there).

## 7.0.86 — 2026-11-23

- **Docker install: the administrator's password is given whenever the install creates the account.** The end of
  `./install.sh` showed the password only when that same run had written the `.env`. With an `.env` already there and
  no account yet — `./install.sh prepare` first, a first run stopped before the stack started, data volumes removed by
  hand — it said *password unchanged from the original install*, while the server had just created `admin` with a
  password of its own, written only in the container's log (and lost when the applications' install recreates the
  container). The install now reads what the server did: an account created by this run is shown with its password,
  whoever chose it; an account that was already there is said to be so, with the command that sets a new password —
  and a password is no longer shown for an account this run did not create.
- **Opening the application no longer waits for the fonts.** The page asked Google Fonts for its fonts in a way that
  held everything — nothing drawn, the application not started — until the answer. On a network that lets the browser
  reach Liberty but not the internet, and stays silent instead of refusing, the page stayed blank for as long as the
  browser waited, at each opening: measured, 15 s of silence was 15 s before the sign-in page. The fonts are now asked
  for beside the page: it shows at once in the system font and takes its own when — and if — it arrives.

## 7.0.85 — 2026-11-22

- **PostgreSQL: Liberty's own connections no longer compile their queries (JIT).** PostgreSQL compiles a query it
  believes heavy before running it, at every run. On the short queries of screens, searches and dashboards the
  estimate is often wrong and the compilation then costs far more than the query: measured on a search, 145 ms of
  compilation for 4 ms of work — and seconds on a server with one processor. Each PostgreSQL pool now turns it off for
  its own sessions; nothing changes for the database's other users. A pool that wants the database's own setting says
  so (Pools → *Tuning* → *Let PostgreSQL compile queries*). The collections and the jobs run on the same pools: the
  heavy reads measured ran as fast or faster without it.

- **Upgrade of the applications: a menu keeps the shipped order.** A new menu entry was put at the end of its menu,
  and an order that was shipped again was ignored. When nobody moved an entry on the platform, the menu now takes the
  shipment's order: a new entry lands where it was put, the customer's own entries stay after the entry they followed.
  When the operator moved entries, his order is kept as before, and a new entry goes in its folder, after the entry
  it follows in the shipment. `--force-config` takes the shipped order as it takes the rest. The merge report says
  which menus were put in order.

- **Monitoring → Live: no table is cut any more.** The four panels (database pools, connected users, record locks,
  runtime) shared the width in equal parts, and the pools table — five columns — was wider than its quarter: its last
  column was cut. Each panel now takes the room its content needs and they wrap when there is not enough; a pool not
  opened yet says so on one line; a table that is still too wide for a narrow window scrolls inside its panel.

## 7.0.84 — 2026-11-22

- **Configuring without knowing the file behind it** — what a consultant met when building an application:
  - **A configuration that cannot be saved says which object and which field**, in the builders' own words
    (*demo › Screen "Orders" › Column "B" › Kind of field: must be text*), with **Open** to go there; a refused
    save no longer closes the designer or replaces it by the message. Jobs and menus are checked before they
    are sent (a step without what it acts on, an entry that opens nothing, an id used twice).
  - **The generated forms have plain labels** ("Dictionary item", "Kind of field", "History table") and one
    short sentence of help, the longer explanation behind *more*.
  - **A column's *Kind of field* is one choice in plain words** ("A yes / no box", "A list read from a table",
    "A number given automatically"…) with only the field that kind needs; *a list read from a table* is made
    in one step from the column.
  - **Settings that had no field now have one**: a menu entry's fixed values, the application's name, an API
    connector's home per role and licence, a service's questions and its inputs' labels, a dashboard filter's
    opening value, chart options, an Explorer entity read from a table, a model's heading and what it delivers,
    a step's timeout / default / environment, a job's log level, presets (rename, change, delete), a rule's
    action values, a report's formats, PDF settings and parameter choices, a test suite's name, a post-apply
    step's values, a screen's own assistant headings.
  - **Editors name things by their label**; a new screen, dashboard or service is given a name and its id is
    made from it; step kinds, modes and events are said in words; the role panel saves from the page header and
    asks before unsaved changes are lost.
  - **Jobs: tables, time zone and recipients are picked**, and a schedule is said in words (every N minutes or
    hours, chosen days at a time, once a month). **Services: a step picks its values** from the inputs and from
    what earlier steps returned.

- **A record opened by clicking a row is the one clicked**: its key is matched exactly. It could open — and
  save — another record whose key contained the first.

- **Jobs: saving a job no longer fails when another job of the file carries shared step settings.** **Reports:
  a template with a parameter can be saved** (it answered an error).

- **Jobs: a *notify* step sends to the inbox and by e-mail only.** It also accepted an "action" channel that did
  nothing there (it is a notification rule's: it runs the rule's query or endpoint). A job that must call an
  endpoint has its own step for it.

- **Tests of an application: a first case from an endpoint.** *Case from an endpoint* on the Tests page asks
  which endpoint and prepares the case: a step calling it with the example values of its variables, expecting
  what it answers now (at least one row, or the values it holds). An endpoint that changes data is not called:
  its case comes marked as writing. Nothing is saved until you save the suite.

- **Unsaved changes are no longer lost without a word.** A page that holds edits not yet saved — every Settings
  builder and editor window, a job being edited, a data grid in bulk edit, an open record form — now tells the
  shell, which asks before what would lose them: **closing the tab**, **closing every tab**, **switching the
  language** (every open page is drawn again), and the **browser** itself asks before a reload or a closed
  window. Nothing is asked when nothing is unsaved. **Moving to another page asks nothing either, because
  nothing is lost: the page keeps its tab** — also in single-tab mode (`[ui] tabs_multi = false`, where the
  page opened used to replace it) and when the tab cap is reached (the oldest tab with nothing unsaved closes
  instead); an application switch that closes tabs leaves it open too. **A tab that holds unsaved changes
  carries an orange dot**, so the page to come back to is visible. **The job editor is a tab too** (one per job
  edited, *Job · <id>*): going to the list and coming back keeps what was typed, and its *Back* button asks
  before it drops unsaved changes (it used to drop them without a word).
- **A page an application ships tells the assistant what the user is looking at** — the page contract
  (version 4) gains `useAssistantContext(title, facts)`: a title and a few facts in a few words (the object
  open, the tab, a filter — never rows; blank facts are left out, long ones cut, 20 at most). The chat shows
  it as its usual chip, sends it with each question while that page is on screen, and picks the starters the
  application declares for the page (`[ai.<app>.screens.<page>]` in `ai.toml`). So "where is this used?" needs
  no name on a page any more than on a screen.
- **Found by the documentation review, fixed.** The endpoint setting `empty_on` (the refusals that mean "no
  rows") is edited in the endpoint editor, with the other row settings. An Explorer entity on an API endpoint
  with rows is picked in the entity form (the API connectors that have one are listed beside the SQL ones).
  The Studio no longer says "nothing opens" of a screen an Explorer entity opens. The Authentication card of an
  API connector names *Each user as himself* and says when its signing key is missing; `{USER}` is in the
  notify step's list of placeholders.
- **Wording.** What the menu calls a *Service* is called so everywhere (the designer's title, "Served by a
  service" on an endpoint, the package and dependency lists). Strings that stayed in English in a French
  interface are translated: the job states in every list, the retention summary, relative times ("il y a 4
  min", from the interface's language), the Live page's Runtime card, the dependency kinds, a data-scope rule's
  summary, a test run's status, the shared form's own words (add, default, yes / no, the SQL field's
  variants). The hints no longer speak of v1, v2 or internal phases; the hint of a condition says what it
  tests whatever the condition; the events hint points to the Actions stage. French terms aligned (*Concepteur
  d'écran*, *périmètre*, *Modèle du corps*, *point d'accès*, *Paquets de modifications*, the report templates).
  **The sign-in page offers single sign-on only where it is set up**, with a hint meant for the user. An API
  connector's password, token and signing key have the show / hide button the pool's password has.
- **A screen, its tabs and its actions in the user's language.** A screen gains `l` (its label per language:
  the tab, the list of screens) and `description_l` (its heading); an action gains `l` (a row-menu entry, a
  toolbar or tab button, a step of a chain). The server sends each of them already in the language of the
  request (`fr-FR` falls back on `fr`). All three are entered in the designer: the screen's on its first stage
  (*What it is*, under the label and under the description), an action's on its *Translations* tab, a tab's in
  the form builder's *Tab settings* — with the two flags that leave a tab out when a record is added or edited.
  **A dialog tab's translations, which existed in the configuration but were never applied, now are.**
- **Every text given in another language is entered in its builder — none is left to the file.** Three were
  not. **Dashboards**: a dashboard's title and description, a card's texts (label, subtitle, sub line, unit,
  count label, note, a text card's Markdown, and the column to read where a query returns one per language),
  a link's label and description and a filter's label each show an *In the other languages* block under the
  field — a blank there shows the text as written. **Saving a dashboard from the builder dropped its title and
  description in the other languages, and a links card its links': they are kept.** **The assistant's starter
  questions** (Liberty → AI): a *Language* picker shows the questions as written or as said in a language (a
  list left empty there falls back on the one as written), for the application, its screens — and its
  **headings**, the grouped questions the chat shows first, which had no editor at all. The block is one shared
  component (`common/LocalizedTexts`, logic in `services/localized.ts`), the picker's logic is
  `services/aiStarters.ts`; both tested.
- **Data Explorer: a saved analysis or dashboard is found whatever its model.** An object is saved under one
  model and the page listed those of the model shown: one saved elsewhere was found by trying each model.
  **Find**, beside *Analyses / Dashboards*, lists every saved object of the models the user may use — the
  shared ones and his own — under its application and model; typing narrows it (name, description, audience,
  owner, model; case and accents ignored), and picking a line opens it, switching to its model when it is
  another. The model picker says what each model holds ("8 analyses · 1 dashboard"). One route behind it,
  `GET /api/explorer/saved` (no definition in the list: opening reads it).
- **The server of an API connector is a pool too.** A pool whose URL starts with `http://` or `https://` is an
  HTTP server (kind *HTTP server* in Liberty → Pools): its address with its account, its password — or its
  token when the server takes one —, the key that signs a token per user and its certificate, the TLS check.
  An API connector names it with **Server** (`server`), and so does each of its environments; the base URL
  and the credential fields then leave the connector, which keeps HOW it authenticates and its endpoints. What
  belongs to the installation is in one place, and a connector an application ships holds none of it: an
  upgrade refreshes it whatever the address (a literal address changed on the connector made it "modified",
  kept as it was). A connector that names no server works as before. A pool that is missing, or shipped
  without its address, does not stop the installation: the call says what to set. *Test connection* on such
  a pool says the server answers; the connector's own Test checks the account.
- **An LDAP directory is a pool — one place for every connection.** A pool whose URL starts with `ldap://` or
  `ldaps://` is a directory: created under Liberty → Pools like a database (kind *LDAP directory*: host, port,
  base DN; its account typed as it is — a bind DN, `DOMAIN\user`, `user@domain`; its password kept like any
  pool's, `ENC:` or `${ENV}`), and *Test connection* binds once. Whatever reads a directory names the pool
  instead of carrying a server and an account: the `ldap_sync` step gains **Directory pool** (its own server /
  bind DN / password stay for the jobs that have them), and an application's code asks
  `connectors.pools.directory(name)`. A directory pool runs no SQL and says so by name; a database pool asked
  for a directory does too (`liberty/connectors/directory.py`). `connectors.pools.where(name)` says where any
  pool points — host, port, database or base — without its account: what a report prints of a system.
- **A field can offer the installation's pools.** New field rule **POOL** (dictionary entry or screen column):
  the field is a dropdown of the pools — every pool, or those a connector may run on when the rule names one —
  wherever an enumeration is drawn (grid, record form, filter). A setting that names a pool no longer has to
  be typed.
- **A job's run parameters are edited in the job editor.** What a user may set when starting a job from its
  menu page (`user_params`) was written by hand in `jobs.toml`; the editor now has *What the user may set when
  starting it*: per parameter its name, its label and the label in the other languages, the step it goes to,
  its choices (typed freely, a fixed list, the rows of a query, an application's Explorer models, the test
  suites), a default, required, several values — and **One run per value of** (`for_each`). The job's
  **timeout** is there too, with its **position in the installation** (`install_step`) and **Keep this job as
  it is on upgrade** (`override`): every setting of a job now has its field. Saving writes exactly what was loaded plus the change (`services/jobParams.ts`,
  tested).
- **Studio and builders, corrected.** The Studio says of a screen "nothing opens it" by Integrity's own rule (a
  row-menu drill, a tab of another form and an Explorer entity count, as there); a dashboard an entry opens is
  no longer tagged "not in the menu"; *Edit the menu* opens on the application shown; the Menu column counts
  entries, as the overview does (folders are not entries). **A menu entry's fixed parameters are passed** when
  a screen, a query or an endpoint opens from it, and the entry type *Link* (`url`) is offered in the editor.
  *Generate from DB* no longer shows "couldn't introspect" while it waits for a table filter. The report step
  of a job lists its periods by name, the notification rules name their channels and recipient kinds, the
  screen assistant's steps are translated. A connector's line counts queries, sequences and lookups apart.
- **Integrity: a screen an Explorer entity opens is not an orphan.** An Explorer entity that names a screen
  opens a detail row in that screen's dialog: the screen is reached even when no menu leads to it.
- **A page an application ships: a row of its grid can be opened** — the page contract (version 3) gives `Grid`
  a `detail` function: every row gets a chevron, and what the function returns is drawn under the row (an
  object's dependencies, a nested list).
- **An API connector can make each call as the signed-in user** — a new kind of authentication, *Each user as
  himself (a signed token)* (`auth_type = "user_jwt"`), beside the service account. Liberty signs a short-lived
  JSON Web Token that names the user on the server and sends it as `Authorization: Bearer`; the server trusts
  the certificate of Liberty's key, so **no password of the user is kept anywhere**. Made for JD Edwards AIS
  (the HTML server's external JWT trust), usable with any server that accepts a signed token. Who the user is on
  the server comes from a user attribute (`jde_user` by default, set by an administrator; blank = the Liberty
  name). Settings, all in the connector editor: the signing key (a PEM file's path or the PEM text, `ENC:`
  allowed), the attribute, the field of the token that carries the user (`sub`), the signature (RS256), issuer,
  audience, validity (300 s), the optional certificate whose fingerprint goes in the token (`x5t`), and what to
  do when no user can be named — a job, a user without the attribute:
  refuse the call (the default), or use the service account. It is a choice per connector: nothing changes for
  a connector left on its service account.
- nomaflow — **a job sends its result to whoever started it; a file's numbers are read as the file writes them.**
  - A **notify** step's recipient can be `user:{USER}`: the person who started the run ("send me the export I
    asked for"). A run nobody started (a schedule) leaves that recipient out, and a step left with no recipient
    sends nothing and says so, without failing. `{USER}` also fills the subject and the body.
  - A **file load** step has a new setting, *Numbers written as text* (`decimal_separator`): `.` (1,234.56) or
    `,` (1.234,56) names the file's decimal separator, the other one being a thousands separator. The default,
    *detect*, now reads what is not ambiguous — `1.234,56` and `1,234.56` both give 1234.56 (the first gave
    1.23456), and `1,000` in a WHOLE-number column gives 1000 (it gave 1) — and still reads a lone `1,000` in a
    decimal column as 1: name the separator when a file writes thousands that way. Typed spreadsheet cells are
    unchanged.
- **Liberty Next has a license: the Business Source License 1.1** (`LICENSE`, `NOTICE`). Source-available,
  not Open Source: free to read, copy, modify and fork, and to run in production for your own organisation and
  your own applications — the applications, configuration and plugins you build on it are yours to sell.
  Selling or reselling Liberty Next itself (or a modified version), or offering it as a paid hosted service,
  needs Nomana-IT's written agreement. Each version becomes available under the GNU AGPL v3 or later four
  years after its release. It applies from this version; earlier versions were published without a license.
  Nomana-IT's applications (nomasx1, nomajde…) are separate products under their own terms. Contributions
  come through forks and pull requests, under a contributor agreement (`CONTRIBUTING.md`, `CLA.md`).
- **Security — API connectors: a parameter can no longer redirect an endpoint.** The `{{placeholders}}` of an
  endpoint were filled as plain text, in the path and in the body. A caller holding the permission on one
  endpoint could therefore reach another path of the same connector (a value such as `../other/service`), or
  add fields to a JSON body (a value holding a quote) — so the permission `api:<connector>:<endpoint>` was in
  practice a permission on the whole connector. Now:
  - in a **path**, a value may add segments (`report/execute`) but a `.` / `..` segment is refused — written
    plainly, percent-encoded or with a backslash — `?` and `#` are encoded, and a value cannot give the
    address of the call; the call is refused before anything is sent (not even a token request);
  - in a **JSON body**, a value placed inside a string (`"name": "{{NAME}}"`) is inserted as string content
    and cannot end that string. A value a caller had already escaped is kept as it is; one it had not (a
    Windows path, a line break, a quote) is now escaped instead of producing an invalid body. A placeholder
    written outside quotes (`{{BODY}}`, a number) is still inserted as is: that is the author's choice;
  - in a **form-encoded body**, a value of a `name=value` pair is form-encoded and cannot add a pair
    (`&admin=1`); one already encoded is kept; a placeholder standing alone (`{{BODY}}`) is inserted as is;
  - the **file of a multipart part** (`file=@…`): when the values come from a user — the HTTP route, a screen
    action, the assistant, a notification rule, a replayed change — the endpoint must name the folder
    (`@/data/out/{{NAME}}`) and the value stays inside it; `@{{FILE}}` is then refused, as the permission on
    the endpoint would let its holder send any file of the server. A job or a plugin still gives the path it
    wants. A file part that cannot be read is now a failed call with its reason, not an error 500;
  - a value is no longer read again for placeholders (a value holding `{{token}}` stays that text).
  Existing endpoints keep working: only calls that left their path, produced an invalid body, or let a user
  choose the file to send, change.

- **API connectors: a parameter says what it expects.** A parameter of an endpoint (or of a query) had a name, a
  label and a default. It now also has a **help** text and an **example**, edited on a second line under each
  parameter in the endpoint editor, shown under the fields in the HTTP runner and in the editor's test pane,
  and given to the AI assistant with the endpoint. A JSON parameter no longer has to be guessed.
  A parameter with only a few possible values lists them (**allowed values**, a third field on that line): it
  is then a dropdown where it is filled, and an endpoint checks it — another value is refused before anything
  is sent, and the letter case is corrected (`VIEW` → `view`).
  A declared parameter the caller leaves out, or sends blank, now takes its default (blank without one); it
  used to stay in the request as the text `{{NAME}}`, or to replace the default with nothing.
  The connector's endpoints are listed in alphabetical order, in the Endpoints tab — with a search box (name,
  label, path, method, description) once there are more than five — and in the Test tab.

- **API connectors: create an endpoint from what the server describes.** A generic endpoint ("run any report",
  with JSON for whatever depends on the report) is hard to fill. A connector can now declare **generators**
  (`[[connectors.<name>.generators]]`: an id, a label, a plugin function): the Endpoints tab then has a
  **Create from…** button — search the object, answer a few questions (which columns, which options), and the
  endpoint is written with one named variable per input, its label, its help and its default. It is added
  unsaved and opened, for you to review and rename before saving; it has its own permission
  `api:<connector>:<endpoint>`, so a role can be allowed one report or one orchestration, not all of them.
  The generator is the application's (a `j_` function under plugins/, called in three steps: `search`,
  `options`, `build`); the framework runs it against the saved connector (`POST /admin/config/api/generate`,
  superuser) and validates the endpoint it built. The connector's generators are edited from the Endpoints
  tab.
  A generated endpoint remembers what it was created from: **Refresh from the server**, on the endpoint,
  builds it again and shows what changes before applying it — the address, the body, which parameters exist
  follow the server; your name, label, description and what you wrote on a parameter that stays are kept.
  **Check generated** asks the server for every generated endpoint and lists those that no longer match. The
  integrity checks warn about a generated endpoint whose generator the connector no longer declares.

- **AI assistant: an API endpoint that changes data is not called like one that reads.** With the API tool on
  (`[ai] api_tool`), `api_call` called any endpoint the user was allowed — a report submitted, an orchestration
  run — with no card, without `ai:write`, and over MCP without `[ai] mcp_changes`. An endpoint now says it
  **changes data** (a checkbox in the endpoint editor, `writable = true`; a "changes data" tag in the list):
  - `api_call` refuses it and lists it as `changes_data`;
  - a new tool, **`api_run`**, calls it — offered when both `[ai] api_tool` and `[ai] write_tools` are on, to
    a user holding `ai:write` and the endpoint's own `api:<connector>:<endpoint>`. In the Liberty chat it
    checks everything (the endpoint, the permission, each value) and proposes a **card**; nothing is sent until
    the user applies it (`POST /ai/api-run`). Over MCP it makes the call, and needs `[ai] mcp_changes`;
  - the call is in the usage record like the other changes made through the assistant.
  An endpoint not marked is treated as a read, as before: **mark the endpoints that write** on your API
  connectors.

- **API connectors: a server that answers 200 with its errors inside.** Some servers report a refusal in the
  body of a successful answer (a JD Edwards form that refuses a save answers 200 with an `errors` list).
  The call was then a success for Liberty: the test pane said so, an action went on to its next step. An
  endpoint now names its **error fields** (dot-paths, in the endpoint editor): when one of them holds
  something, the call is a failure and its error is that content ("Alpha Name Cannot Be Blank"). The whole
  answer is still returned. **Warning fields** work the same way without failing the call: their content is
  reported with the answer (`warnings`), in the HTTP runner, the test pane and to the assistant. A path may end
  with a filter on a list's items, `result.errors[errorLevel=1]`, for a server that puts its errors and its
  warnings in one list.

- **A screen can read an API endpoint.** A screen read a named query of an SQL connector, nothing else; the
  answer of an endpoint was JSON in the HTTP runner. An endpoint whose answer holds a list of records now says
  where it is — **Rows** in the endpoint editor (`rows_field`), with the records' keys mapped to column names
  (`row_map`), the place of the columns' titles (`labels_field`) and of the server's "there is more" flag
  (`more_field`) — and a screen names it as its read: `connector` = the API connector, `read_query` = the
  endpoint. The grid is unchanged: the same address serves both, with the same columns, labels from the
  screen then the dictionary then the server's own titles.
  What differs from a query, by design: the screen's **filters are the endpoint's parameters** (a filter on a
  column the endpoint has no parameter for is not offered; the filter panel's operators are not translated);
  the **row limit is the endpoint's**, capped again by the screen, without paging — the screen says the result
  is truncated when the server says there is more; an endpoint can name the parameter that carries its limit
  (**Row limit parameter**, `limit_param`): the screen then fills it from its own "Max rows" and no longer
  shows it as an input; the other parameters stay above the grid (their example as a placeholder, their help
  as a tooltip) unless a filter column of the same name puts them in the filter panel; a value picked from a
  lookup is sent without its blank padding; sorting and grouping happen in the browser on what was
  returned; the caller's **data scope** applies to the rows returned, each rule with its own mode as for a
  query. The permission is the endpoint's (`api:<connector>:<endpoint>`), in the grid's route, the screen
  catalog and the menus.
  **Saving through endpoints.** The screen's update, insert and delete queries can name endpoints marked
  "Changes data": the grid and the record form save as they always do, and the row's values go to the
  endpoint's variables by name (the value a row held when it was loaded under `<COLUMN>_ORIGINAL`, as for a
  query). The endpoint's permission is needed; the screen's `editable_when` is enforced; what the server
  refuses (its error fields) is the save's error, in the server's words; its warnings come back with the
  answer; a value the endpoint maps out of its answer (`response_map`) returns to the form, like a number a
  sequence assigns; the notification rules fire. Checked by the integrity report. The assistant reads such a
  screen's rows with `sql_query` (the endpoint's parameters are its only filters; the sensitive columns are
  left out as for a query), and its write tools go through the same save.
  Not on an API screen: the import of rows, the configured workbook export (the grid's own export works),
  the server-side summary, the audit mirror, change packages on its saves, the dictionary's write rules
  (SEQUENCE, LOGIN, SYSDATE — the server decides), the Data Explorer.
  Two things a save through an API needs, both there: **a screen's own parameters go with every save** (the
  values it was read with, under the row's own — the header of a detail form: the product code and the type a
  row of codes belongs to; in the grid, the record form and the server-side save), and **a parameter can be
  required** (the endpoint editor's "Required"): a call without it is refused before anything is sent, instead
  of the server taking a blank and acting on it.
- API connectors — **a blank query parameter can be left out.** An endpoint whose optional filters travel in
  the query string sent them empty (`?instanceName=`) when left blank, which some servers refuse or read as a
  filter on nothing. The endpoint editor's "Leave out a query parameter whose value is blank"
  (`skip_blank_query`) sends only the ones that have a value. Off by default: existing endpoints are
  unchanged.
- **The application on a phone and a tablet.** Below 768 px: the menu is a drawer opened by a button at the top
  left, the header's buttons sit in a row of their own above the tabs (which scroll sideways), every dialog is
  full-screen, a page's margins shrink — and **a grid is shown as a list**: each row a card, each column a
  "label · value" line, the search, the pager, the row menu and Bulk edit still there (sorting and the header
  filters are a wide-screen gesture). A record form shows its fields in one column, its tabs scroll. Above
  768 px nothing changes for a mouse; the builders and the Explorer's authoring are still desktop layouts.
- On a phone, **a row's card has a heading**: the first two columns side by side, larger, then four lines, and
  "+N" opens the rest — blank values give no line, and a field shown as a code and its label is ONE line (the
  label to read, its picker in Bulk edit). A column says otherwise with its new **Card** setting (`card`:
  `title` = in the heading, `show` = always a line, `hide` = never). The filter panel's fields take the whole
  width, the period picker shows its presets as a row above one month, a field no longer makes iOS zoom the page.
- **On a tablet in portrait** (768 to 1100 px) the menu is the icon rail whatever the saved mode, opened over the
  page by its button (a finger does not hover) and folded back by a tap elsewhere; the header's buttons take
  their short form so the tabs keep their room.
- **The menu is as wide as you make it**: drag its right edge (180 to 460 px, remembered on this browser; a
  double click gives the default back). And **a menu entry's label takes two lines** instead of being cut
  after a few words (its full text stays the tooltip). The page of a screen that reads an API endpoint is titled by the screen's label, not by the
  endpoint's description (a sentence).
- A screen on an API endpoint — **its advanced filters work on every column it flags.** A filter was offered
  only where the endpoint had a parameter of that name; any other flagged column is now filtered on the rows
  the endpoint returned, with the same operators as a query's (contains, equals, not equals, starts / ends
  with, a range) — and a column with an enum or a lookup is a pick-list there, a lookup being free to read an
  endpoint itself. A **parameter with a closed list of values** (`choices`) is a dropdown above the grid
  instead of a text field. (An endpoint whose server caps the rows is filtered within what it returned.)
- API connectors — **a parameter called `username` or `password` is the endpoint's, not the connector's
  login.** `{{username}}` / `{{password}}` fill a token request with the connector's own credentials; an
  endpoint that DECLARED a parameter of that name got them too when it was left blank — a user filter was sent
  as the connector's login (and answered "no such user"), and a password field left empty would have carried
  the connector's password. A declared parameter left blank is now blank.
- API connectors — **a server that refuses when it has nothing to list.** An endpoint's new "empty on" setting
  (`empty_on`) names the refusals that mean "no rows" — part of the server's error ("no active users"), or its
  HTTP status (`404`): a screen then shows an empty list instead of an error. An HTTP error now carries **the
  server's own words** when the endpoint's error fields find them ("HTTP 500 — There are no active users…",
  not a bare "HTTP 500"). And a list that is **not where the endpoint says** (`rows_field`) is an error naming
  what the answer holds, instead of a screen that stays empty for no visible reason.
- An API server that cannot be reached is **said with its address**: "cannot connect to https://host:8999 —
  check the connector's base URL", where the driver's own text ("nodename nor servname provided") named neither.
- A PDF asked on a machine where **the Pango library is missing** (WeasyPrint installed, `brew install pango`
  not done) answers 503 with what to install, instead of a 500 and a traceback in the log.
- **A screen read by a query can save through another connector's endpoints** — the screen's **Saves through**
  (`save_connector`, Screens → Queries). The screen keeps its query, its columns, its form; its update / insert /
  delete name endpoints of an API connector, so the save goes through the application that owns the data (a
  JD Edwards form: JDE's own rules, defaults and messages apply) while the read stays fast. An endpoint's
  variable takes the value of the column of its name, else of the column carrying that dictionary item — its
  `dd`, or its name minus the connector's `dd_prefix` (`ALPH` ← `ABALPH`): no bind list to write. Everything a
  screen's save has still holds: the endpoint's permission, `editable_when`, the notification rules, the grid
  and the form unchanged, the assistant's `screen_write`. Integrity, find usages, rename and packages follow
  the save connector. The save hooks (`on_update`…) were not the place for this: they run after a save the
  screen must already be able to do.
- A save through an endpoint — **"not given" is not "blank".** A column the screen does not send leaves the
  endpoint's variable out (a function serving the endpoint receives `None` there and leaves the field alone);
  a column sent blank is given blank — the user cleared it. Before, both arrived blank, and a field the screen
  did not read would have been blanked. And on a **change** served by a function, a column that still holds what
  the row was loaded with is left out too: only what the user changed is typed (a form re-checks a field typed
  again — JDE warned of a duplicate name on every save). A save also **names its screen** (`?_screen=&_app=`), so two screens
  saving through one endpoint each keep their own rules and columns.
- "Create from…" — **a generator may build several endpoints at once** without a screen (`{endpoints: […]}`): the
  editor adds them all to the list.
- "Create from…" → a screen — **endpoints that already exist** are no longer a refusal: they are kept as they
  are (the new screen uses them), or, on request, written again in place (`existing_endpoints` on the scaffold
  route: `refuse` by default, `keep`, `replace`).
- API connectors — **endpoints under a heading.** An endpoint has a **Group** (`group`): the connector editor
  lists the endpoints of one group together under that heading, which folds, with their number; the search
  also looks in it. For a connector holding the endpoints of several applications or subjects. Display only;
  an endpoint without a group is listed first, as before.
- **A generator can build a whole screen.** "Create from…" wrote one endpoint. A connector's generator may now
  answer with a screen: the endpoints it reads and saves through, and the screen itself. The dialog then asks
  for the application, the screen's id and title and whether to add it to the menu, and creates everything in
  one validated pass (the Screen Assistant's route, `POST /admin/assistant/scaffold`, which now takes
  `endpoints`): nothing is written when anything is invalid or an endpoint's name is taken. Each endpoint keeps
  what it was built from, so "Refresh from the server" works on it. In the endpoint list an endpoint served by
  a function shows `FN` instead of a method.
- **An endpoint served by a function.** One HTTP call cannot do everything: changing a row a server only
  exposes through a form means finding it, checking that exactly one was found, then acting — several calls in
  one session. An endpoint can now name a function of an application's plugin (**Served by a function**,
  `callable`) that answers instead of an HTTP call. Its arguments are the endpoint's parameters, or the JSON
  object the body gives once its `{{placeholders}}` are filled (so fixed arguments and variables mix, and a
  user's value stays inside its string); its answer is treated like a response — rows, error and warning
  fields, response field and map, "Changes data" — so a screen, an action, a job or the assistant use it like
  any endpoint. Only a function discovered under `plugins/` (`j_*`) can be named; an exception is the call's
  failure; the integrity report names an endpoint whose function is not installed.
- **A long text keeps its lines.** A column whose format is Long Text (`textarea`) was typed in a one-line
  box, in the record form and in the grid's edit mode: its line breaks were not shown, and lost as soon as
  the value was edited. It is now a multi-line box in both (the form's grows with the text).
- **A row action says what it did.** The message of a `notify` step in a row's menu action was only written
  to the browser console; it is now shown in the grid's status banner, as a toolbar action's is.
- **A field of `name = value` lines, shown as fields.** A new format, **Name = value list** (`pairs`): in the
  record form the text is a list of name / value rows (add, remove), with the text itself one click away. With
  the column hint **`params_of`** — the column of the screen that names an endpoint of the screen's connector —
  it becomes that endpoint's own form: one labelled field per declared parameter, its help under it, a dropdown
  for its choices, a required mark; a name the endpoint does not declare is still shown. For any screen that
  stores the parameters of a call someone must fill in.
- A record form opened from another record form (a nested table's row) **no longer overflows it**: when its
  content is taller than the form behind, it scrolls — its title and its Save button stay in view.
- `liberty.connectors.api_rows.answer_rows(endpoint, answer)`: the rows of an endpoint's answer as a screen reads
  them (`rows_field`, `row_map`), for an application's code that checks an answer.
- **An endpoint served by a shared action — steps composed into one call.** An API endpoint can now name a
  shared action (**Served by an action**, `action`; Settings → Actions is where it is built): its steps —
  queries, other endpoints, plugin functions, conditions, loops — run on the server and answer as ONE endpoint,
  which a screen, an action, a job, the assistant or an outside caller uses like any other. The endpoint's
  parameters (or the JSON object its body gives once filled) are the action's inputs (`INPUT.<name>`; one not
  given takes the action's own default); what the action `return`s is the answer, its `notify` messages come
  as `messages`; a step that fails is the endpoint's error. **It runs with the endpoint's permission**: who
  holds `api:<connector>:<endpoint>` runs its steps, which are not checked again against the caller — a
  composed service is granted as a whole, as an orchestration is. The caller's row-level data scope still
  applies to every query. An action that calls the endpoint it serves is refused; the integrity report names
  an endpoint whose action is not defined; "find usages" of a shared action lists the endpoints it serves and
  renaming it follows them. In the endpoint list such an endpoint shows `ACT`.
- **A step reads an endpoint's rows by column name.** When a `call_api` step (in a screen action or a shared
  action) calls an endpoint a screen can read — one that says where its rows are (`rows_field`) and names its
  columns (`row_map`) — what it binds is those rows: the next step reads `<step>.first_row.<COLUMN>` and
  `<step>.rows`, instead of a path into the server's raw answer. An endpoint without `rows_field`, or with a
  `response_field`, binds what it did before. `POST /api/http/...` returns the same rows as `rows`.
- **The Studio — an application built without leaving the page.** A new first page of the Liberty menu,
  **Studio**. Pick an application: its **map** shows, side by side, its menu, its screens, the data each
  screen uses (queries and endpoints) and the services its screens call. Select anything and what it is linked
  to lights up, the links drawn across the columns — a menu entry and the screen it opens, a screen and what
  it reads, saves through and calls, the screens inside its form, an endpoint and the service that serves it —
  while the rest fades. The panel on the right says what the item is and what uses it, and **edits it in
  place**: the screen designer, the query editor and the service designer open over the map and come back to
  it (double-click a screen or a service does the same). What nothing uses is shown as such: a screen no menu
  entry and no form opens, the application's queries and endpoints no screen uses, a reference to something
  that no longer exists. A search narrows every column; the integrity check's result is one click away.
  `GET /admin/studio/map`, `GET /admin/studio/overview`.
  A selection follows the links all the way: a query lights the screens that use it and their menu entries, a
  menu entry everything its screen leads to. An **endpoint** is edited in place too (the connector page's
  editor, in a window), as are the **menu** and the **dashboards** (their pages, opened over the map).
- **Jobs and endpoints are edited like services: the flow is the workspace.** The **job editor** is now the
  job's flow — start, a card per step with its kind, its name and what it does, the end — with what is picked
  edited beside it: a step's own fields (move, duplicate, delete there), or the job itself at the start (its
  schedule, presets, retries, alerts, parameters). A **+** on a link inserts a step at that place (a step could
  only be added last). The **endpoint editor** shows an endpoint as four stages — what it is → its inputs →
  the call (the HTTP request, or the function or service that serves it) → the answer (where its rows are, its
  columns) — and the picked stage's fields beside it. A **parameter** is a line (its name, its label, its
  default, "required") opened to edit its labelled fields, instead of two rows of unlabelled boxes.
- **One look for every editor's fields.** The fields of an API connector, an endpoint, a job and a job's step
  now carry their label above the control, as a service's step and the screen designer do.
- **Tests: an application's non-regression tests, in the framework.** A new page, Build → **Tests**. A suite
  names an API connector and holds cases; a **case is drawn as a flow of calls** — each card the endpoint
  called and what is expected, coloured by its last result — and what is picked is edited beside it: the case,
  or a step — its endpoint (the connector's list), its parameters as the endpoint's own form, what it expects
  (the call works or must be refused, a number of rows, the first row's values by column name; paths into the
  raw answer under Advanced). **Fill from the answer** plays the call and proposes what to expect. **Run this
  case** / **Run the suite** check the cases and compare them with the reference run; **Record the reference**
  keeps what the steps `keep`; a case that changes data is skipped unless the run allows it. Suites are TOML
  files (`<config>/tests/<suite>.toml`, packaged and versioned with the configuration), the last runs of each
  case and the reference are kept beside them. `liberty.apptests` (runner, store), `/admin/tests` (list, read,
  save, delete, run, try). It began as the JD Edwards tests of the nomajde application; nothing in it is JD
  Edwards', and any application's endpoints can be tested.
- **Test results.** Operate → **Test results**: how many cases passed, failed, changed or were never run, and
  per suite its last runs as bars (the latest on the right) with who ran them and the time taken, then each
  case with its last results as a strip, when it last ran, how long it took and what was found; a case opens
  in the Tests page. The Overview shows the same totals and links there. `GET /admin/test-results`.
- A job's run form can list the test suites: `choices_from = "test_suites"` (or `"test_suites:<connector>"`).
- **The tests have their own permissions**, so a functional team uses them without being administrators:
  `tests:view` (the suites and the results), `tests:run` (play them) and `tests:edit` (write them); each
  includes the one before, a superuser holds them all. They are in the role editor (Other access → Tests), and
  an application's menu may carry the two pages — `type = "page"`, `target = "/liberty/test-results"` or
  `"/liberty/tests"` — shown to who holds `tests:view`.
- **The Liberty menu, in the order things are built.** Build had fifteen entries; it is now **Build** (Studio,
  assistant), **Data** (connectors, dictionary), **Screens** (screens, menus), **Logic** (services, tests,
  notifications, AI) and **Insight** (dashboards, charts, Explorer, report templates). Integrity opens the
  Deploy folder: check, then deliver.
- **Long flows wrap, and zoom.** A service's, a job's and an endpoint's flow continue on the next row instead
  of running off to the right, and each canvas has a zoom (− / % / +, kept per kind of flow on the device).
- **The Explorer's table is the shared grid, and the result can take the page.** The table view and the
  detail rows are drawn by the grid of the data screens: search, a filter per column, sort on several
  columns, grouping, the column chooser and its own CSV / Excel export of what is shown; a column's code stays
  beside its heading; a row still drills, a detail row still opens its record. The detail stays paged by the
  server — the grid's pager shows the server's page and total (`serverPaging` on the shared grid). A
  **Definition** button beside the analysis picker hides the fields and the shelves: the result takes the
  page, with the view, the period, the Top and Run on one line. A saved analysis opens that way, a new one
  on its definition; the button stays at the same place in both states. A table inside a dashboard tile is
  the same grid without its toolbar.
- **An application can ship its own page.** A configured screen is a grid and a form; what is neither — a
  structure to browse, a guided flow — an application now ships as a page: one built JavaScript module per page,
  `plugins/<app>/pages/<page>.js`. A menu entry of type `page` with the target `/app/<app>/<page>` opens it in a
  tab; the framework serves the module (`GET /api/pages/<app>/<page>`, listed by `GET /api/pages`) and hands it
  what its own pages are made of — React, the shared components, the API client, the theme, a `call` that runs a
  function of the application — so the page imports nothing and looks like the rest. The permission is
  `page:<app>:<page>`, checked before the file is looked up and asked of the menu entry too; the role editor
  knows it. The contract is `frontend/src/pages/AppPage/sdk.ts` (version 1: fields are added, never renamed).
- **An Explorer entity can be an API endpoint.** An entity was a query or a table of an SQL connector; it can
  now name an endpoint with rows of an API connector (`connector = "<api connector>"`, `query = "<endpoint>"` —
  the endpoints a screen reads). Its fields are discovered from the endpoint's columns, labelled by the
  dictionary like a screen's; the engine reads the rows — under the caller's data scope — and filters, groups,
  measures, sorts and pages them itself, so the page, the saved analyses, the dashboards, the exports and the
  assistant's tools work on it unchanged. An `equals` filter on a field that is a parameter of the endpoint is
  sent to the endpoint too (a server that lists nothing without it, or narrows what is read). What such an
  entity cannot do: be joined with another entity, and carry a calculated field — both are refused with the
  reason. Each request calls the endpoint: the cost is the read's, capped at 50,000 rows.
- **An analysis or a dashboard of the Explorer goes in a menu.** On a saved, shared analysis or dashboard, **Add
  to a menu** (a superuser's: the menus are configuration) asks which application's menu, which folder and what
  label, and adds the entry. One click on it opens the Explorer on that analysis — its result at once, the
  definition one click away — or on that dashboard. The entry is shown to who may use the model
  (`explorer:<app>:<model>`), which a link to a whole model (`/explorer/<app>/<model>`) now asks too; a private
  object is refused until it is shared; an entry whose analysis was deleted says so. Route:
  `POST /admin/menus/publish`; targets `/explorer/<app>/<model>/a/<id>` and `…/d/<id>`.
- **A generated endpoint is modified where it was created.** "Create from…" made an endpoint easy to add; adding
  a column or a parameter afterwards meant editing its body, its row map and its parameters by hand. **Modify…**
  on a generated endpoint reopens the dialog on what it was built from, its choices as they were — tick a column,
  a field, a filter — and what the generator builds is merged into what you have: your name, label and parameter
  texts are kept, the differences are listed before anything is applied, and an application's read / add / change
  / delete endpoints follow together. For any endpoint, the columns of its rows are now a list (a column, the key
  of a row it is read from) instead of a line of text, and **Columns from an answer** calls the endpoint once and
  offers the keys of its first row to click.
- **A link can open a page on something.** `/job/<id>?<parameter>=<value>` opens a job's page with those values
  filled in; `/liberty/connectors?connector=<name>` opens the Connectors page on that connector, and with
  `&create=<generator>&q=<text>` its "Create from…" dialog on that generator with the text already searched.
  For a page an application ships, a notification, a document. The page contract gains `useCan` (does the caller
  hold a permission — to show a button only to who may use it).
- **A DELETE endpoint sends the body it declares.** An API connector dropped the body of a DELETE request, as
  for a GET. Some servers name what to delete in a JSON body — JD Edwards' Server Manager clears a cache that
  way — and answered "required field missing". A `DELETE` endpoint with a `body` now sends it (with its content
  type); one without stays without, and a GET / HEAD never carries one.
- **Integrity and Find usages read the assistant's playbooks.** A playbook (`ai.toml`) is prose the assistant
  follows — "query `list_runs` on the `nomaflow` connector" — so a query or an endpoint it names is one the
  assistant will call; nothing else in the configuration points at it, and Integrity reported such a query as
  *Unused*, Find usages as "0 references — safe to delete". Both now count a name written in backticks in a
  playbook when it is a query or an endpoint of the connector written with it (`` `nomaflow.list_runs` ``), of
  the playbook's application, or of a connector the text names; the connector is in use too. The other way
  round is a new error, **Assistant playbook**: a step that says "query `x`" when no connector the playbook can
  mean has a query or an endpoint of that name — the step would fail.
- **A page an application ships can use the shared grid.** The page contract (version 2) gains `Grid`: the
  grid of the data screens — search, filters per column, sort, grouping, the choice of columns, the export, the
  user's saved views — for a list of rows the page hands it. The page describes its columns in a small shape of
  the contract's own (`{ key, label, type?, mono?, muted?, value?, render? }`: a cell can draw a link or a tag
  while the column still sorts, filters and exports on its value) and gives the grid a box that has a height.
  Loaded with the first page that draws one: the entry bundle does not grow.
- **A query and an API connector are drawn as stages.** A custom query, a sequence or a lookup opens as three
  cards — **What it is** (label, description), **Statement** (its first word, the databases it is written for,
  in orange when it is empty or writes without being marked writable) and **Parameters** (how many are
  declared, the `:placeholders` of the statement) — each showing its part of the form; they replace the form's
  own tabs. An API connector's six tabs are the same cards: the server's host, the kind of authentication and
  what it still lacks, the environments, the endpoints and how many write, webhooks, the test. An endpoint's
  line has a button that opens its editor over the whole window — for one with many steps or a long body; it is
  the same editor on the same draft, written by the page's Save.
- **An analysis exported by the server follows label / code / both.** The Excel and PDF exports — the page's
  buttons, a dashboard of analyses, the report step of a job — wrote the raw codes. They now write what the
  analysis shows: the label by default, the code, or both (two columns in a table, `code · label` in a pivot or
  a chart). A lookup is read under the caller's permission and scope; one that cannot be read leaves the codes.
  **A scheduled report of an analysis with a coded column therefore shows labels from this version on** — set
  the field to *Code* to keep the codes.
- **The Tests page shows the buttons the caller may use.** Save, the new / delete buttons need `tests:edit`;
  Run, Record and "Fill" need `tests:run` (or `tests:edit`). A user who may only read sees none of them, and a
  line says so. The routes already refused; the page no longer offers what they refuse.
- **A coded column of an analysis shows its label, its code, or both.** In the Explorer, the chip of a field
  read through an enum or a lookup takes the choice: **Label** (as before), **Code + label**, **Code**. In the
  table, *Code + label* is two columns like on a data screen — `Company (ID)` then `Company` — each sorted,
  filtered and exported by itself; the pivot writes `101 · Alpine Foods SA` in its one label cell, and a chart
  keeps the labels on its axis unless the field is set to its code. The choice is saved with the analysis and
  followed by the dashboard tiles. Two things follow from one reading for every view: the pivot, which showed
  the raw codes, now shows the labels by default, and a code that is a number (a company number) is read
  through its rule in the table too instead of being printed as a figure.
- **A dashboard of analyses is laid out like the dashboards.** In the Explorer's **Edit layout**, a tile moves
  by drag and drop — its grip, a bar showing where it lands — and is sized by its corner: whole columns (1–4)
  and the closest of the three heights. The grip takes the keyboard too (arrows move, Shift + arrows size).
  The four small buttons (left, right, width, height) are gone.
- **A grid's pager counts the whole result.** From the second page on, the line under a grid read "Showing
  51–50 of 50": its total was the rows of the page in view. It now counts every row the pages share out, after
  the filters and the grouping ("Showing 51–100 of 5000").
- **An export cut by the analysis's own Top says so.** A table limited to its first 20 groups ended, in the
  workbook and the PDF, with "truncated at 3000 rows" — the export's own cap, which had not been reached. It
  now says "first 20 of 44 groups"; the 3000-row line is kept for the export's cap. The workbook's line
  follows the reader's language like the PDF's.
- **The Explorer page has the look of the editors.** What an analysis is made of reads as five cards, each
  with its coloured icon and title — **View**, **Period**, **Rows**, **Measures**, **Filters** (and
  **Options** for a pivot or a chart) — with its chips in its colour; the result is a panel whose head says the
  view and what the run answered (groups, rows, truncation); Save, Save as, Delete, Excel and PDF are in the
  page header beside the model picker. The dashboards of analyses take the same period card. Nothing behaves
  differently: fields are still clicked or dragged onto a shelf, chips still reorder by drag. The heading of the
  result table and of the pivot hides the rows that scroll under it (its background was see-through).
- **An Explorer model is drawn.** The Explorer builder shows the model as a diagram: the hub, the entities it
  reaches placed by how far they are from it, each relation a line carrying the columns it joins on — and,
  set apart in orange, the entities that do **not** reach the hub (an analysis cannot use them) and the
  relations that have no column pair yet. A click on an entity shows what it is (its query or table, key,
  measures), its relations, and Edit, Make it the hub, Delete; a click on a line edits that relation's column
  pairs; with nothing picked the panel holds the model's own settings (label, hub, description, preset). The
  layout is computed from the model — nothing is placed by hand — and the canvas zooms.
- **A screen that reads or saves through an API travels whole.** In a package and in a screen's history, the
  endpoints a screen reads (its rows) or saves through (its own connector's, or its "Saves through"
  connector's) were looked up as SQL queries on the API connector, not found, and listed as **missing
  references**. They are now what they are — API endpoints of the screen: listed under "API endpoints", ticked
  by default like its queries, and carried in the package; an endpoint served by a shared action brings that
  action with it. A screen saved from now on records them in its history (an older history entry keeps what
  it recorded).
- **Menus: drag an entry where it goes.** In the menu editor a row is dragged onto another: above it, below it,
  or into it when it is a folder — with everything under it; a line or a highlight shows where it will land.
  Each row has the icon of what it opens (screen, dashboard, job, query, endpoint, page), the tree and the
  picked entry are two panels that start on the same line, the entry's own actions (Clone, Find usages, Find
  dependencies) are on its panel, and Folder, Item, Discard and Save are in the page header.
- **Connectors: the SQL is where you look.** With a table or a query open, the connector's sections and the
  table's stages fold to one line each and the table's actions to a row of icons, so the statement starts
  much higher on the page. The **Build a SELECT / INSERT / UPDATE / DELETE** dialogs are wider and their
  preview takes the height the dialog has left, instead of a small box above an empty space.
- **Changes, Notifications, AI: the same frame.** Changes: the packages and the picked package are two panels
  (the list scrolls on its own), New package and Refresh are in the header. Notifications: Add rule is in the
  header, so the list starts on the same line as the rule; an empty page says how to start. AI: Discard and
  Save are in the header.
- **Release notes are read one version at a time.** The versions are a panel on the left, each with its number
  of entries; the picked version shows each entry as a card titled by the sentence it opens on, across the
  whole panel. A search finds an entry by its words **across every version** and says which version it belongs to.
- **Dashboards, Charts, Explorer, Report templates: the buttons where the others have them.** Add dashboard, Add
  chart, Add / Delete model and Save, New template are in the page header beside Reload config; the messages
  are banners under it.
- **History and Documentation reports: the same frame.** History: the files, screens and upgrades are a panel
  like every list of the editors, scrolling on its own. Documentation reports: the Settings card is as tall as
  the Content card beside it.
- **The Connectors page, SQL side: nothing hides the list any more.** A connector's line says what it holds
  (`sql · 117 tables · 34 queries`, `api · 68 endpoints`). Its sections are stage cards with their counts —
  Settings (its pool), Tables, Queries, Sequences, Lookups. **Opening a table keeps the list beside it**: the
  list narrows to a column (each table's four statements as dots) and the table opens next to it, so going
  from one table to the next is one click; the same for a query, a sequence, a lookup. A table is drawn as
  its stages — General, then **Read, Update, Insert, Delete** — each card saying whether the statement is
  set, and in orange when a write statement is there but not marked writable (it would be refused at run
  time). Connector, Discard and Save are in the page header. The fields are the ones they were.
- **The Dictionary page: a record says what it is in the list.** An entry's line carries its format and its
  rule (`LOOKUP` — its target in the chip's tooltip), an enum how many values it holds, a lookup or a sequence the other connector it reads from; the
  filter finds a record by its name, its label or one of those (type `lookup` to see every entry ruled by a
  lookup, or the lookup's name for those it rules). Each kind's tab says how many records the scope holds, the picked record's **Find usages** button
  says in how many places it is used, the list is a panel that starts on the same line as the form, and Scan a
  table, Export, Discard and Save are in the page header. The form of a record is unchanged.
- **Dashboards: cards are moved by drag and drop, and sized by their corner.** In the dashboard editor a card's
  grip is dragged onto another card — a bar shows on which side it will land — and its bottom-right corner
  sizes it, the card following the pointer in whole columns and rows with its size written beside the grip
  (`6 × 2`). The eight small buttons (W− W+ H− H+ ← →) are gone; the grip takes the keyboard instead: arrows
  move the card, Shift + arrows size it.
- **The Pools page: an address typed as an address, and a connection you can test.** A pool's line in the
  list says what it connects to (`postgresql · host:5432 / database`). The picked pool is drawn as its stages
  — **Database**, **Account**, **Schemas**, **Database links**, **Tuning** — each card saying what it holds.
  The database's address is typed as what its type needs, on one row: the **database type**, host, port and
  the one name that tells which database — a database, an Oracle **service name** (a SID when the URL is
  written with one), a SQLite file. Picking another type moves the pool to it: its driver, its usual port,
  and the name carried from a database to a service name or back. The driver (a dropdown), the options and
  the SQLAlchemy URL — composed from the fields, still editable — are folded under **Advanced**. A URL the
  page cannot read part by part
  (anything it could not put back identically) is shown alone and never rewritten; `${VAR}` references are
  kept as typed. A password written in the URL is flagged, with a button that moves it to the encrypted
  password field. **Test connection** opens one connection with the pool as it is on the page — saved or not
  — and answers with the time taken and the server's version, or the driver's own words
  (`POST /admin/config/pools/test`; nothing is saved, the running pools are not touched). Add, Discard and
  Save are in the page header.
- **The App page is a list of sections with the picked one beside it.** The ten to thirteen accordions in
  alphabetical order are now four groups in the order an installation is set up — **The installation** (server,
  display, external addresses, PDF branding, licence), **Signing in** (accounts, OpenID Connect), **What is
  switched on** (AI assistant, email notifications, nomaflow, change packages), **Running it** (server log, what
  the deployment sets) — each line saying its state (the model, "disabled", "no SMTP", "restart after a
  change"). One section is open at a time, at full height; the page remembers which. Every setting is still
  there, and **the fields line up**: one grid of columns for every section, each label above its field, in
  place of rows of inputs sized one by one. A label is short again: the explanation it carried in parentheses
  is a line under the field, in plain text.
- **Save and Discard are in the page header**, beside Reload config, on the App and Theme pages (and on each
  editor as it is redone) — no longer a row of their own in the page (`common/HeaderActions`: a page shown
  without a header keeps them in a row).
- **The Theme page shows what it changes.** The palettes are swatches to click, the fonts are cards written in
  their own font, and the preview is a small piece of the application — its menu, figures, a grid with a picked
  row, a field in focus, the buttons — drawn **in dark and in light** side by side, whatever mode you are in.
  The two native dropdowns are gone. **Advanced: CSS variables** edits the raw variables of `theme.toml`
  (`[theme.vars]`), which the page did not show — and **dropped on every save**: a variable set by hand is now
  kept, listed and editable.
- **Integrity and "Find usages" see what the jobs, the Explorer models and the notification rules name.** A
  query that only a job runs (a step's query, a file load's `refuse_query`, the choices of a run parameter), an
  Explorer entity reads or a notification rule's action calls was reported **unused** — and "Find usages" said
  "0 references", an invitation to delete a query a job needs. They are references now, each listed with its
  job and step, model and entity, or rule; a connector only a job names (a copy's source or target, a connector
  handed to a python step) is no longer "unused" either. The queries the dictionary's "Scan a table" reads by
  their name count as used by it. **A lookup that reads an API endpoint** (its rows, as a screen reads them) is
  no longer a "missing query" error; an endpoint that does not exist, or returns no rows, is. "Find usages" on
  an endpoint also lists the screens that read or save through it, the lookups and the notification rules.
- **The screen designer reads like the screen.** Its nine tabs are now **six stages drawn as a flow** — What
  it is → Data → Grid → Record form → Actions → Output — and each card says what the screen holds there: the
  query it reads and how many it saves through (in orange when none is set), the columns and filters, the
  record form's tabs and fields, the toolbar and row-menu actions, the export. A stage with several sections
  shows them under it (Grid: Columns, Views, Summary; Actions: Actions, Row menu). Every section is the one it
  was: no setting moved or left.
  **The columns are a list with the picked column's settings beside it**, as a service shows its flow and the
  picked step: each line gives the column's name, its label (the screen's own, else the dictionary's) and
  what is worth seeing without opening it — key, filter, hidden, required, read only, sensitive, its rule.
  Drag to reorder, filter the list, add, remove; the settings are the same form, its nested rules opened in
  the panel.
- **An overview page.** The Liberty menu now opens on **Overview**: the applications of the installation, each
  with its figures and what is loose in it (it opens in the Studio on that application), and **how an
  application is built** — eight steps in order (connect the data, name the fields, build the screens,
  organise the menu, add the logic, show the figures, give access, check and deliver), each with one sentence,
  what the installation already holds of it and the way in. "A new screen, with the assistant" starts from
  there.
- **Services, and their flow.** The Actions page is now **Services**: a shared action is a service. Its
  designer opens on a **graphical view** — the steps drawn as a flow read left to right: the start with the
  inputs, a card per step (query, endpoint, function, service, message…), a condition forking into its True
  and False lanes, a loop or a group framing its own steps, the answer at the end. A click on a card edits
  that step in the side panel (its target, its input mapping); a **+** on any link adds a step there; the
  former list is one click away (Flow / List). The layout follows the action's structure: nothing is placed
  by hand.
  On each service: **Run** — fill its inputs, see the answer it would give as an endpoint, the steps that ran and
  the time taken (the steps really run); **Expose** — create the API endpoint it serves, on an API connector of
  the installation or on the studio's own (`studio`, created on first use), with the service's inputs as the
  endpoint's parameters (an input the steps read as `INPUT.<name>` counts even when the action does not declare
  it). The endpoints a service already serves are listed on it. Routes: `GET /admin/studio/services`,
  `POST /admin/studio/run`, `POST /admin/studio/expose` (superuser).
- **Picking and filling in, made simpler.** A pass on what was hard to set by a person who does not write
  code:
  - **One picker for a function of an application**, the same everywhere a function is chosen (a job's
    function step, a service's plugin step, an endpoint served by a function, a tool of the assistant, the
    steps run after a change package): the list is **grouped by application and module**, each line the
    function's name and what it does in plain words, ordered by name — the application of the function already
    picked first. Under the field, what is stored (`module:function`) and the description in full; a name the
    list does not hold is said.
  - **A job's "load a file" step reads as five questions** — where the file comes from (given by the person who
    starts the job, a file on the server, a watched folder: one choice, which shows only its own fields), how to
    read it, the table it fills, what happens to the rows already there, what is checked. Labels are a few
    words, what a field is for is written under it. The columns named differently in the file and the values
    written on every row are rows with headed columns and examples; **the table's columns are offered as a
    list** once the table is named (also for the columns replaced and the column to total), and **the query that
    refuses the file is picked** among the connector's queries.
  - **Every dropdown is the shared one.** The last native dropdowns (the job step forms, a job's retry, the
    Run window's presets and log level, the report templates, a screen's row click, the steps after a change
    package, a report's format) are replaced: search, theme, the same look.
  - **A dropdown takes the keyboard when it opens**: the search box has the focus, typing filters at once (it
    had to be clicked first).
  - **A list of "code — description" lines is ordered on the code**, not on the description (the codes came out
    shuffled); a description is found by typing it.
  - The name = value rows of the job editors carry their placeholders in the user's language.
- **Fixes in the builders.**
  - **A service's Notification step can be set**: the rule is picked among the notification rules triggered
    "by an action" (a rule that is disabled or unknown is said), and the values its message needs besides the
    current record are given below. The step could be added but neither field was shown.
  - **Explorer → an entity keeps the fixed values of its query's parameters and "keep on upgrade"**: both are
    now fields of the entity window, which dropped them on save.
  - **Explorer → a model with no entity is no longer left out of a save in silence**: one that names a preset
    is kept (and the page draws it, offering to fill it — it failed to render); one that names none is refused,
    by name.
  - **Dashboards and charts carry "keep on upgrade"** as a tick box (it could only be set in the file), and a
    dashboard filter left unfinished is refused instead of being dropped.
- **Roles follow the menus: read, or read and change.** In the role editor a menu folder or entry is set to
  *Follows its folder*, **Read**, **Read and change** or *Hidden*, and that is all the role stores
  (`menu:<app>:<id>`, and `edit:<app>:<id>` for change). **The server works out what the screens under it
  need**: their read query, the lists behind their dropdowns, the tabs of their record form, their dashboards'
  queries — and, for *Read and change*, what writes: the screen's update / insert / delete, the queries and
  endpoints marked as changing data that its actions run, and the functions they call. Before, allowing an
  entry gave only its read query; the writes, the lists and the action targets had to be added one by one as
  permission strings.
  - **A role is a few lines** whatever the size of the application (a "master data, read and change" role on
    the demo JD Edwards menus: 7 lines), and **it follows its folder**: a screen an upgrade adds to a folder
    the role allows is covered without touching the role.
  - Each entry says what a tick gives ("4 to read · 22 to change", the names on hover).
  - The nearest choice decides: an entry set to *Read* inside a folder in *Read and change* stays read-only,
    a *Hidden* entry is taken out of an allowed folder. A deny of a permission by name still wins over
    everything.
  - Following a row click to another screen gives that screen's read only: changing it needs its own entry.
  - **Existing roles keep working** and read as the same choices; saved again from the editor they are
    written in the short form. **What changes for them**: a role that allows a menu folder or entry now also
    receives the lists and tabs of those screens (they were refused unless added by hand) and the screens
    later added to an allowed folder.
  - Not covered: a page shipped by an application gives the page, not the functions it calls (they are not
    declared anywhere) — add `plugin:<module>:*` under *Beyond the menus*.
  - **A role can be duplicated**: *Duplicate* opens a new role with the same rights and the same data scope.
  - `GET /auth/me` tells the browser what the menu grants give (`implied`), so a button a page shows or hides
    agrees with the server.
- **Predefined roles, shipped by the applications.** An application ships its roles in `roles.toml` (a label and
  a description per language, the menu folders in read or in read and change, the few rules beyond the menus).
  **Access → Roles → *Add a predefined role*** lists them by application; picking one opens it as a new role,
  ready to save — it is then the customer's, to change like any other (one already added opens as it is). An
  application install adds the new ones and refreshes those nobody edited in the file.
  - **A person may hold several roles: their rights add up** — a security officer who is also the licence
    manager. A predefined role therefore only gives: one holding a rule that takes away is refused when the file
    is read.
  - **The whole application has its own choice in the role editor** (above its menu: nothing, *Read*, *Read
    and change*, *Hidden*), which every folder follows unless it says otherwise — "the application in read,
    this folder in change" is two ticks, and the server reads a rule on a whole application as the outermost
    one.
  - **Running a job is part of *Read and change***: reading never starts anything. A job entry is shown to
    who may run it (it used to be shown to a role that named the entry without the job).
- **A page an application ships can give the user a file** (page contract version 6: `sdk.download(path, name, body)`): a report as
  a PDF, an export — the file a route of the server answers, saved under the name the server gives it. The applications'
  pages use it for their documents (the platform report, the OCI estimate, the weekly upgrade report).

- **A page an application ships can draw a diagram** (page contract version 5: `sdk.Diagram`): tiers as columns,
  hosts as boxes, a card per element with its state — a dashed outline for what is not declared —, the links on
  their paths with the evidence each one is drawn on, a legend, zoom. The picture is **laid out once on the
  server** (`liberty.diagram`: the model, the layout) and painted twice from the same coordinates: in the page,
  and as an SVG for a PDF report (`render_svg`: print colours, the state as a mark and a word, text cut to
  fit). The flows' canvas moved to the shared components (`common/flowKit`).
- **Reports: a picture on a landscape page has that page to itself.** The chapter that follows now starts on a
  new portrait page (it went on under the picture), and the heading written just above the picture goes onto
  the landscape page with its number — it used to stay alone at the foot of the page before, while the
  landscape page repeated it without its number. The table of contents still points at it.

## 7.0.83 — 2026-11-19

- **Display fixes after the documentation pass.** The Claude Desktop extension's settings (address, token, files
  folder, certificate) and its description are in French when the profile is in French at download. Monitoring →
  AI usage: the estimated cost follows the language (`38,20 $` in French) and the list is titled *Latest
  activity* (it also holds applied cards and MCP calls). A change package shows the assistant's writes as
  "Assistant IA" in French. The *Write tools* setting and the `ai:write` permission say they also cover a
  screen's actions and running a job. The Access tokens tab says what **End access** does for a client
  connected by sign-in. In these notes, every released version carries its date instead of "unreleased".

## 7.0.82 — 2026-11-19

- **AI assistant: several records on one card — `screen_write_many`.** "Create these five users", "set the
  status of these twelve lines": the assistant proposes one card listing every record (up to 50, of one screen)
  instead of one card each, and one Apply saves them in order, each exactly as `screen_write` does (rules,
  lookups, hooks, audit, change package, the record lock). Every record is checked before the first is written:
  if one is refused, nothing is written and the answer says which and why. Should a save still fail midway, it
  stops there and says how many were written. Same switch and permissions as `screen_write`.
- **MCP: the clients connected by sign-in are listed, and one can be ended.** A client that signed in through
  OAuth (Claude Desktop, Claude Code, claude.ai) held tokens nobody could take back, short of changing the
  password — which ended them all. Each consent is now a record (`ly2_oauth_grant`, on the auth pool: the
  client's name, when it connected, its last use, the day it ends — never a token): Profile → Access tokens
  lists yours with **End access**, refused from the client's next call (`GET /oauth/grants`,
  `DELETE /oauth/grants/{id}`; a superuser sees everyone's with `?everyone=1`). A client connected before this
  release keeps working until its access ends, and is not in the list; sign in again to see it.

- **MCP: several Liberty servers in one Claude Desktop.** Claude Desktop tells extensions apart by their name,
  and every Liberty extension had the same one: installing the extension of a second server (production and
  test, another customer) replaced the first. The extension is now named after its instance — the host of its
  address and the installation's environment (`[app] environment`, Administer → App): "Liberty Next – Test ·
  liberty-test.acme.com" — so they install side by side; the downloaded file carries the same name. The server
  also says which instance it is, in its title and at the top of its instructions to Claude ("use the tools of
  the instance the user names, and say which instance an answer or a change concerns") — read when the server
  starts. An extension installed before this release keeps working; download it again to get its own name.

- **AI assistant: run a job.** Two more write tools (`[ai] write_tools`, `ai:write`): `job_form` shows a job as
  its page shows it to the user — what it does, the parameters a user may set with their choices, its presets,
  whether it is running, its last runs with their state and error — and `job_run` is "Run now": the job's
  declared parameters and presets only, under `job:<id>`, through the functions of the job page's own routes. In
  the chat it is a card; the run is queued and goes on in the background, and `job_form` follows it. A job that
  loads a file the user brings asks for it **on the card**: one picker per file step, the kinds of file the
  job's upload takes; Apply sends the file through the job's own upload and runs the job with it — the file
  never goes through the model. From Claude Desktop the file comes from the
  extension's folder (below).
- **Claude Desktop extension: send a file for a job.** A new optional setting of the extension, **Files folder**:
  with it the extension offers two tools that run on the user's own computer — `local_files` (the spreadsheets
  and delimited files of that folder, and of no other) and `send_file` (one of them to Liberty, for a job) — and
  `job_run` then names the file. The file lands in the job's own upload area (`POST /mcp/files`, the personal
  token; the same kinds of file and size limit as the job page; `ai:write`, `job:<id>` and `[ai] mcp_changes`).
  Nothing runs on the upload. Download the extension again to get the setting. Not for the connector by sign-in,
  which has no access to the user's disk. Recorded like the other
  changes (the `apply` channel); over MCP it needs `[ai] mcp_changes`.
- **Monitoring → AI usage, reworked.**
  - *Cost*: an estimate at list price (USD) on the period, per user, per day and per model — a model without a
    listed price is left out and named. The prices are those of the release (`liberty/ai/catalog.py`).
  - *Channels apart from models*: a tool called over MCP and a card applied were listed as models named "mcp"
    and "apply". "By model" now holds what answered the chat's questions, and a new "By channel" panel counts
    the chat, the external clients and the applied cards.
  - *Changes made through the assistant*: a panel lists them — who, when, by which channel, what (the screen,
    the operation, the record's key, the job) and the reason of a refusal.
  - *Latest activity*: a run of MCP tool calls by one user is one line (it was one line per call), its calls
    shown when opened; a filter per channel and "failures only".
  - Six panels in two columns, none leaving half a row empty.
- **Sensitive data, corrections** (found while writing the documentation):
  - the messages of the actions a screen runs after a write (`on_insert`…) were filled with the sensitive values;
    they are masked like an action's;
  - a sensitive field is filtered only on a whole value the user gives (equals): a range or a "contains" let its
    values be found out count by count — in the Explorer and in `sql_query`; and any measure other than a count
    is refused (the average too, which the 7.0.81 note left out);
  - the **Sensitive** option of a screen column has three states in the editor (as the item says / yes / no): the
    checkbox wrote "no" as soon as it was unticked, with no way back — every optional yes / no option of the
    editors gains from it.
- The assistant's write tools follow `[ai] allowed_connectors`: a screen whose data is on another connector does
  not exist for them.
- The OAuth consent page says what the client will be able to do on THIS server — read, and change only if
  `[ai] mcp_changes` allows it — and how long the access lasts.
- The usage record no longer keeps the text of a note the assistant proposes.
- The default model of a new installation is `claude-opus-5-5` (`claude-opus-4-8` before); an installation that
  sets its model keeps it.
- AI assistant, `screen_write`: **a value picked in a list fills its sibling columns**, as in the form. Where a
  screen column's list sets other fields from the picked row (`return_binds` — on the Security Workbench, the
  object gives its product code), the screen now fills them when the assistant writes the value; a sibling the
  caller gives stays the caller's. `screen_form` names them (`also_fills`), the card shows them.
- **MCP: changes need their own switch — `[ai] mcp_changes`, off by default.** In the Liberty chat a change is a
  card the user applies; over MCP the only gate is the client's own approval, which its user can set to "always
  allow". A tool that saves something — a record through its screen, an action, **and a saved Explorer analysis
  or dashboard** — is now offered to an external client, and run for it, only when an administrator allows it
  (Administer → App → AI Assistant → "Allow changes over MCP"; read at each request). **On upgrade:** a Claude
  client that saved analyses over MCP no longer can until the switch is on; reading is unchanged.
- **What the assistant changed is on record.** An applied card (a record written, an action run) is kept in the
  usage record under the channel `apply`: who, the screen, the operation or action, the record's key, and the
  reason when it was refused — never the values. With the MCP rows of the same tools (which now carry the
  record's key too), Monitoring → AI usage lists every change made through the assistant. On a change-tracked
  screen, the change package names those entries "AI assistant", as it names an action's.

## 7.0.81 — 2026-11-19

- **AI assistant: sensitive data is not sent.** An installation decides what is sensitive and Liberty keeps it
  from the assistant — in the chat and through MCP alike.
  - *What is sensitive* is the installation's to say (nothing is flagged in what the applications ship): a new
    **Sensitive** flag on a dictionary item (Dictionary → an entry → Rule) covers every column carrying the item,
    on every screen, query and Explorer model — found as the data scope finds its columns (the screen column's
    item, the column's name, the name minus the JDE prefix). The same flag on a screen column covers a column
    without an item, or exempts one (`false`).
  - *The switch* is `[ai] hide_sensitive` (Administer → App → AI Assistant), off by default.
  - *What is then left out*: the flagged columns of the rows `sql_query` reads (the answer names the columns
    hidden, so the assistant can say so); a record's values on a write or an action card ("before", the record of
    a delete, the screen's confirmation and messages — the value the user asked to write is theirs and is
    shown); the page context (the clicked row, the column list, a filter typed on such a column); in the
    Explorer, a flagged field cannot be a row heading nor be read by a measure other than a count — it can be
    counted, and filtered on a value the user gives. The screens themselves are unchanged.
  - *What it does not cover* — to know before relying on it: what a user types in a question or attaches; a
    free-text column that is not flagged; what an API endpoint (`api_call`), an application's own tool or the
    operations tools return, since Liberty does not know their columns.

- AI assistant, writing through a screen:
  - **A record open in its form is not changed.** The form locks the record it shows; `screen_write` now refuses
    an update or a delete of a record somebody has open — the other user by name, or the user's own open form,
    which would otherwise write its old values back at its next Save. Said on the card before anything is
    proposed.
  - **A value far down a long list is no longer refused.** A lookup longer than its pool's row cap comes back
    cut, as in the form; when the checked value is not in the part read, the list is read again narrowed to that
    value before deciding.
- `[ai] max_iterations` — the tool rounds one question may use — defaults to **15** (8 before): a procedure that
  writes several records through its screens takes more rounds than a question (creating a JDE user: about
  eleven tool calls). An installation whose `app.toml` sets the value keeps its own.
- A screen's column filter and a role's data scope on a result column named like a reserved word (`ULUSER "USER"`
  on JD Edwards) failed like the assistant's filter did in 7.0.80 (ORA-01747, and ORA-01745 for the bind): the
  column is now referred to quoted in the three wraps, with a bind name of its own in the screen filter.
- Monitoring → Retention: the same squeezing as AI usage had on a short window — the list now keeps its height
  and the page scrolls.

## 7.0.80 — 2026-11-19

- **AI assistant: write through a screen.** Three new tools, off by default: `screen_form` (what a screen lets its
  user add, change, delete and run: the key, each column with its label, whether it is required or locked, its
  default and the values it accepts, and the screen's actions), `screen_write` (add, change or delete ONE record)
  and `screen_action` (run ONE action of the screen — a row menu's "Validate" / "Close", a toolbar's or a form
  tab's button). Nothing is done by another path than the screen's own:
  - a record is read first through the screen's read query, the form's rules are applied — a missing required
    column, a value outside its list, a column or a record the screen holds read-only (`editable_when`), a column
    that does not apply to the record are refused with the reason — and each statement runs through the function
    behind the screen's save: dictionary rules, sequences, the related 1:1 tables, the audit table, the data
    scope, the change package, the notification rules;
  - the screen's save hooks (`on_insert` / `on_update` / `on_delete`, the form's `on_save`) and its actions run
    on the server as the browser runs them — `run_query`, `call_api`, `call_plugin`, shared actions
    (`call_action`), `chain` / `if` / `loop` / `return`, binds from the record, a previous step or a built-in
    (`#LOGIN_USER#`…) — each step under its own permission and with the change-package capture of the screen.
    A `confirm` is the user's (below) and its message is shown; a `notify` message is returned; a value an
    action prompts for is given up front (missing and required: nothing runs); what only a browser does
    (`navigate`, `open_url`, `refresh`) is noted, and an action made of nothing else is not offered.
  Three locks, all needed: `[ai] write_tools` (Administer → App → AI Assistant), the new permission `ai:write`
  (Access → a role → Beyond the menus → AI) and the permission of each query, endpoint or plugin that runs, as in the
  screen. **Who confirms:** in the Liberty chat the tools only propose — the user gets a card (the record before
  and after, or the action with the screen's confirmation and what it runs) and nothing happens until Apply;
  over MCP the client (Claude) asks its user before calling a tool that is not read-only. As in the screen, a
  save, its related tables and its hooks are separate statements: a hook or a step that fails leaves what ran
  before, and the answer says so. A value taken from a query (a lookup) is checked against its list the way the grid's
  import checks it — the rule and the parameters that apply to that record, a list that cannot be read refused.
  Not yet: a form that runs actions when it opens (`on_load`) is refused with that reason.

- **MCP: a Claude Desktop extension, for a server that is not on the internet.** A custom connector is called
  from Anthropic's servers and so needs a public address. The profile's Access tokens tab now offers
  the **Claude Desktop extension** button (`liberty.mcpb`): opened with Claude Desktop, it runs a small bridge on the user's
  own computer that relays Claude's messages to `/mcp` with the user's personal access token — the server only
  has to be reachable from that computer (an internal address, a VPN). The file is built at download with the
  server's address filled in and carries no secret: the user pastes a token created in the same tab; a switch
  accepts a self-signed or company certificate. Nothing to install (Claude Desktop brings Node). The same rights
  as any MCP access: `mcp:use`, the user's permissions and data scope. `GET /auth/mcp/extension`.

- A filter given by column or dictionary item (the assistant's `sql_query` `filters`, a dashboard's filter) failed
  on a result column named like a reserved word — `ULUSER "USER"` on JD Edwards: ORA-01747. The column is now
  referred to quoted, by the name the database gives it.
- `screen_write` on a screen that is a tab of another record's form (Role Relationships under a user): the column
  linking it to the parent — hidden and locked in the form, which seeds it — must now be given on an insert and is
  accepted; before, giving it was refused and leaving it out wrote a record belonging to nobody. A record whose
  key holds a blank part can be named (the blank part given as an empty string), so it can be changed or deleted.
- AI assistant: a question that used all its tool rounds (`[ai] max_iterations`, 8 by default) ended on "no
  response" and an error — nothing for what the rounds had cost. It now ends on one closing answer, asked with the
  tools switched off: what was done, what was found, what is left, and that the user can ask to continue.
  Monitoring → AI usage shows such a turn as "Round limit". A procedure that writes several records needs more
  rounds than a question: raise `max_iterations` (Administer → App → AI Assistant) where the write tools are on.
 on a window too short for the whole page, the panels were squeezed instead of the page
  scrolling — the tools list cut, the latest questions out of sight unless the browser was zoomed out.

## 7.0.79 — 2026-11-19

- **MCP endpoint: sign in instead of pasting a token (OAuth).** A client given only the address of `/mcp` — a
  custom connector in Claude Desktop or claude.ai — now finds the sign-in by itself: the browser opens Liberty,
  the user signs in the usual way (password or SSO) and allows the client on a consent page; nothing to create,
  nothing to paste. Liberty is its own authorization server (OAuth 2.1 as the MCP specification lays it out:
  discovery under `/.well-known/`, client registration, authorization code with PKCE, rotating refresh token),
  and nothing is stored: the client's registration, the code and the refresh token are signed tokens. The access
  is the same as with a pasted token — the user's permissions and data scope, re-read at every call, permission
  `mcp:use` — and ends the same way: a password change, a deactivated account or the loss of `mcp:use`. The
  consent lasts `[ai] mcp_token_max_days`; after that the user allows the client again. A personal access token
  pasted as a request header keeps working (Claude Code, scripts). Behind a proxy, set `[app] public_url`
  (Administer → App) to the address users reach the server at: the addresses the sign-in publishes are built on it.

## 7.0.78 — 2026-11-18

- **Licence usage report.** A licensed installation tells the licence management tool, once a day, which
  environment it is, its version — the framework's (`liberty-next`) and, when the applications are installed, theirs
  (`liberty-apps`), one report each — and its number of enabled accounts — nothing else: no figure of the applications,
  no name, no data. It is sent by a nomaflow job the framework ships itself, `liberty-usage-report`, on purpose in
  the open: it is listed under Nomaflow → Jobs, each run shows what was sent and what the tool answered, a refused
  or unreachable send is the run's error, and it can be run now, paused or rescheduled like any job (its first
  change writes it into `jobs.toml`). The job exists only where there is a licence key; `[license] usage_url`
  (Administer → App → License) is where it reports — blank it and nothing is sent.
- `[app] environment` (Administer → App): what the installation is — "production", "test"… — named in that report.
- nomaflow: the framework can ship jobs of its own (`liberty.jobs.builtin`), added to the list unless `jobs.toml` has
  a job of the same id.
- AI assistant: **attach a file to a question**. A paperclip in the chat lets the user give the assistant a file to
  read: an image (a screenshot of an error), a PDF (a procedure), a spreadsheet or a CSV (a list to compare with what
  the installation holds), a text or log file. An image and a PDF go to the model as they are; a spreadsheet, a CSV
  and a text file are sent as text — the first sheet, the delimiter detected, cut beyond a size with a mark on the
  file. The assistant only reads it: nothing is loaded into a table, nothing is stored. The file stays with the
  conversation while it is open; the saved conversation keeps its name only, and a resumed question says its file
  is no longer there. `[ai] attachment_max_mb` (10; Administer → App → AI Assistant; 0 = no attachment). A file is
  input tokens at every question of its conversation.
- A server run from a checkout of the applications' repository (development) now knows the applications' version —
  from the repository's `pyproject.toml` — where it knew it only for an installed wheel or a materialised bundle:
  the usage report, the upgrade journal and the release-notes page name it.
- **MCP endpoint: `/mcp` was unreachable on a real server.** The endpoint answered `/mcp/` only; the bare `/mcp` — the
  address a client is given — fell to the application's page, which refuses a POST (405): Claude's connector check
  reported "Connecting to the server — 405". It went unseen because the tests ran without the page and followed the
  redirect that then exists. The endpoint is now routed at `/mcp` itself, ahead of the page. On 7.0.77, give the
  connector `https://<server>/mcp/` with the trailing slash. The OAuth discovery addresses
  (`/.well-known/oauth-protected-resource`, `oauth-authorization-server`) now answer a plain 404 instead of the page.

## 7.0.77 — 2026-11-18

- **MCP endpoint** (`/mcp`) — the assistant's tools from an external client: Claude Desktop, claude.ai or Claude Code
  reach a Liberty installation through a custom connector and act as a Liberty user. Nothing of the tools is written
  again: the client is offered what the user is offered in the chat, a call goes through the same permission checks
  and the same data scope, and every call is in the usage record (Monitoring → AI usage) under the `mcp` channel.
  The tools whose result is a card of the Liberty chat (the scaffolding proposals) are not offered; a tool that saves
  something says so to the client. Off by default: `[ai] mcp_enabled` (Settings → App → AI, applied without a
  restart). Needs the new `mcp` extra — the official `mcp` package — which `liberty-next[all]` and the image include.
- **Personal access tokens** — what a user gives the connector in place of a sign-in. A user holding the new
  permission `mcp:use` creates one in their profile (the new **Access tokens** tab, or `POST /auth/tokens`): it is
  shown once and not stored, valid 90 days by default and `[ai] mcp_token_max_days` (366) at most. The account is
  re-read at every call, so the token carries the user's rights of the moment, never more: it ends at its expiry,
  when the account is deactivated or loses `mcp:use`, and when the account's password changes — which is how a
  leaked token is ended (there is no list of tokens to revoke one by one). A personal token opens nothing but the
  MCP endpoint; the rest of the API refuses it. To connect Claude: a custom connector on `https://<server>/mcp` with
  the request header `Authorization: Bearer <token>`.
- AI assistant: `sql_query` runs a query the way its screen does. Since its first version the tool called the
  connector directly — a "bare SQL runner", as the route's own documentation put it — so everything a screen brings
  was missing: the column labels and formats, the screen's filters, the dictionary filters, the environment of the
  page. It now goes through the same function as the screens' route (`web/connectors.select_events`, extracted from
  the streaming route, which uses it too). The tool takes `filters` — `{column: value}`, sent as the framework's
  dictionary binds (what a dashboard filter sends): the connector finds the column, types and trims the value, with or
  without a screen; a range is `<column>_from` / `<column>_to`. A filter that matches no column is refused instead
  of being ignored. On a JD Edwards install, "the UDC types of system 01" or "the data item AN8" is one call
  instead of reading the table 200 rows at a time.
- `describe_instance` and `search_catalog` give a screen's connector when it is not the application's own (the
  assistant called `nomajde.f0004_get` for a query that is on `jdedwards`).
- AI assistant: the applications ship tools. `ai.toml` takes `[ai.<app>.tools.<id>]` — a function of the application's
  plugins (`callable = "module:function"`, one of the `j_` entry points), the description the model picks it by, and
  the permission the user needs (`plugin:<callable>` unless another is named). The model sees it as `<app>_<id>`, with
  the function's own parameters as arguments (types from the hints, descriptions from the docstring); `connectors`,
  `settings` and `ctx` are supplied by the server, never by the model. A tool is offered only to a user holding its
  permission, only when its application is loaded (a licensed connector without its key ships nothing) and allowed to
  the assistant; a function that is not a plugin entry point, or cannot be imported, is left out with a warning.
  Read-only by contract. Edited under **AI → Tools**, applied on a reload without a restart; `[ai] app_tools = false`
  (Settings → App → AI) switches them all off.
- Settings → AI: a save no longer drops what the page does not show — the starters per language (`l.fr`) were lost on
  every save, a screen's starter groups when its questions were edited.
- The grid's Summary view works on an Oracle query: its count column is named `_count`, which Oracle refuses
  unquoted (ORA-00911) — every summary on an Oracle pool failed. The name is now quoted in the generated SQL.
- AI assistant: the conversations are kept for the user. The chat drawer saves each conversation on the server (the
  per-user saved-views store, a new kind `chat`) instead of only in the browser: a **history** button lists them —
  resume, delete — and they follow the user from one device to another. What is kept is what the user saw (the
  questions and the answers); a resumed conversation reads its data again. 30 conversations per user at most, the
  oldest dropped.
- AI assistant: **notes**. Ask the assistant to remember something for later conversations — a convention, a
  preference, how a figure is defined — and it proposes a note on a card; nothing is saved until the user accepts
  it. The user's notes for the page's application (and those for every application) then ride with their questions.
  They are private to the user, listed and deleted in the same panel as the conversations (kind `ai_note` of the
  saved-views store).

## 7.0.76 — 2026-11-18

- Menus: an application is listed for what the user may open in it. **A change of behaviour for restricted users**:
  a dashboard entry was shown as soon as the dashboard existed and the Data Explorer page to everyone, so a user with
  the permissions of one application saw every application in the switcher — each with a dashboard that rendered
  empty and an Explorer with no model. Now a dashboard entry is shown to who can read at least one of its data
  widgets (or holds `dashboard:<id>` or the entry's `menu:<app>:<id>`; a dashboard of texts and links only stays
  shown), the Data Explorer page to who may use a model of that application (`explorer:<app>:<model>`), and links
  that need no permission (an open page, an external address) no longer list an application by themselves. Nothing
  changes for a superuser or a role holding `*`. To check a role: Settings → Access shows what it sees — the role
  editor follows the same rule (`GET /admin/access/menu-rules`). The AI assistant, which names the applications by
  this rule, follows.
- Image: the security fixes of the base system are applied at build (`apt-get upgrade`: apt, zlib) and `pyasn1` is
  0.6.5 — the release's image scan refused 7 HIGH findings, all with a fix available.
- AI assistant: an audit and usage record. Each question to the assistant is kept in `ly2_ai_call` (created at
  start-up, on the auth pool): who asked, from which application's page, the model, the tokens (input, output, read
  from / written to the cache), the time, how it ended, and each tool call — its name, what it was called on (the
  connector and query, the model, the keywords), whether it failed and why, its size and its time. **Never the
  question, the answer or a row a tool returned.** A question the user abandons half-way is recorded with what had
  happened; a store that is down never breaks a conversation.
- **Monitoring → AI usage** (superusers): the period in figures — questions, users, tokens with the share read from
  the cache, tool calls and failures, average time — by user, day, model and tool, and the latest questions with
  their tool calls (a click on a user narrows them). `GET /admin/ai-usage`.
- `[ai] usage_retention_days` (90; Settings → App → AI; 0 keeps everything): older questions are dropped with the
  notifications' purge, and the store is on **Monitoring → Retention** (size, preview, purge).
- AI assistant: the tools answer for the signed-in user. **A change of behaviour**: until now `ai:chat` alone let the
  assistant run every read query of the connectors it is allowed (the data scope applied, the permissions did not).
  Each tool now checks what the screens check: `sql_query` needs `sql:<connector>:<query>`, `api_call`
  `api:<connector>:<endpoint>`, the Data Explorer tools `explorer:<app>:<model>`; `list_connectors`,
  `describe_instance`, `search_catalog` and the playbooks show only what the user can open (a screen by its read
  query, a menu entry by the menu's own rule, a job by `job:<id>`) — an application with nothing for the user is
  not named at all, and a refusal says the same for a query that exists and one that does not. The operations and
  scaffolding tools are offered to superusers only. A user who had `ai:chat` without the `sql:` / `explorer:`
  permissions of an application gets fewer answers from the assistant: grant them, as for the screens.
- AI assistant: finding a query or a screen no longer means reading the whole catalogue. `list_connectors` lists the
  read queries only (a writable one was listed although the assistant can never run it) and, on an installation too
  large to list at once, returns an overview — the model then narrows with `connector` (one connector's list) or
  `search` (keywords on the name, label or description). `describe_instance` takes an `app`, and a new tool,
  `search_catalog`, finds a screen, a menu entry, a dashboard, an explorer model, a job or a playbook by keyword. On a
  large installation the full list was cut at the tool-result limit — the model could not see part of the queries —
  and was paid again on every round of the conversation.
- AI assistant: the conversation is cached as it grows. Within one question each tool round sent the earlier rounds —
  their tool results above all — again at the full input price; they are now read from the prompt cache (automatic
  caching on the request, next to the cache point on the system prompt). The evaluation runner shows the share of
  the input read from the cache.
- AI assistant: an evaluation set. `python -m liberty.ai.evals <case files>` plays questions against a live server
  (the account of `LIBERTY_E2E_USER` / `LIBERTY_E2E_PASSWORD`, so the permissions and the data scope are part of what
  is measured) and checks each answer: the tools called, texts and figures it must carry, no failed tool call. It
  reports the pass rate, the tool calls, the tokens and the time, and `--out` keeps the full results as a baseline.
  Run by hand before and after a change to the prompt, the model or a tool; the applications ship their cases.
- AI assistant: saving Settings → App no longer removes part of the assistant's tools. The save rebuilt the assistant
  without the instance tools — `describe_instance`, the playbooks, the Data Explorer and the operations tools — so
  until the next restart or reload it answered from the connector queries alone.
- AI assistant: `sql_query` has its own row cap — `[ai] sql_max_rows` (200 by default, Settings → App → AI). It
  inherited the pool's `max_rows`, which is sized for the grid (rows streamed): on a pool at 500 000 one question could
  read a whole table into a single tool result. Beyond the cap the result says `truncated` and tells the model not to
  count or add up the rows it got; the model can ask for fewer with `limit`.
- Pools: `[connectors] pools_path` in app.toml names a local file whose `[pools.*]` replace the same-named pools of
  connectors.toml (a pool it doesn't name still comes from there) — for the server, the CLIs (`liberty-ops` backup /
  doctor, `liberty-admin`, `liberty-connectors`) and hot reload; the Pools editor then saves to it. For a development
  machine whose connectors.toml is the apps repository's: its own hosts and passwords stay out of the shared file,
  while the connectors edited there are still committed. Unset (the default), nothing changes.
- The Pools and Connectors editors no longer flatten `${VAR}` references on a save: the editor reads the values
  resolved, so saving wrote back the resolved value — `${POSTGRES_HOST:-pg}` became the host it pointed at, and a
  later change of the environment had no effect on that pool. A value left as it was is now written as its
  reference again; one the user changed is written as typed. A password given as a `${VAR}` reference is no longer
  encrypted into an `ENC:` copy of the reference.
- `./start.sh` loads `config/app-dev.toml` when it exists and `LIBERTY_APP_CONFIG` isn't set — a developer's own
  settings (gitignored), so the committed `config/app.toml` stays as shipped.

## 7.0.70 — 2026-10-30

- nomaflow: the run detail has a **Back** button — to the page the run was opened from (the jobs list through a job's
  status, the runs list, a parent run); opened from a link, to the jobs list.

## 7.0.69 — 2026-10-30

- Accounts: a new password at the first sign-in. An account created — or reset by an administrator — with a temporary
  password ("Ask for a new password at the next sign-in" in Settings → Access, on by default for a new user;
  `liberty-admin create-user / set-password --must-change`) opens on a "Choose your password" page; until it's done the
  server refuses every call but the change itself (403 "password change required" — enforced on the server, not only
  on the page). Local accounts only: an SSO account is never asked.
- Sign-in: "Forgot password?". The user gives the username and the account's e-mail; when both match a local account a
  link is mailed — valid one hour, and once (it is bound to the password it was issued for). The answer is the same
  whether or not they match, so it never tells who has an account; requests are throttled per address. Offered when
  SMTP is set (`[notify]`); the link points at the new `[app] public_url` (Settings → App), else the browser's
  address. New public routes: `POST /auth/forgot-password`, `POST /auth/reset-password`.
- nomaflow: a step can be turned off for an install — `disabled_steps = ["SECURITY_LDAP"]` on the job, a checkbox
  in the step editor. It never runs, even when a run or a preset selects every step (the run dialog shows it off and
  not selectable); it is recorded as skipped, not failed. An operator setting like the schedule: the apps installer
  keeps it, and it doesn't make the job look changed (so the vendor's fixes to its other steps still arrive) — unlike
  a step's own `enabled`, the vendor's default a run may override.
- `./liberty apps` and `./liberty upgrade --apps` restart liberty-next after installing the wheel when the stack
  was already running: `docker compose up -d` only recreates a container whose configuration changed, so on an update
  the server kept the plugins and configuration it had loaded before, until a manual `./liberty restart`. A fresh
  install (the container created by that same `up -d`) is not restarted twice.

## 7.0.68 — 2026-10-29

- nomaflow: a step can let the job go on when it fails — `continue_on_failure = true` (on the step, or for every step
  with the job's `step_defaults`; a checkbox in the step editor). After its retries the step is recorded failed, the
  next steps run, and the run ends failed with "N step(s) failed, the others ran — <step>: <error>". For a job that
  chains independent work, where one part failing must not skip the others. Default unchanged: a failed step stops
  the job.
- API connectors: one server per environment. With several JDE environments on one SQL connector (`pools`), its AIS
  calls go to the AIS of the environment on screen — `pool` names the environment of the connector's own server,
  `targets` gives the other environments' servers (URL, user, password, token, TLS check; the endpoints stay shared).
  Nobody picks the server: it follows the environment chosen in the menu, a job step's `pool` (any step type now), and
  covers actions (`call_api`), plugins (`nomajde/ais.py`), `/api/http` and the assistant. A call for an environment
  of those connectors with no server is refused ("no target for pool …"), never sent to the default one (often
  production). Settings → Connectors → Environments edits them (passwords encrypted on save) and flags an environment
  without a server; so does Settings → Integrity. The apps installer keeps an install's `pool` / `targets` like its
  pools, and still brings the vendor's new endpoints in.
- Actions: a `confirm` step asks again. No screen passed the question dialog to the action runner (the form, the row
  menu, the toolbar, bulk edit), so a `confirm` only logged a warning and the chain went on without asking — nomademo's
  "Close this period?" / "Reopen this period?" among them.
- Actions: a `confirm` or `notify` message is filled like an `open_url` template — `{FIELD}`, `{INPUT.x}`, a chain
  path, the built-ins — and `#POOL#` names the environment the screen runs on: the pool picked in the menu when the
  screen's connector has it, else that connector's own pool — the one its AIS calls go to. "Reset the password of
  {ULUSER} on #POOL#?". (`/api/connectors` gives each SQL connector's default pool name along with its pool names.)

## 7.0.67 — 2026-10-29

- Record form: a date-time field (format `datetime` / `timestamp`) edits its day and its time — the date picker and a
  time field (`hh:mm` or `hh:mm:ss`) — instead of the day only, which saved it at midnight (`common/DateTimePicker`).
  Read-only, a date-time with a time zone shows in local time, like the grid (it showed the raw UTC value).
- Writes: a `SYSDATE` stamp takes the dictionary's date / time format when the screen shows the column with another
  format — a JDE time displayed as a plain `number` (F00950.FSUPMT, F95921.RLUPMT, F0004.DTUPMJ…) got the raw
  date-time, which Oracle refused for the NUMBER column (ORA-00932). Every "Update or insert" import of F00950 failed
  on it (its update probe does not send the time); since June.
- Import dialog: the rule check loads the lists of values each row needs — a lookup the grid had not loaded yet (an
  Import opened as the screen opens) or a list narrowed by the row's own values — instead of skipping it and passing
  the row as valid (`ZZ` went through as a language). A list that cannot be loaded makes the row an error.
- Record form: when a lifecycle hook fails after the row is written (an `on_insert` API call answering an error, with
  `stop_on_error`), the form stays open with the error — the refresh closed it and hid the message. `onSaved` only
  refreshes now; the form closes itself after a successful save or delete. A tab action asking for a refresh still
  closes the form (left open, it would keep the values it loaded and a later Save would write them back).
- Record form: a tab action whose prompt is cancelled reports nothing — it showed "<action> · OK".
- Bulk edit: "Clone row" and paste keep every value, keys included, except a column filled by a `SEQUENCE` (its
  `rules`): left empty, the insert takes a new one — and the 1:1 related rows follow the new key (the save looked the
  parent key up in the wrong case and the related insert failed on its foreign key). Columns carry `sequence`.
- SQL editor (and every read): a binary value (an Oracle BLOB) comes back as `(binary, N bytes)` — the JSON encoder
  failed on it and the request ended in a bare HTTP 500; the SQL editor answers any other driver error with its
  message.
- A link opened in a fresh browser (no application remembered yet) opens its page, its application selected — it
  landed on the first application's home.
- Formats `url` / `email` / `color` (dictionary entry or column): the grid shows a link opening in a new tab, a
  `mailto:`, a colour swatch beside the code; the record form's input gets an open button, or a swatch opening the
  system colour picker. Only safe values: a link is `http(s)` only (`www.…` gets `https://`), an e-mail must look
  like an address, a colour is a hex code or `rgb()` — anything else stays text. Sort, filter and export keep the raw
  value.
- Dates: a themed date picker (`common/DatePicker`) replaces the browser's own calendar — white, and different on
  each browser — in the record form, the grid's bulk edit, the grid's column filters and the Data Explorer's filters:
  a field where a date can still be typed (an impossible day goes back to the value) and the period picker's month
  calendar, with Today and Clear. The value stays an ISO date. The calendar is shared (`common/MonthGrid`); its title
  opens a month / year chooser (the 12 months, the year by arrows or 12 at a time) — in the period picker too — so a
  date a year away is three clicks, not twelve. A column filter on a date-time with a time zone compares on the local
  day, the day the grid shows. The Data Explorer's date-time fields filter with it too (by day).
- Data Explorer: a day in a filter on a date or date-time field is that whole day — `≤` / the end of a "between" keep
  that day's rows after 00:00, `=` / `≠` mean in / out of that day (they compared with midnight).
- Dates: a date-time carrying its time zone (a PostgreSQL `timestamptz`, `…+00:00`) shows in the browser's local time
  (`2026-10-29 00:54:08`), like the period filter's days — it showed the raw UTC value, a check made at 00:54 in
  Paris reading as the day before. Values without a zone (Oracle `DATE`, JD Edwards dates) show as they are.
- The period in the advanced filters fills its field like the other inputs, at their height (it left a gap and sat
  higher than its neighbours).
- Screens: a date column in the advanced filters is a period — the dashboards' date picker (presets and a two-month
  calendar), sent as `<COL>_from` / `<COL>_to` — instead of one exact date. A column's new `filter_period` (Filter
  group of the Visual Designer) sets the preset the screen opens on (`last7`…; blank: every row); the first automatic
  run already applies it. A drill or link passing a date on a date column opens that one day.
- Periods on a date column: a period ending on a day covers that whole day (`< the next day`) — a date-time column,
  or a date column holding a time (Oracle `DATE`, a timestamp declared as a date). It used to stop at 00:00 — a period ending today, or a single day, dropped that day's rows — on the screens and on the dashboards.
- Development: end-to-end regression tests (`frontend/e2e/`, Playwright, `npm run e2e`) drive the data screens on a
  live server and check what they save in the database — the record form (add on several tabs, duplicate, delete),
  bulk edit (add, change, clone, delete), the lifecycle actions and the row menu; test records only, never run in CI.
- Record lock: a record opened in another tab or by another user now opens read-only with the "locked by" banner even
  when this tab connected after the lock was taken. The server refused the second lock, but the browser only knew of
  the locks taken while it was connected, so the form stayed editable.
- Visual Designer: a save rewrites only the screens that changed. Every other screen keeps its table as it is in
  `screens.toml` (the keys the model ignores — a screen-level `l` —, an explicit `key_columns`), and the edited one is
  written without its default values, in the file's key order — editing one label changes one line. The save used to
  write every default of every screen (the file grew by 15 %: 30 724 → 35 300 lines on the apps' file) and dropped the
  keys the model ignores.
- Internal (no change of behaviour): `liberty/web/admin.py` (3 800 lines) is the package `liberty/web/admin/`, one
  module per section (versions, builders, assistant, module catalogues, theme, jobs, app settings, usages / packages,
  proposals, clone, delete, rename…) — the routes register in the same order, every name stays importable from
  `liberty.web.admin`; the SQL connector's pure text helpers (ORDER BY split, aggregate / filter wraps, schema / dblink
  placeholders) are `liberty/connectors/sqltext.py`. Frontend: the SQL Wizard's parser and generator are
  `services/sqlParse.ts`, the data grid's column helpers `resultColumns.ts` and its inline-edit cell `EditCell.tsx` (all
  with tests), its row context menu the hook `useRowMenu.tsx`, its batch edit (pending edits, new / deleted / selected rows,
  the clipboard, the Save and its row hooks) the hook `useBatchEdit.ts`, its import (file, Import dialog, paste:
  header mapping, rule validation, lookup return-fill) the hook `useImport.ts`; the record form's row lock is the
  hook `useRecordLock.ts`; the action prompt (`prompt_fields`), copied in both, is one hook `useActionPrompt.tsx`, and the builders share their page frame, toolbar and empty line (`common/builderShell.ts`).

## 7.0.66 — 2026-10-29

- Developer reference → Impact: every configuration entity (pools, connectors, queries, API endpoints, dictionary
  items, screens, menu items, charts, dashboards, shared actions, Explorer models, jobs, notification rules, AI
  blocks) with what it uses and what uses it, followed through — what a change reaches, counted by kind (a query →
  its screens → the menu items opening them, the charts → their dashboards, the jobs and actions running it); the
  used-by tree, the direct uses and everything the entity needs; a node re-centres the view (with Back), "Open in
  editor" goes to its builder; the entities nothing points at (entry points excepted) and the references to
  undefined entities are listed (`/admin/dev/impact`). The links are the dependency walk of Package & Deploy.
- Package & Deploy / promotion: a menu item now carries its target — the walk followed only the v1 item types
  (table / form / chart), so a `screen`, `query`, `endpoint` or `job` item reached nothing but its connector; a
  dashboard named `<app>.<id>` (as menus name it) resolves in its app instead of the first app holding that id
  (`overview` exists in several); a notification rule carries the screen or the jobs its trigger names.
- Developer reference → Command line: every command the package installs, read from its entry points and its
  argument parser — what it does, its usage (copy), the options of every command, each sub-command with its arguments
  (value, default, choices, required, repeatable); left, the commands with a search (`/admin/dev/cli`). The technical
  report's command-line section is built from it and now lists each command's arguments. `liberty-crypto` and
  `liberty-license` build their parser in `build_parser()` like the other commands.
- Developer reference → Impact: the groups on the left start folded, with Expand all / Collapse all; a search or the
  unused filter opens the groups holding matches.
- API documentation: the responses of the main read routes — connectors (list, describe, run a query, call an
  endpoint, schemas, import), menus, screens, the external addresses, the Data Explorer (models, a model's fields,
  aggregate and detail queries, saved analyses / dashboards) and nomaflow (jobs, run now, runs, a run's detail) — are
  documented (`/docs`, Developer
  reference → API: the Response section). Documentation only: declared beside the error responses, the routes return
  exactly what they did; a test validates each route's JSON against its model so the documentation cannot drift.
- Developer reference → Command line: the scripts on the left start folded, with Expand all / Collapse all.
- `liberty-crypto` no longer has a `decrypt` command: a secret is never printed back in clear from the command line
  (a terminal, a log, the shell history holding `--master-key`). Nothing used it — the server, the pools and the
  jobs (nomasx1's LDAP and audit-trail steps reading `settings_applications`) decrypt in their own process; `encrypt`
  and `is-encrypted` stay. To change a secret, encrypt the new value.
- Documentation reports: every report built is kept on the server (`<config dir>/.reports/`, next to `.versions/`, so a
  backup carries it) with who built it, the language and the sections; the report's page lists its kept copies to
  download again or delete (`/admin/dev/report-copies`), the Retention page shows their number and size. A copy
  that cannot be written never blocks the download.
- Developer reference → API: a route's request / response example is no longer squeezed to one line in its detail
  (the block shrank when the detail scrolled); the same for the error list of the grid's Excel import.

## 7.0.65 — 2026-10-29

- Developer reference (a new page in the sidebar, superuser; documentation, nothing is edited there):
  every setting of app.toml, read from the running code — sections on the left with what is not in
  the UI yet, the grid on the right (type, the screen that edits it or why it stays in the file /
  the environment, the modules that read it, default; filters, export), and a row opens the detail
  with each line of code that reads it (`/admin/dev/config`).
- Settings → App: every setting of app.toml is now set from the screen — new sections Server log
  (console format, the file on disk or off, its size and rotation), Sign-in (accounts store and
  pool, token issuer and lifetimes, sign-in throttle), nomaflow (on / off, pool, run log lines,
  work area, largest upload) and Change packages (on / off, pool, retention); the sub-path
  (`base_path`), the OIDC attributes read from claims and the session secret (stored encrypted), the
  Explorer tools of the assistant, the inbox pool. What stays in the file — the paths of the
  configuration files, the signing algorithm, the master key and the JWT secret — is listed
  read-only with the reason. A test now fails when a new setting is neither editable nor explained.
- Settings → App: editing only the notification settings now enables Save (they were left out of
  the unsaved-changes check).
- Developer reference → API: every route of the running server — method, path, summary, the module
  it belongs to (by category: Access, Workspace, Features, nomaflow & deployment, Settings,
  Operations, Assistant) and the access it requires, read from the code (public, any signed-in user,
  superuser, or the permission it checks such as `sql:{connector}:{query}`); a route opens on its
  handler (file:line), description, parameters, request (its fields and an example JSON) and
  response (from the declared models); links to /docs and /redoc (`/admin/dev/api`).
  Configuration now shows each setting's label as in its screen.
- Developer reference → Data model: the framework's own tables (accounts, nomaflow, change packages,
  saved views, notifications — from their models: columns, types, keys, references) and each
  connector's declared tables — the physical table its read query selects from, its key, its queries,
  the screens / dashboards / charts / jobs / Explorer models that use it, the related tables (the screens' nested tables,
  clickable) and its columns with the dictionary's labels and the screens showing them
  (a table no screen shows — a dashboard's query — reads its columns from its SQL's select list)
  (`/admin/dev/data`). Configuration: the header counts what is edited in a screen, what stays in
  the file / environment and what is not in the UI, and a status filter replaces the checkbox.
- The Liberty Next workspace (superuser): the framework's pages are no longer listed under every application's menu —
  they form a workspace of their own, picked in the application switcher like an application or with the new button
  of the top bar (which returns to the last application). The Settings page is split: each editor is its own page
  (`/liberty/<page>`, every one with the "reload the configuration" button), grouped by purpose — Build, in the order an
  application is made (screen assistant, connectors, dictionary, screens, menus, actions, charts, dashboards, Explorer
  models, report templates, notification rules, AI, integrity), Administer (app, pools, access, theme), Operate (monitoring, jobs), Deploy (package,
  changes, history), Document (developer reference, documentation reports, release notes). Package, Changes and
  Integrity leave the nomaflow application (liberty-apps 0.1.3). The former `/settings?tab=…` and `/nomaflow/package |
  changes | integrity` links redirect to the new pages; the editors open on the last application used; messages that
  pointed to "Settings → …" name the new place.
- Liberty Next → Document → Documentation reports (superuser): the implementation report and the technical report,
  picked from two cards; the sections to include, the language, the cover's date label, PDF or Markdown (`/admin/dev/reports`). The
  technical report documents the release from the running code (architecture, data model, configuration reference
  with its gaps, API with the access of every route, command lines, packaging, code references); the implementation
  report documents this install (enabled components, applications and menus, screens, connectors and pools with their
  load state, dashboards / charts / Explorer models, jobs, notification rules, roles and users, dictionary, settings
  and API as appendices), secrets masked.
- PDF reports: a table with long identifiers (query names, paths) no longer runs past the right margin —
  the cells wrap them after `_`, `.` or `/`. Developer reference → Configuration and the technical report
  show a default path as `${LIBERTY_APPS_DIR}/…` instead of the absolute path of the server.
- Installable as an app (PWA): Chrome / Edge offer "Install" and Safari "Add to Dock" — Liberty Next opens in its
  own window, named after the instance (the theme's app name). The service worker caches nothing: every request goes
  to the server as in the browser, so a release is used on the next load and no data stays on the device. Needs
  HTTPS (or localhost); works under `[app] base_path`. Icons 192 / 512 px, maskable and Apple touch.
- nomaflow without superuser: `nomaflow:view` follows the jobs (list, schedule, runs with their log and files),
  `job:<id>` (`job:*` for all) runs a job, uploads its file and cancels its runs — the permission a job menu item already
  asks — and `nomaflow:edit` creates, edits, deletes, pauses and resumes jobs and applies the change
  (`POST /admin/jobs/reload`, the jobs part of the reload); edit includes view. The retention / missed-schedule
  policies, their manual runs and the job export stay with a superuser. Granted in Access → Other access → nomaflow; the
  nomaflow menu pages show only to who holds view (or a menu allow), and the nomaflow application appears in the picker
  with its connector (`sql:nomaflow:*`). Editing jobs is a strong grant: their steps run SQL and allow-listed Python
  without row scope. The Run-with-parameters dialog reads only the job run (`GET /admin/jobs/{id}/definition`).
- Module catalogues (catalogue v2, step 1): a `[[modules]]` block beside the presets describes a whole application
  module — one screen per table with its key, grid columns, dialog tabs and detail tabs (the child screen and the key
  it inherits), and the menu folder — columns named by data item, the JDE prefix resolved later from the live schema
  (`liberty/modules.py`: model, loader, validation of the detail graph). Apply a module
  (`/admin/assistant/modules`, `…/{id}/preview`, `…/{id}/apply`, superuser): the preview reads the live tables and
  says, per screen, the prefix found, the columns, the data items the table lacks, what is new and what exists; the
  apply writes the new read queries (`<screen>_get`, ordered by the key), the read-only screens with their detail tabs
  (filtered on the inherited key, hidden), the menu folder and items — additively, what exists is never overwritten,
  the three files validated before any is written — then the dictionary entries of its tables under the app's scope
  (JDE labels, formats, UDC lookups) and a reload. A table or a key column not found blocks it. A detail can be
  one-to-one (`cardinality = "one"`: the child's form as a tab, not a grid); a screen can join a lookup table for a
  few columns (`[[modules.screens.joins]]` — the address's name on a customer list), placed in the module's column
  order; `filters` names the columns of the advanced filter panel (filtered in the database before the rows are
  loaded, joined columns included); `?replace=1` rewrites the module's own queries, screens and menu items in place.
- A `read_only` screen with a dialog opens it on a row again (view-only: fields disabled, no Save / Delete, its
  detail tabs read-only) — the grid only opened the dialog when the screen had an update or insert query.
- Screen Assistant → A module: the module catalogue (search, groups), the preview read on the live tables (per
  screen, as a tree of its details: table, prefix, columns, data items the table lacks, new / exists / replace; the menu;
  what blocks it), Replace with its warning, Apply — the sidebar refreshed, then Open the module's first screen.
- Detail tabs (nested table / form) take their link values from the whole loaded row, not only from the dialog's
  fields — a link column the screen keeps out of the form (a detail's key) was dropped, and the tab then filtered on
  part of its key and showed other records' rows (Who's Who → Email listed every address's line-1 email); a tab whose
  link is incomplete now loads nothing.
- A `read_only` screen takes no record lock (it writes nothing; its dialog showed "Locked by …" to the next reader).
- A read-only lookup field shows its description beside the code, and a grid lookup cell finds its description when
  the stored code is shorter than the JDE UDC key (`"C"` against `"       C"`) — the trim-tolerant match the dropdown
  already applied (`matchOption`).
- A shared grid view that lists a LOOKUP / ENUM column keeps its description column right after it (`<col>__lookup`),
  unless the view places it itself — a view naming the code hid the label the grid shows beside it by default.
- Apply module: the grid's columns go in a default view; the dialog-only columns are no longer `hidden` (the dialog
  dropped a hidden column's field — the Flags / Category codes / Related addresses tabs were empty).
- `open_url` action: open an external address from a row menu, a toolbar button, a dialog tab, a drill column or a
  chain — `url` is a template (`{COLUMN}` from the row / form, prompt fields, chain paths, URL-encoded; `#LOGIN_USER#`
  and the other built-ins; a leading placeholder is the address itself), `new_tab`
  (default on), the prompt-before-fire of `navigate`. Only http(s) addresses and paths of this server are opened —
  refused at load and checked again on the filled URL. A lone `open_url` in a row menu fires from the row handle. A
  `url` menu item opens an address in a new tab (shown unless the menu denies it). The action editors offer it.
- Liberty Next → Administer → App: the `[app]` settings in three groups — Server (name, host, port, log level, hot
  reload, Oracle thick mode, base path), Display (default language and period, page size, dashboard cache, tabs,
  drill-downs) and External addresses; app.toml unchanged. The page lists its sections in alphabetical order
  (of the current language), the read-only deployment list last.
- External addresses (`[app] external_urls`, Liberty Next → Administer → App): named addresses of the systems an
  install links to — `JDE_WEB = "https://jde:8080/jde"` — used as `#URL.JDE_WEB#` at the start of an `open_url` / a
  `url` menu item, so shipped screens carry no customer address; served to signed-in users (`/api/external-urls`),
  live on save. An address the install did not set leaves no URL (refused, never opened as a local path).
- Module catalogues: a screen's `row_menu` (as in screens.toml); an `open_url`'s `{ITEM}` placeholder names a data item
  and becomes the physical column (`{AN8}` → `{ABAN8}`).
- nomaflow job editor: saving a job rewrites only the jobs that changed. The editor receives every job with its
  `${…}` references resolved, and a save wrote them all back — one server's paths (`${LIBERTY_APPS_DIR}/…` turned into
  `/srv/…`) landed in every other job of the file; the unchanged jobs now keep their text as it is on disk (comments,
  `${…}`, `step_defaults`), and the edited job gets its `${…}` references back where the value still matches.

## 7.0.64 — 2026-10-28

- Package & Deploy: an import can be previewed (`/admin/import-package?dry_run=true`): the plan
  lists every entity — new, changed (with its fields before / after), identical, kept (`override
  = true` here), skipped, removed — with warnings when the package comes from a newer framework or
  carries `ENC:` values this instance's master key can't decrypt. An apply returns the same plan.
- Package & Deploy: a package now also carries shared actions, Data Explorer models (with their
  analyses), notification rules, nomaflow jobs and an application's AI starters and playbooks.
  A job that already exists on the target keeps its schedule, enabled flag, timezone, presets,
  alerts, retry, log level and timeout; a new job arrives disabled.
- Package & Deploy: a package is built from the files as written (unset values and `${VAR}`
  references kept), and a connector's queries, tables, sequences, lookups and endpoints are
  imported one by one — importing a package no longer replaces a whole connector (its other
  queries were lost), and a screen's queries ship even when its connector isn't selected.
  `connectors.toml` and `jobs.toml` keep their comments through an import.
- Settings → Package: Import previews the package as soon as it is picked (and again when the
  strategy changes): counts per state, the warnings, then each file's entities — what changes
  first, identical ones on demand — and a changed entity opens on its fields, here now / after the
  import; "Apply N change(s)" then writes it and shows the result. Build offers the new kinds:
  Explorer models, nomaflow jobs, notification rules, shared actions, the assistant per application.
- Promotion to another instance (API; the screens follow): `[promotion.targets.<name>]` in
  app.toml — the target's URL (with its sub-path) and a local superuser account there, the password
  stored encrypted (`/admin/promotion/targets`, a sign-in test per target). `POST
  /admin/promotion/push` builds a config package (the Package selection; connectors, pools and API
  endpoints stay the target's unless picked) or takes an approved change package, signs in on the
  target and returns its preview — or applies it there. An applied promotion is kept in a history
  (`<config>/.promotion/`, `/admin/promotion/history`) and marks the change package exported.
- "Promote to…" on Settings → Package (Build) and on an approved change package (nomaflow →
  Changes): pick a target instance — it previews at once (the package's plan with its diffs, or the
  change package's report where a conflict or an unverifiable change can be forced) — then "Apply on
  <target>". Package → Promotion edits the target instances (Test signs in there) and lists the
  promotions applied from here; a row opens on the target's report.
- Changes → Apply: a change whose drift can't be verified (no read query) can be forced — it never
  applied before, the force box only showed on conflicts.
- Deployment: the database can live on a PostgreSQL server outside the stack. At install,
  `./liberty install full --db external --db-host H [--db-port P] [--db-user U] [--db-name D]
  [--db-password-env VAR]` starts no bundled Postgres; later, `./liberty db external --host H …`
  moves an install (the app's default pool rewritten, the pools that named the bundled server —
  the apps' — moved, the bundled Postgres stopped with its volume kept) and `./liberty db
  embedded` comes back. Recorded in the compose chain (`docker-compose.external-db.yml`,
  `docker-compose.no-embedded-db.yml`) and `.env`, so start / upgrade / backup follow it;
  `./liberty db dump` takes a `pg_dumpall` of the bundled Postgres to carry the data over;
  `status`, `doctor` and `backup` show where the database is. New `liberty-admin set-default-pool`
  and `retarget-pools`.

## 7.0.63 — 2026-10-28

- Monitoring → Server log: the server log is now kept on disk — a size-rotated JSON-lines file
  (`[app] log_file`, default `<config dir>/.logs/liberty.log`; `log_file_max_mb` 10,
  `log_file_backups` 5) fed by the framework, the apps and the libraries' warnings, whatever
  launches the server; a burst of the same message is written once with "repeated N times". The
  page searches it (level, module, text in the message / logger / exception / request id,
  period), opens an exception, filters on one request, exports the matches as text and downloads
  the files; the levels per module change at once and are saved to `[app] log_levels`
  (`/admin/logs`, superuser). The live view stays as the first tab.
- Monitoring → Retention: every store the server keeps growing in one place — job runs, job
  files, notifications, config versions, change packages, saved views, the server log — with
  what it keeps, where that is set, its size, a Preview (a dry run: what would go, nothing
  deleted) and Run now (`/admin/retention`, superuser). Change packages get a policy:
  `[changesets] retention_days` (0 = keep, the default) deletes exported / promoted packages and
  import logs older than that, checked with the notifications retention every six hours; drafts
  are never touched. Saved views are the users' own work: shown, never purged.
- Sidebar: "Open on hover" — the menu folds to its icons and floats over the page while the mouse
  is on it (picking a page folds it back); "Keep open" returns to the fixed menu; remembered per
  browser.
- Menus: a start page per role — `home_by_role = { auditor = "<menu item>" }` on an app's
  connector: a user lands on the item of their first role listed there, else on `home`.
- An installable web app manifest (`/manifest.webmanifest`, public) named after the instance (the
  theme's app name, else `[app] name`).
- Profile: no Security tab for a single-sign-on session (no local password).
- Dropdowns: options with a group sit under a header per group — the Data Explorer's models per
  preset module ("JDE · Accounts Payable": a preset's `group`, or a model's own `group`), else per
  application (the closed picker shows the group too), a data-scope rule's columns per
  connector; an optional × clears; a compact size. A multi-value dropdown (chips on the trigger, "Select shown", Clear),
  first used for a notification rule's jobs.
- A placeholder picker beside templated fields: the { } button lists the tokens and inserts the
  one picked at the caret — a notification rule's subject, body and link (the job or screen
  event's fields), a notify step's subject and body.
- Grid column filters: a coded column (an enum) picks several values at once and takes a code
  typed beyond its list; a lookup column keeps its single picker. A saved view holding one value
  still opens.
- Grids: `wrap = true` on a screen column wraps long text over several lines instead of cutting
  it; a screen's `page_size` sets its grid's rows per page (else `[app] default_page_size`); the
  rows-per-page picker is the themed dropdown.
- Views menu: "Reset to shipped" brings the grid back to the screen's default shared view, else its
  base layout.
- Serving under a sub-path behind a reverse proxy: `[app] base_path = "/liberty"` (restart) — the
  page, its assets, the API, downloads, the live socket and the links resolve under it, whether
  the proxy strips the prefix or not; the URLs the server builds (the single sign-on callback)
  carry it. Every download and upload now goes through the API client (the session refresh
  applies).
- Fix: nomaflow → Jobs → Export downloads the job's package again (it called a wrong address
  without the session and did nothing).
- Monitoring, Settings → Package and Settings → Access pick their views from a row of cards — an
  icon, the name and one line on what the view is for — instead of plain tabs.

## 7.0.62 — 2026-10-28

- nomaflow: the spreadsheet / CSV uploaded for a run can be downloaded again — under the
  `file_load` step on Run detail, and on the user's job page ("File loaded"). Uploads are kept in
  the job's work area; `GET /admin/jobs/runs/{run}/inputs/{step}` and
  `GET /api/jobs/{job}/runs/{run}/inputs/{step}` serve them.
- nomaflow: the retention sweep now also deletes the job work area's old files — uploads, rejects
  reports, reports, exports, and the file_load watched folders' `done/` / `failed/` archives —
  older than `[meta.retention] files_days` (blank = the runs' `days`, 30 by default; 0 = keep the
  files). **On upgrade, files older than 30 days go at the first sweep** unless `files_days` is
  set; an export's copy in its `export_dir` is never touched. Set it in the Retention panel; the
  sweep reports the files and bytes deleted. Saving the retention policy no longer fails on a
  blank field.

## 7.0.61 — 2026-10-28

- Jobs: a plugin report step (`report:<scope>:<id>`) takes the run's job params and user
  parameters on top of its own `params`, typed by the report's declared parameters.
- Dashboards: the page grows and scrolls to its end; a full-width links card shows all its links;
  more sidebar icons for the app menus.
- Jobs: a user parameter without `step` is a job-level parameter, passed to every step; its
  choices can come from a read query (`choices_from = "query:<connector>/<query>:<value>:<label>"`).
  The admin "Run with parameters" dialog offers the same dropdowns.
- nomaflow: the jobs list is searchable (id, description, tag), filtered by application, status
  and tag (kept per browser), grouped by application with collapsible groups, one line per job
  with icon actions.
- Jobs: a `job` menu item can pin one of the job's presets (`params = { preset = "…" }`); the
  user's page runs it with that preset's parameters and step switches.
- nomaflow: the Schedule page lists the upcoming runs day by day with the schedule in words
  ("every day at 03:00"), then the schedules switched off; the jobs run by hand only are folded
  away. No more "Back to jobs" button. The sidebar no longer highlights Jobs on the Schedule page.
- nomaflow: picking a preset in "Run with parameters" starts from the job's saved values, as the
  scheduler does; it no longer keeps the steps the previous preset switched off. Jobs tagged
  `main` are listed first, in a "Main jobs" group.
- Config merge: `merge_jobs` / `merge_jobs_file` merge a shipped `jobs.toml` per job — the
  product's steps refreshed, the operator's fields (enabled, schedule, timezone, presets, alerts,
  retry, log level, timeout, parameter values) kept; a job gets an `override` flag. Used by the
  apps installer.
- Jobs: `for_each = "<param>"` runs a job once per value when that parameter holds several (a
  list, `"1,3"`, or `"all"` = every choice of the user parameter of that name), one run after
  another, each with a single value; a scheduled fire or preset with `"all"` covers every value.
  A user parameter with `multiple = true` shows as checkboxes with "All", on the user's page and
  in "Run with parameters".
- nomaflow: a Job Runs page (`/nomaflow/runs`) replaces the generic grid: search, job, period
  and state filters (the state chips count the runs), runs grouped by day with their parameters
  (the application of a per-application run), trigger, duration, rows, the error under a failed
  run and a progress bar while one runs; it refreshes itself while a run is going. Backed by
  `GET /admin/jobs/runs`. The Run detail page loses its back buttons.
- Sidebar: a `shieldalert` menu icon.
- Connectors: a field may hold an `${ENV}` reference even when it is a boolean or a number
  (`verify_ssl = "${JDE_AIS_VERIFY_SSL:-true}"`): saving connectors in Settings, the delete with
  dependencies, the scaffold and the API test now validate the values as the runtime resolves
  them (they refused the file before). The API connector editor shows and keeps such a reference
  for the TLS check.
- Config merge (apps upgrade, Package & Deploy): a shipped value that is a whole `${VAR}` or
  `${VAR:-default}` reference belongs to the install — the live value wins, booleans, numbers and
  the install's own reference included (several AIS connections, each on its own variable). Before, a TLS check switched off in Settings was switched back on.
- Jobs: a deadline — `alerts.finish_by = "07:00"` (the job's timezone). On a day the job is
  scheduled, a successful run must have finished by then; otherwise the new `late` job event goes
  to the notification rules and the job's alert recipients, saying whether the run is still going,
  failed or never started. Checked with the missed schedules; set in the job editor (Alerts).
- Dashboards: chart and table widgets carry their title and description inside their card, like
  the other widgets.
- nomaflow: a reload no longer leaves the "All" of a per-value run on the previous connectors.
- Dashboards: a `jobs` widget — the nomaflow jobs (the ids listed, or every scheduled job, by
  tag) with the next fire or "paused", the schedule in words, the last state, and Run now /
  Pause / Resume. Superusers only (dropped for anyone else); the dashboard editor offers it.
- nomaflow: pausing or resuming a job (`POST /admin/jobs/{id}/enabled`) edits that job in
  jobs.toml and re-registers its schedule, without a full reload; the Jobs page uses it too. The
  job editor's Alerts block is laid out on a grid again.
- Jobs: a `file_export` step — a named read query written to an xlsx or csv file in the run's
  work area (the `notify` step attaches it, Run detail downloads it), optionally copied to
  `export_dir`. Binds from the run parameters and templated `params`; the file name and folder
  take `${params.x}` / `${run.id}`; the rows stream from the database, headers are the column
  labels. A form in the step editor.
- nomaflow: on a user's job page, the Run button lines up with the fields.

## 7.0.60 — 2026-10-28

**Data Explorer: models shipped by the presets, dictionary entries in one click**
- A Screen Assistant preset carrying `app` + `explorer = true` ships a Data Explorer model by
  default (`explorer.<app>.<preset id>`): listed with the others, built from the preset at first
  use, never written to `explorer.toml`. Declare a model on the same preset to customise it. A
  preset table takes a `label` (the entity label) and a `cardinality` (`one` for a lookup joined to
  a transaction hub: a plain LEFT JOIN).
- The JDE catalogue ships eight new preset files — General Accounting, Accounts Payable, Accounts
  Receivable, Inventory, Sales, Manufacturing, Product Data Management, Product Costing — from the
  Oracle E1 data models; the fifteen "full" presets (Address Book included) ship their model.
- Applying a preset in Settings → Explorer creates the dictionary entries its tables lack (the
  assistant's Dictionary step, filed under the app: a JDE source gets its data dictionary
  descriptions). On the Explorer page a superuser sees how many columns show their raw name and
  creates the entries in one click (`POST /admin/explorer/{app}/{model}/dictionary`).

**JDE amounts: the data dictionary's decimals**
- New dictionary format `jdenumber` with a `decimals` entry field: a JD Edwards amount stored
  without its decimal point (F9210.FRCDEC) reads as the real value, writes back as the stored
  integer, and filters / explorer bounds are bound in real units; explorer sums and detail
  columns are scaled in SQL, the result columns carry `decimals` and the Explorer table shows
  exactly that many places. `decimals` on the other numeric formats is the places shown.
- The dictionary scan (the assistant, the standalone page, the explorer preset path) reads
  `DD_DECIMALS` from the per-table JDE query; the review tables get a Decimals column. The apps'
  `dictionary_data_items_for_table_get` now emits `jdenumber` / `jdedate` / `integer` types,
  the decimals, the size and the justify rule next to the UDC lookup rule.

**Jobs for users: a menu item that runs a job and shows its log**
- Menu item type `job` (target = the nomaflow job id, permission `job:<id>`, `!job:<id>` hides
  it): the leaf opens the job's own page — the description, one file picker per `file_load`
  step, Run, the run's log followed live, the previous runs with their state, duration and
  files. Routes under `/api/jobs/{id}` (the job, upload, run with the uploaded files only, a
  run's detail and files); nothing else of the nomaflow control plane is exposed. Settings →
  Menus offers the jobs as targets; Settings → Access has a Job rule family.
- The apps ship the menus: nomademo gets an Import folder (items, companies, a month of sales,
  refresh periods), nomasx1 a Jobs folder (collect security, collect licences), nomajde a Jobs
  folder (the two security re-merges).
- The nomaflow Overview dashboard takes a period (last 7 days by default): the figures, the
  runs per day, what needs attention, the runs and durations per job and the recent runs
  follow it; "In flight" stays live.
- The dictionary refresh of the Explorer models is also a job: `liberty.jobs.dictionary:
  refresh_model_dictionary` (`app`, optional `models`) scans every table of the app's models,
  writes the missing entries and rebuilds the connectors, with the tables and entries in the
  run's log. Python job steps receive the live runtime as `app_state` when they declare it.
  nomajde ships it as `nomajde-dictionary-refresh` under its Jobs menu.
- A job declares what a user may set when running it from its page: `[[jobs.user_params]]`
  (`name`, `label` + `l`, `step`, `default`, `required`, fixed `choices` or
  `choices_from = "explorer_models:<app>"`). The page shows a dropdown or a text input per
  parameter; the value reaches the step's parameters, anything else is refused. The nomajde
  dictionary refresh takes the Explorer model to refresh (blank = every model).

**Dashboards: text and links widgets — an overview for a management application**
- `text`: a block of Markdown (what the application is for, how to read the page); `links`: a
  card of entry points, each a menu item of the dashboard's app (shown only when the user can
  open it, under the item's label by default) or a URL. Both in the widget editor, both
  localisable, both exported (the text as it is, the links as a table).
- nomajde gets its Overview: what Nomajde does, the live figures of the JDE instance (users,
  roles, security records, UDC codes, objects) and the entry points of each domain; the app
  opens on it.

**AI assistant: the Data Explorer as tools**
- `explorer_models`, `explorer_fields` and `explorer_query` let the assistant answer a total,
  a ranking, a trend or a comparison through the Explorer models (dimensions, measures,
  filters, period, sort, Top N) under the caller's scope, instead of declaring that no
  aggregate query exists. On by default (`[ai] explorer_tools = false` to remove them).
- The assistant also saves what the user asks for: `explorer_saved`, `explorer_save_analysis` (the
  definition is run once before it is stored, private unless shared) and `explorer_save_dashboard`
  (tiles of saved analyses). The Explorer page publishes its context to the chat (the model, the
  analysis on the canvas), and `[ai.<app>.screens.explorer]` starters show there.

**Workspace tabs: an operator policy** (`[app]` in app.toml, Settings → App)
- `tabs_multi` (off: one page at a time, opening another replaces it), `tabs_close_on_app_switch`
  (the tabs close when the operator picks another application, the new home kept) and `tabs_max`
  (default 5; the oldest tab closes when the limit is reached).

**Grid: a visible handle for the row menu**
- Every row of a screen with `row_menu` actions carries a quiet handle in its first column (so it
  stays in view on a wide table), brighter on hover: a lone `navigate` action fires at once (the
  handle shows its label), several actions open the same menu as the right-click. Nothing else
  in the drill mechanics changes.
- In-place drill, opt-in: a `navigate` action with `inline = true` opens its target (a query or a
  screen, with the row's binds) as a panel inside the current tab, over the grid it came from, with
  a breadcrumb and a Back button; the grid behind keeps its rows and filters, and a drill from the
  panel nests the same way. `[app] drill_inline` (Settings → App) sets the default for every
  drill whose action does not say; an action's own `inline` overrides it either way. Off by
  default, so nothing changes until the operator turns it on.
- Link-style cells: a column hint `drill = "<row-menu action id>"` renders the value as a link
  that fires that `navigate` action for the row — the key column is the drill, no handle or menu
  needed. Automatic too: a screen with a single `navigate` action and a key column gets the
  link on its first key column without any setting. Settings → Screens offers the screen's
  row-menu actions in the field; a wrong id is refused at load.
- Dashboards: a list row's tag sits on the title line, so a row stays two lines high.

## 7.0.59 — 2026-10-28

**Fixes from the documentation review (2026-10-27)**
- Dialog: a `required` field, or a `required_when` that holds, now blocks Save when empty (the
  asterisk was only decorative).
- Dialog → Duplicate: the related 1:1 rows (column groups) are inserted under the new key. Since
  June the copy re-seeded the source row behind the form, so the group ran an UPDATE on the new
  key (0 rows, silently) instead of its INSERT; the source key also reappeared in the form.
- Settings → Menus: a `dashboard` item's target dropdown lists the dashboards (by qualified id,
  the menu's own app first); it offered nothing.
- Parameters: a declared default or a supplied value reaches its bind whatever the case
  (`status` declared, `:STATUS` in the SQL).
- nomaflow: a cloned job's presets lose their schedules (they fired twice: the scheduler runs a
  preset's cron even on a disabled job); a job's `alerts.on_long_run_minutes` now sends the long-run
  message to its `alerts.recipients`.
- Notifications: `[notify] retention_days` purges read notifications (at boot and every six hours);
  the e-mail carries the rule's link; a rule recipient without prefix that is an address is sent to
  that address, another bare word is logged instead of silently dropped.
- Screen Assistant: the generated `_post` / `_put` write the JDE audit items (UPMJ, UPMT, USER,
  MUSE, PID, JOBN; never a key column) as `{{JDEDATE}}` / `{{JDETIME}}` / `{{LOGIN}}` / `{{PID}}` /
  `{{JOBN}}` tokens, the convention of the shipped queries — a bound audit column kept the value the
  dialog sent back on an update.
- `liberty-admin create-role` on an existing role keeps its permissions when `--permission` is not
  given; `set-scope` refuses to run without `--rule` or `--clear` (it silently cleared the scope).
- Settings → App: changing `oracle_thick` reports that a restart is needed (thick mode is set once
  per process). The Chart view's "Save…" uses the one chart id rule.
- The writable-query confirm showed the literal "table.run". The `ColumnHint.key` and
  `Screen.actions` descriptions, the connector's SYSDATE comment and the `liberty-admin` docstring
  say what the code does. `release/README.md`, `install.sh` and the Traefik config no longer
  mention `--license-key`, a read-only apps mount, `admin/admin` or `reset-admin-password`.

**AI assistant: the page context (C6)**
- The assistant now sees what you are looking at. While a data screen is the active tab, the
  chat carries its context with every message: the app, the screen (connector and read query),
  the active filters, the loaded rows' count and columns, and the row you last clicked or
  opened the row menu on. "This screen", "these rows" or "the selected row" resolve without
  retyping names; the query names in the context are the real ones, so the assistant can run
  them. A chip above the composer shows what is sent; its × drops it for that page. The context
  rides as a second, uncached system block capped at 4 000 characters, so the cached prompt and
  tool list are untouched (`POST /ai/chat` takes an optional `context`).
- **Starter questions, a model picker, a conversation that stays.** Settings → App → AI
  Assistant gains `starters`: questions shown on an empty conversation, everywhere (`*`), per
  app or per `app/screen` (the most specific set for the page wins; a click sends the question),
  and `allowed_models`: the models a user may pick in the chat besides the configured one (the
  picker shows only when there is a choice; the server refuses any other id). The conversation
  now survives closing the drawer and a reload (the last 40 messages, on this device); "new
  conversation" clears it. The App editor's dropdowns (model, effort, log level, the allowed
  connectors) are the shared searchable select; the model list adds the Claude 5 family.
- **The applications ship their own starter questions.** A new per-app file, `ai.toml`
  (`[ai.<app>] starters`, `[ai.<app>.screens.<id>] starters`), travels with the apps bundle like
  the other per-app files (merged on install, hot-reloaded, versioned) and is edited under
  Settings → AI. The operator's questions under App → AI Assistant win over it, key by key.
- **Playbooks, and an assistant that knows the installation.** `ai.toml` also carries
  `[ai.<app>.playbooks.<id>]` (a title, an optional description, the procedure in Markdown),
  edited under Settings → AI. When a user asks how to do something in an application, the
  assistant lists the playbooks, loads the one that fits and follows its steps, saying which one.
  A new `describe_instance` tool summarises what this installation holds (applications, menus,
  screens, dashboards, explorer models, jobs, playbooks), so "where do I find…" is answered from
  the real configuration. A tool result above 60 000 characters is cut with a note asking the
  assistant to narrow the call.
- **Operations tools** (`[ai] ops_tools`, off by default, a checkbox under App → AI Assistant):
  `jobs_status` (the nomaflow jobs with schedule, last run and next fire; one job's recent runs
  with the failing step), `server_log` (the recent log lines, by level and text) and
  `integrity_checks` (the configuration cross-reference checks). The assistant reads the running
  server instead of guessing when something failed, is late or is missing. Off by default because
  the log can carry what the server logged.
- **The Explorer's PDF is a synthesis, with its charts.** An analysis or a dashboard exported to
  PDF (from the page or by a `report` job step) now reads like nomaubl's reports: a cover with
  the application, the period, the date, the author and the version, then the sections flowing
  one after the other (no contents page, no page per section). Every chart is drawn
  server-side from the section's data (`liberty/explorer/chart_svg.py`: bar, grouped, stacked or
  horizontal, line, pie or donut) in print colours with a legend, compact axis ticks and the
  values on the bars — the same figure whether a user exports or a job renders a digest. KPIs
  become cards; the numbers follow the reader's language (`1 234,5` / `1,234.5`); the
  template's own words (cover labels, confidential lines) follow it too. Excel keeps the data
  only.
- **Every UI string in both languages (C10).** The 870-odd strings the newer builders carried
  only as inline English defaults (`t('key', 'Default')` and `defaultValue:` options) now live
  in `locales/en.ts` and `locales/fr.ts`, translated; the lint forbids a new inline default so
  the French file never silently misses a key. The assistant's starter questions take a
  language block in `ai.toml` (`[ai.<app>.l.fr]` with `starters`, `groups`, `screens`), served
  by `/ai/tools` in the request language; the three apps ship their French starters.
- **Settings → Dashboards says which widgets a filter reaches.** Under each filter, the editor
  lists the widgets whose screen carries the dictionary key or whose result has a column named
  like it (the dictionary bind), and the ones it misses.
- **Dashboards in the reader's language.** A dashboard, a filter and a widget take an `l`
  block of per-language overrides for their texts — `l.fr = { label = "…", description = "…",
  sub = "…", count_label = "…" }` — including the column a list reads a text from
  (`title_column = "TITLE_FR"`), so a query can carry a French column next to the English one.
  The routes and the export apply the block of the request language (`X-Liberty-Lang`,
  region stripped); the block itself never travels. The Explorer PDF's note under a section
  (period, filters, groups) follows the language too. The widget and chart editors show a
  configured column in the sample's spelling, so an upper-case name in the TOML matches the
  lower-case column Postgres returns.
- **Explorer: the pickers follow the model.** Switching models quickly (the first model, then
  the current app's) could leave another model's saved analyses in the pickers: a response for a
  model the page has left is now dropped, and a failed list empties the pickers. After a deploy
  replaces the bundle, a page that fails to load a lazy chunk reloads itself once instead of
  showing "Failed to fetch dynamically imported module".
- **Charts pivot on a column.** A chart spec takes a `series` column: one series per distinct
  value of it (a process, a status…), each the aggregate of the first `y` column — conflicts
  per refresh stacked by process from a three-column query, no pivot in SQL. In the chart
  editors as "Pivot by"; the dashboard export draws the same pivot. The widget editor dialog
  edits the three synthesis kinds (figure, list, bars) with their columns, formats and a live
  preview, and every widget's subtitle; a PDF card shows its sub line in small type under the
  figure.
- **Synthesis widgets for the dashboards.** Three widget kinds for a synthesis page like
  nomaubl's billing overview, all configuration: `stat` (a figure card from the query's first
  row: the value formatted with a unit, a sub line templated over the row — `"{ENABLED:integer}
  enabled · {DISABLED:integer} disabled"`), `list` (a decision or ranked list: title, subtitle,
  figure, count, a tone dot ok / warn / error / info, a tag pill) and `bars` (a ranked list with
  a proportion bar per row, as a share of the total or of the largest). Every widget takes a
  `description` subtitle. The card widgets carry their title inside the card; the dashboard
  export shows a stat as a card and a list or bars as a table. The visual editor adds the three
  kinds with their preview.
- **A menu link opens the Explorer on one model.** A `page` menu item may target
  `/explorer/<app>/<model>`: the tab opens the Data Explorer on that model (the picker still
  lets the user switch). The apps bundle uses it to put a "Data Explorer" entry in each domain
  folder (nomasx1: Security, Conflicts, Licenses; nomajde: Security, UDC, Development).
- **Dashboard filters and period on a query without a screen.** A dashboard filter (and the
  period's date column given as a dictionary item) used to bind only through a widget screen's
  `dd` map; a widget on a plain query ignored it. The page now sends the pick as a *dictionary
  bind* (`_dd_<ITEM>`, `_dd_<ITEM>_from` / `_to`) and the SQL connector binds it on the result
  column carrying the item — found as the data scope finds its columns: a hint's `dd`, the
  column's own name, or the name minus the connector's `dd_prefix` (`ABCO` → `CO`), from a
  one-time probe. An item no column carries is ignored, as before. The export does the same.
- **Dashboards export to Excel and PDF.** A config dashboard (`dashboards.toml`) has Excel and
  PDF buttons in its bar, next to Refresh. The export runs server-side with exactly what the bar
  holds — the filter picks bound through each widget's screen, the period's binds and date range,
  under the caller's row-level scope (`POST /api/dashboards/{id}/export`) — and goes through the
  same renderers as the Explorer: one sheet per widget (the KPIs together as "Key figures"), or a
  PDF synthesis whose cover names the period and the filters, with the charts drawn and the KPIs as
  cards. A widget whose query fails becomes an error section; the rest still renders.
- **The chat drawer on nomaubl's layout**: a header line (title, the model picker when there is a
  choice, "+" new conversation, ×), a context line under it when the page gives one, a greeting
  bubble, and the starter questions as chips above the composer, under headings when the app
  ships them (`ai.toml` `groups`, per app or per screen); the follow-ups take the chips' place
  after a reply. The dashboard's KPI card carries its label inside, the figure left-aligned, the
  detail under it, as nomaubl's.
- The chat drawer's top line keeps only what is actionable (the model picker when there is a
  choice, "new conversation"); a table in a reply scrolls sideways in a smaller font with each
  figure on one line. The assistant knows today's date (an uncached line with the page context),
  so "last month" no longer needs a guess.
- **Follow-up chips.** The assistant ends each reply with two or three questions the user is
  likely to ask next; the chat shows them as chips under the reply (a click sends one) and never
  shows the marker line the model wrote.
- The chat folds a turn's tool calls into one muted line ("3 tool calls", open to see them); a
  failed call keeps its message visible.
- Dropdowns: a long code (a model id) is no longer cut short in the list.
- A query ordered by an alias-qualified column (`ORDER BY s.company_name`) failed with "missing
  FROM-clause entry" as soon as a filter or a data scope wrapped it: the hoisted ORDER BY now
  drops the qualifiers.
- Data scope: a rule's values are bound as the dictionary item's type even when the result
  column comes back lower-cased (Postgres), so a company code scoped from a user attribute no
  longer fails with "integer = character varying" on a screen or in the Explorer.
- nomaflow `file_load`: with `partition_by`, the refuse query runs once per partition the file
  carries, with the partition columns as binds (`:YEAR`, `:MONTH`…), so a closed-period guard
  follows the file rather than a typed parameter.
- nomaflow: a step's database error reads as the driver's sentence ("invalid input for query argument
  $1: 2025 (expected str, got int)") instead of the exception class, dialect prefix, statement and
  bound values. The statement still goes to the server log.
- Charts: the Y axis shows compact ticks (1.2k, 27.5M) in a wider gutter; a large value was cut
  on the left ("0000" of "20,000,000"). The tooltip keeps the full number.
- Data Explorer: a chart in a dashboard tile (and on the page) stayed an empty frame when the
  layout settled after the chart measured its height; the chart now draws at the measured height.
- Data Explorer: a table entity's fields now carry their dictionary labels. The items were looked
  up under the data connector (`jdedwards`) while the dictionary files them under the app
  (`nomajde`), as the screens do; and a field with no label showed its lower-cased name next to
  its upper-cased one.

**Install / upgrade**
- **Fixed: the apps bundle version read as "not installed" on Docker.** The wheel is materialised
  into the `/apps` mount, not installed as a package in the running container, so `liberty status`,
  the upgrade report and the server's own upgrade journal never saw it. The version now comes from
  the bundle manifest the installer writes (`.bundled/manifest.json`), with the package metadata as
  the fallback on pipx installs.
- **New `liberty-admin migrate --app X --stamp REV`** — sets an app's Alembic version without running
  anything, then applies what became pending (`--dry-run` lists it). The repair for a database whose
  version table is ahead of its real schema. (Cause fixed on the apps side: `init_schema` used to
  stamp head on an existing database, marking revisions as applied that never ran — it now stamps
  only a fresh database.)
- The upgrade report's "Image tag" no longer shows "-" for an unpinned install.

**Notifications (first part): the inbox and the dispatcher**
- A notifications inbox (`ly2_notification` on `[notify] pool`, created at startup like the other
  framework tables) and a dispatcher with three channels: **portal** (an inbox row per recipient,
  pushed at once to the user's Socket.IO room), **email** (SMTP from `[notify]` in `app.toml`:
  host, port, user, an `ENC:` password, from, STARTTLS or implicit TLS) and **action** (a
  connector query or endpoint run with the message's values, for a webhook or a log table).
  Recipients: `user:<name>`, `role:<name>` (every active holder), `email:<address>`. Subject,
  body and link take `{placeholders}` from the event's values. A channel that fails is logged and
  reported, never blocks the others. Routes: `GET /api/notifications` (`?unread=1`),
  `GET /api/notifications/unread_count`, `POST /api/notifications/read`, and for a superuser
  `POST /admin/notify/test` to try the channels.
- **Rules** in `notifications.toml` (`[notifications.<id>]`, hot-reloaded): a trigger, the
  channels, the recipients, a subject, a body and a link with `{placeholders}`. Three triggers.
  A **screen** event: an insert, update or delete through a screen, with an optional `when` on
  the written row in the `field = value` shape ("STATUS = closed"); the placeholders are the
  row's columns plus `USER`, `APP`, `SCREEN`, `EVENT`. A **job** event: `failure`, `succeeded`,
  `canceled`, or `long_run` with `long_run_minutes`, for every job or a list; placeholders `JOB`,
  `RUN_ID`, `STATE`, `ERROR`, `DURATION_MINUTES`, `ROWS`. A job's own `alerts.recipients` get a
  failure message even without a rule. An **action**: a new `send_notification` step in a
  screen's chains fires the rule server-side with the row's values; only a rule declared with
  `kind = "action"` can be fired that way, and the rule keeps the channels and recipients.
  Dispatch runs on its own task, so a write or a run never waits on a mail server.
- **The UI.** A bell in the header with the unread count, updated live through Socket.IO, and a
  dropdown of the latest notifications; a Notifications page (all / unread, mark all read; a row
  opens its link); Settings → App gets a Notifications section for the SMTP account (host, port,
  from, user, password encrypted at rest, STARTTLS or implicit TLS, retention); Settings →
  Notifications edits the rules: the trigger (a screen event with app, screen, events and the
  row condition; a job event with jobs, events and the long-run threshold; or "fired by a screen
  action"), the channels, the recipients picked from users and roles or typed as addresses, the
  subject / body / link templates, the action channel's target, and a "Send a test" button that
  dispatches the rule with sample values.
- **Missed schedules.** The scheduler keeps its cron triggers in memory, so a fire that falls
  while the server is down is never known, and a fire that lands while the previous run of the
  same job is still running is skipped: both left a silent hole in the run history. A periodic
  check (`[meta.missed]` in `jobs.toml`: `enabled`, `grace_minutes` 10, `check_interval_minutes`
  5, `lookback_hours` 24) now lists the instants each active trigger should have fired since the
  last check and looks for a run near each one; a gap is recorded as a **`MISSED`** run (visible in
  the Runs list and as the job's last run; recorded once, a restart never reports it twice) and
  raised as the new **`missed`** job event for the rules, with the `EXPECTED_AT` placeholder. A
  dropped concurrent fire is recorded the same way. A manual run started within the grace counts
  for the fire; a job that never ran is checked from the scheduler's start only. On the Jobs page
  a "Missed schedules" panel next to the retention one edits the policy, shows the last check and
  runs one ("Check now"); routes `GET /admin/jobs/missed`, `POST /admin/jobs/missed/check`.

**Data Explorer (first part): the model**
- `explorer.toml`, several models per app (`[explorer.<app>.<model>]` — one data mart each, tables that
  do not relate are different models): a **hub** entity and the entities around
  it, each a parameterless query of a connector with a `cardinality` (one row per hub row, or
  many), a `key`, a `default_date`, `measures` (column → default aggregate) and `hidden` columns;
  `relations` join entities on column pairs (`on = [["COMPANY", "COMPANY"]]`, any key, one or
  more hops to the hub). No SQL in the file: the **fields** are discovered from each entity
  query's result columns at request time, labelled, formatted and typed through the dictionary
  and the entity's `screen` column hints (a LOOKUP or ENUM rule becomes the field's reference
  list), classified as `string` / `number` / `date` / `datetime` / `boolean` and as dimension or
  measure; field names are upper-cased (`sales.QTY` on Postgres as on Oracle, the framework's
  convention) so an analysis moves between dialects. `GET /api/explorer` lists the models the caller may use (new permission
  `explorer:<app>:<model>`, `explorer:<app>:*` for all), `GET /api/explorer/<app>/<model>/model` returns the model with its fields
  (`?refresh=1` bypasses the per-app cache, which every reload empties); a broken entity is
  reported on the model, not raised. Settings → Explorer edits the model: the hub, the entities
  (the entity editor discovers the query's columns and lets the operator tick the key, the
  measures with their aggregate, the hidden ones and the default date) and the relations;
  `GET/PUT /admin/config/explorer/parsed`, hot-reloaded, part of the apps bundle merge. The
  Access editor offers "Data Explorer" as a rule type.
- **The engine (aggregate mode).** `POST /api/explorer/<app>/query` takes rows (dimensions, a date
  one with a `bucket` day / week / month / quarter / year), measures (`sum` / `avg` / `min` /
  `max` / `count` / `count_distinct` of a numeric field, or `count(*)`), a flat filter bag
  (`key`, `key__op`, `key__from` / `key__to`, a list = IN; operators by type), a period on a date
  field, a sort and a Top N, and runs **one** `SELECT dims, aggs … GROUP BY` that is the same on
  Oracle, Postgres and SQLite: the row sources are the primary entity (the hub, or `entity`) plus
  the entities of the dimensions, at most one of them many-side so rows never multiply twice;
  one-side entities are LEFT JOINed through the relations (any number of hops); a many-side
  entity that is not among the rows is reached by a correlated sub-query for a measure and by
  `EXISTS` for a filter. Every entity query runs with the caller's row-level scope applied inside
  it (`SQLConnector.scoped_select`). SQL groups at day level; Python folds the dates into the
  bucket, merges the groups, computes `avg` from sum + count, sorts and cuts to the limit
  (`groups`, `scanned`, `truncated` in the reply). A request the model cannot serve is a 422 that
  says why; `debug = true` returns the SQL and binds to a superuser.
- **Detail mode, drill, calculated fields.** `POST /api/explorer/<app>/detail` returns the rows
  themselves — the columns asked for (any entity, same join rules) or the primary entity's
  visible fields — with the same filters and period, a sort, `total` and a page (`page` /
  `page_size`, up to 5 000); `drill` takes an aggregate cell's dimension values and turns them
  into filters (a month label becomes the month's day range, a null group the empty rows), so
  the rows behind a figure are one call away. **Calculated fields** are declared in the request
  (`calculated = [{name, label, expr}]`) and used as `calc.<name>` in rows, measures, filters and
  columns: a small typed language (`REVENUE / QTY`, `QTY >= 4 ? 'big' : 'small'`, `company.REGION
  = 'EU'`, `year(SOLD_ON)`, `days(ORDERED, SHIPPED)`, `round`, `abs`, `coalesce`, `upper` /
  `lower` / `length` / `concat`, `in (…)`, `is empty`, `and` / `or` / `not`) compiled to the
  pool's dialect inside the same statement, never free SQL; a division is real and guarded by
  `NULLIF`, a boolean renders `Y` / `N`, a JDE Julian date is converted before a date function. A
  numeric result is a measure, any other a dimension; a type error names the position.
  `POST /api/explorer/<app>/calc/test` compiles one and samples eight values — the editor's
  "Test" before "Save".
- **The page (first part).** A Data Explorer page (`/explorer`, the compass in the header when the
  caller has a model; a `page` menu item can point at it too) with the model's **fields pane**
  (entities with their 1..1 / 1..n badge, dimensions then Σ measures, a search; a click adds the
  field, the funnel adds it as a filter, a drag drops it on a shelf; double-click makes an entity
  the analysed one), the **shelves** — Rows (a date with its bucket), Measures (an aggregate each,
  "+" for a row count, a dimension dropped there counts its distinct values) and Filters (an
  operator by type, an enum or lookup field picks from its values, a date gets from → to; chips
  reorder by drag) — a **period bar** (the date field, the shared presets and calendar), Top N,
  and the result as a table: measures as numbers, dimensions through their enum / lookup rule,
  sortable by header. The analysis re-runs on its own when its definition changes. **Detail**
  view lists the rows with the Rows shelf as columns, paged; a click on an aggregate row
  **drills** to the rows behind it (the primary's keys, the dimensions, the measures' fields),
  with the cell's values shown and a way back. A superuser can show the SQL.
- **The page (second part): pivot, charts, KPI, calculated fields, the record.** The result
  switches between views without a new query. The **pivot** builds the row dimensions into a
  collapsible hierarchy (expand / collapse all) with one dimension spread as columns (the last
  one, or the one picked), subtotals on the group rows for an additive measure only (a sum of
  averages is meaningless, so a non-additive one keeps leaf values), a share of the parent or of
  the total beside each value, a grand total, Excel export, and a drill from any leaf cell.
  **Bars, lines and pie** go through the shared chart canvas: x is the first dimension, the series
  the second one (or the measures), the top 10 series or slices plus "Others", dates in
  chronological order and other categories by value, a stacked option; **KPI** shows one card per
  measure with its total. The table and the detail export to Excel too. The fields pane gains the
  **calculated fields**: "New calculated field" opens the editor (name, label, the expression
  with insert-a-field and insert-a-function pickers, a Test that compiles it on the server and
  shows the type and eight sample values; Save needs a passing test), the field then sits in a
  `calc` entity of the pane as a measure or a dimension, with edit and delete. In detail view and
  after a drill, a row of an entity that has a **screen** opens that screen's dialog: the screen's
  read query is run with the row's key values and the record shows as it does anywhere else,
  edits included.
- **Saved analyses and dashboards of analyses.** One `AnalysisDefinition` object drives the
  editor, the dashboards and (next) the digest. The page gains a mode bar — **Analyses** and
  **Dashboards** — with a picker of the saved ones (grouped by audience, "mine" flagged), Save,
  Save as and Delete. An analysis or a dashboard is stored on the saved-views store (`ly2_user_view`,
  kinds `analysis` / `explorer_dashboard`, the app as key, the id a slug of the name): **private**
  under its owner, or **shared** under the reserved `*` user so everyone with the app's explorer
  permission sees it; the owner, the audience, a version and the `bundled` marker ride in the
  record. Saving a shared object changes it for everyone (the modal says so, "Save as" makes
  your own copy); deleting a shared one is for its owner or a superuser. A **dashboard** is a grid
  of tiles (a saved analysis each, 1–4 columns wide, three heights), each running its analysis in
  its own view, with a period that overrides the analyses that have a period field; "Edit
  layout" moves, resizes, removes and adds tiles; the pencil opens the analysis in the editor, a
  drill from a tile too, with the cell's values as filters. A **bundled catalogue** ships with the
  app: `[explorer.<app>.analyses.<id>]` / `.dashboards.<id>` in `explorer.toml`, each with a
  `version`, installed once as shared objects at boot and on reload, refreshed on a version bump
  only while nobody edited the copy (a user save drops the marker), and never reinstalled once a
  user deleted it (an installed-ids marker row remembers). Routes `GET / PUT
  /api/explorer/<app>/saved/<analyses|dashboards>`, `DELETE …/<id>`.
- **Export and the headless run.** `POST /api/explorer/<app>/export` renders an analysis (saved,
  or the one on the page) or a dashboard (one section per tile) to **xlsx** (one sheet per
  section, bold headers and subtotals, the period and filters as a note) or **pdf** (through the
  reports pipeline, with the install's branding: a title, one chapter per section, GFM tables,
  bold group rows; needs the `reports` extra). A pivot exports flattened with its subtotals, a
  chart as its data table, a KPI as a row of totals, a detail as its rows; 3 000 rows at most per
  section. The buttons sit in the mode bar. Underneath, `liberty.explorer.report` holds the one
  server-side reading of a saved definition — the period presets resolved like the page does, an
  optional forced window (`from` / `to`) — and `build_sections`, which the C5 digest will call
  headlessly.
- **A model from a Screen Assistant preset.** The join graph is declared once, in the preset
  (`config/presets/**.toml`, shipped with the app like the model). In Settings → Explorer, picking
  a preset in the model's header **fills the model**: every preset table becomes an entity
  (`SELECT *` on the table, or the preset's fast-columns `query`; the id is the table name, the
  connector the preset's), the base table the hub, the joins relations on **data items**
  (`F0101.AN8 = F0111.AN8`) resolved on the discovered columns: the column of that name, the one
  whose dictionary item it is, or on a `dd_prefix` connector the one whose name minus the prefix
  is it (`ABAN8`, `WWAN8`). Entities already declared are kept and completed (the key, the
  measures, the default date, a cardinality stay yours); the result is what gets saved and the
  runtime reads only that. An entity may now be a `table` (+ `schema`) instead of a query, and the
  entity editor discovers a table's columns too. Routes `POST /admin/explorer/from-preset`,
  `POST /admin/explorer/describe-entity`; the Screen Assistant's catalogue reads the same files
  through the new `liberty.presets` loader.

**nomaflow: the digest — `report` and `notify` steps**
- Two new step types make a scheduled, e-mailed digest a plain job. **`report`** renders a saved
  Explorer analysis (`report = "analysis:<id>"`) or dashboard (`dashboard:<id>`, one section per
  tile) of an `app` / `model`, or a plugin report (`report:<scope>:<id>`, with `params`), to
  `format` xlsx or pdf, into the run's work area (the Run detail offers the file). The period is
  the step's `period` preset (`lastMonth`, `thisQuarter`…) or `window_from` / `window_to`, else
  the analysis's own. **Visibility**: `as_user = "cfo"` renders under that user's row-level scope
  (their roles' rules with their attributes — a "filiale" digest contains that company only);
  `as_role` under a role's literal rules; neither, unrestricted. **`notify`** sends the message
  through the notification dispatcher — `recipients` (`user:` / `role:` / `email:`), `subject`
  and `body` with `{JOB}` `{RUN_ID}` `{FILES}` `{DATE}`, `channels` — with the run's files
  **attached** (`attach = ["*"]`, or names). Both edit in the Job editor (the model, the shared
  analyses and dashboards, the reports, the roles are picked from lists); the schedule is the
  job's cron or presets as usual. The executors read the live app state, so a reload is seen.

**Screens: `editable_when`, a row-level read-only rule**
- A screen can say when an existing row may be changed: `editable_when = [{ field = "PERIOD_STATUS",
  value = ["open", "validated"] }]` keeps the rows of a closed period read-only. The grid's edit mode
  leaves such rows plain and shows a lock instead of the delete cross, the dialog opens them view-only,
  and the server refuses an update or delete whose original row fails the rule (409), including a
  request that leaves the rule's field out. New rows are not concerned. Rules AND together, values
  compare trimmed, like `disabled_when`. Set in the screen editor's General tab.

**Dashboards: a period**
- A dashboard can carry a `period`: a date range control in its bar, with the usual presets
  (today, yesterday, last 7 / 30 days, this / last month, this quarter, this / last year, last 12
  months, all dates), a two-month calendar for a free range, and, when the dashboard lists several
  date bases ("Document date", "Paid on"), the basis picker. The dashboard opens on
  `period.default`. Every widget query receives the range as the `:PERIOD_FROM` / `:PERIOD_TO`
  binds (bound as dates), plus `:PREV_FROM` / `:PREV_TO` for the period before (year to date compares with last year
  to date, a month with the previous month to date, a whole quarter with the previous quarter,
  anything else with the same length just before) and `:PERIOD_BASIS`; a query that does not
  mention them is left alone ("All dates" binds 0001-01-01 to 9999-12-31). When the period names the date column (`column`, or `dd` matched
  through the screens), a widget whose screen carries it is range-filtered server-side without a
  change to its SQL — the same wrap the filters use, now with `<COL>_from` / `<COL>_to` bounds on
  any hinted column. The dashboard editor has a Period block. The date range control and the
  floating panel are shared components for the lists and the explorer to come.
- App-level defaults in Settings → App: `default_period` (the preset a dashboard opens on when it
  names none; a pick lasts as long as the dashboard tab is open),
  `default_page_size` (the grid's initial page size; the SELECT row cap stays on the pool,
  connector and screen) and `dashboard_cache_seconds`. A reopened dashboard reuses each widget's
  result for that long; the bar's Refresh button bypasses it and says when the data was fetched.
- A KPI widget with `compare_previous = true` also runs its query on the period before and shows
  the change (in percent, or in points for a percent KPI, in green or red) and the previous value
  under the number. The widget editor has the checkbox.

**nomaflow: `file_load` step — a spreadsheet or CSV into a table, replayable by partition**
- What the grid's Excel import is not: a load that runs without a person at the keyboard (a
  schedule, a chain of steps) on the volumes a facts table takes, that can be replayed for one
  period without touching the others, and that leaves a trace. The step takes a `path` (with
  `${params.x}` from the run parameters and `${run.id}`), a `sheet`, the `header_row`, the CSV
  `delimiter` (detected when blank), a `target` connector / table, `columns` mapping target
  columns to file headers or `#positions` (the rest match by name), `constants` for the columns the
  file does not carry (`period = "${params.period}"`, `batch_id = "${run.id}"`), `load_mode =
  "append" | "replace_partition"` with `partition_by`, and `on_error = "fail" | "skip"`.
- The file is streamed, never loaded whole; cells are coerced to the target column's type
  (integers, decimals with either separator, dates in the usual shapes, booleans, text — a code the
  spreadsheet turned into a number comes back as text). `replace_partition` deletes the partitions
  the load carries (from the constants, else the distinct values found in the file) and inserts the
  rows in **one transaction**: a failed load leaves the previous data in place, a corrected month
  replaces that month only. The run log and the step result say rows read, inserted, rejected,
  partitions replaced and rows deleted, with the first rejects quoted. The step editor has its form.
- Three ways to name the file. The step's `path`; a file picked in the Run-with-parameters modal,
  uploaded to the job's work area and handed to the step for that fire (it wins over the path); or
  a `watch_dir` + `watch_pattern`, where every matching file is loaded in name order, each in its
  own transaction, then moved to `done/` or `failed/` under a time-stamped name — the scheduled
  "drop the file on the share" case. Rejected rows land in a CSV (file, row, reason) the run detail
  offers for download. `[jobs] files_dir` names the work area (default `<config dir>/.nomaflow/files`),
  `max_upload_mb` caps an upload.
- Two guards. `refuse_query`, a named query run before anything is touched, with the run
  parameters and the constants as binds: a row back refuses the load and its first column is the
  reason ("period 2026-02 is closed"). `control_column` + `control_total`: the column is summed
  over the loaded rows and compared, within `control_tolerance`, with a value, a parameter, or a
  cell of the file (`@Totals!B2`); a mismatch rolls that file's load back and names both numbers.

**Row-level data scope (first part)**
- A role can now restrict **which rows** its holders see, on top of which queries they may run:
  `[roles.<r>] scope = [{dd = "CO", values = ["00001"]}, …]` in `auth.toml` (the DB backend keeps
  the same list in `ly2_roles.scope`). A rule pins a dictionary item (`dd`) or one result column
  (`column`) to a set of values — literal, or taken from a user attribute (`source =
  "#USER.company#"`; users carry free-form `attributes`). Roles OR together, columns AND within a
  role; a role without scope grants everything; superusers bypass. `mode` decides what a query
  without the item does: `ignore` (unrestricted on that axis) or `deny` (no rows). `exclude = true`
  turns the list into a black-list (`SY NOT IN ('00')`, nulls kept). A rule may name
  its `connector`; elsewhere it says nothing. The scope is resolved at login and rides in the token
  — no database hit per request.
- The `dd` rule is the one that secures an item across tables. A result column carries the item
  when the screen's hint says so, when it is named like it, or — on a connector with the new
  `dd_prefix` (JDE: `dd_prefix = 2`, so `ABCO`, `MCCO`, `SDCO` all carry `CO`) — when its name
  minus the table prefix is the item. Every matching column of a query is restricted (a join of
  F0101 and F0006 binds both `ABCO` and `MCCO`), and no screen hint is needed per column. Text
  columns follow the filters' dialect rules: with the pool's `trim_strings` (JDE CHAR / NCHAR,
  blank-padded) the column is compared trimmed and the values stripped.
- Enforced in one place, the SQL connector: every SELECT (grid, stream, summary, export, dashboards,
  the AI assistant's queries, reports) is wrapped as `SELECT * FROM (<sql>) lib_rls WHERE …` with
  real binds, and an update or delete whose row lies outside the scope is refused (403). `/auth/me`
  reports the attributes and the resolved scope.
- **Roles are edited in a panel, on a menu tree.** Settings → Access → Roles shows the role next to
  the list instead of a modal full of permission strings. The role is the sidebar's own tree, one
  block per app, with inherit / allow / deny on every node: a folder cascades, a leaf shows what it
  runs, and an eye tells whether the sidebar will show it for a holder of the role, globs included.
  "Full access minus the Security folder" is the baseline plus one deny on the folder; "that folder
  only" is the empty baseline plus one allow. Rules menus don't cover (a whole connector, a query,
  an endpoint, a dashboard, the assistant, an expert pattern) sit below the tree. The strings
  written are the ones the previous editor wrote, so existing roles open as they are and nothing
  changes server-side.
- **Data scope in the role editor, attributes on the user.** The role panel has a Data scope tab:
  one line per rule ("Company (CO) in 00001, 00050", "SY not in 00", "CO = user.company"), with a
  form that picks the item from the dictionary, or a plain column name for a column that has no
  item (suggested from the screens of the connector), the values from the item's
  enum or lookup when it has one, the user attribute to read instead, exclusion, what a query
  without the item returns, and an optional connector. The user form gets a "Data-scope
  attributes" list (`company = 00001, 00050`, a comma makes a list; keys suggested from the roles'
  rules), and the profile shows the user's attributes and resolved scope in words.
- Setting it up without the UI: `liberty-admin create-role <r> --scope '{dd =
  "CO", source = "#USER.company#", mode = "deny"}'`, `set-scope <r> --rule … | --clear`,
  `list-roles`, `create-user --attribute company=00001,00050`, `set-attributes <u> KEY=VALUE…
  [--replace]` (`KEY=` removes); the same through `PUT /admin/access/roles/{name}` (`scope`) and
  the users' `attributes`. With OIDC, `[oidc] attribute_claims = { company = "company", pole =
  "department" }` fills the attributes from the ID token at every login (a mapped claim that
  disappears removes its attribute; attributes set locally are kept).

## 7.0.58 — 2026-10-27

**Install / upgrade**
- **Fixed: the image could not open its own default database.** `aiosqlite`, the driver behind the
  shipped `sqlite+aiosqlite://` default pool (and the Light layout), was a development-only
  dependency since the first release. The process still booted (the TOML auth backend needs no
  database), but change packages, saved views and nomaflow were silently disabled and `/ready`
  answered 503 on every Light install. The driver is now a runtime dependency.
- **Fixed: re-running `install.sh` (the documented way to switch TLS) or `docker compose -f
  docker-compose.full.yml pull` dropped the TLS and apps overlays** from the compose chain, so the
  container came back without `/apps` and seeded the empty templates — the install looked wiped.
  `install.sh` now reuses the `COMPOSE_FILE` recorded in `.env`; only `--ssl` swaps the TLS overlay.
- **New `release/liberty` command** — the one entry point for a Docker install: `install`, `start`,
  `stop`, `restart`, `status`, `doctor`, `ssl letsencrypt|provided|off`, `apps <wheel>`, `upgrade
  [--tag] [--apps]`, `backup`, `restore <dir>`, `logs`, `migrate`. The compose chain is state in
  `.env`, changed only by `ssl` and `apps`. `doctor` lists what is wrong and how to fix it;
  `upgrade` = doctor → backup gate → pull and recreate → schema migrations → status.
- **New `liberty-admin migrate [--dry-run]`** — applies (or lists) every app plugin's pending
  Alembic revisions (`plugins/<app>/db`), journaled under Settings → History → Upgrades. Replaces
  the manual run of the `nomasx1-upgrade-schema-1` job after an apps upgrade.
- `liberty-admin` now verifies the license key like the server does; before, every admin command
  silently dropped the licensed connectors.
- **`liberty upgrade` writes a report and `liberty rollback` undoes an upgrade.** Each run records
  what happened (versions before / after, image tag, compose chain, backup directory, doctor
  findings, every step's outcome, the schema migrations applied) as JSON + Markdown under the
  config volume (`.versions/upgrades/`) and journals it in Settings → History → Upgrades next to the
  version bumps (`liberty-admin record-upgrade`). Before pulling, the running image is kept under a
  local `rollback-<stamp>` tag; `liberty rollback` restores the pre-upgrade snapshot and re-runs
  that image.
- The container's healthcheck now probes `/ready` (the framework database answers) instead of
  `/info` (the process is up): a stack whose database is unreachable is reported `unhealthy`.
- The container warns in its log at boot when app schema migrations are pending;
  `LIBERTY_AUTO_MIGRATE=1` applies them at boot.
- **Fixed: a release that adds a column to one of the framework's own tables no longer breaks
  upgraded installs.** The nomaflow run history, change packages, saved views and the optional
  `ly2_*` auth tables were created with `create_all`, which never alters an existing table (change
  packages carried a hand-written `ALTER TABLE` list for exactly that). The stores now compare
  their models with the live tables at boot and add the missing columns, with the model's default
  so existing rows get a value; what was added is journaled as a `framework-schema` row in
  Settings → History → Upgrades, next to the apps' migrations.
- **Fixed: upgrading the licensed apps no longer loses operator edits — or misses product
  additions.** `liberty-apps install` copied whole files: without `--force-config` an existing file
  was kept as is (a new product screen, menu item or dictionary entry never reached the install);
  with it every file was replaced (your edits in screens, menus, dictionary, dashboards, charts and
  actions were lost — the `override` flag was ignored, only `connectors.toml` kept its secrets). The
  installer now merges **per entity**, with the rules Settings → Package & Deploy already applied:
  product additions are added; `override = true` entities, your own entities and entities you
  changed are kept; vendor entities you never touched are refreshed; what the vendor withdrew is
  removed only when untouched. `[pools.*]` and every `ENC:` secret always come from your file,
  `theme.toml` is yours. The shipment is recorded under `<config>/.bundled/` so the next upgrade
  can tell "untouched" from "edited". `--force-config` now means "also refresh vendor entities I
  changed without flagging them"; `--dry-run` prints the plan, and `liberty apps` / `liberty upgrade
  --apps` show it before writing. Entities kept because they changed locally are listed for review.
  (`liberty.config_merge`, shared with Package & Deploy.)
- **Hardening of the shipped layouts.** The container runs the app as the `liberty` user (uid
  1000) instead of root — it starts as root only to fix the ownership of the config volume and
  the apps mount of an older install, then drops privileges (`LIBERTY_RUN_AS_ROOT=1` opts out).
  Postgres is published on `127.0.0.1` only (`POSTGRES_BIND=0.0.0.0` opens it). The Traefik
  dashboard gets a random password per install (`liberty dashboard-password` regenerates it;
  `doctor` flags the historic default). The TLS overlays redirect HTTP to HTTPS and send
  security headers. Every `LIBERTY_*` / `POSTGRES_*` / `PGADMIN_*` variable also reads from
  `<NAME>_FILE` (Docker / Swarm / Kubernetes secrets).
- **Supply chain.** Python dependencies are pinned in `requirements.txt` (a pip-compile lock shared
  by the image, CI and the dev venv — the lock equals what the 7.0.57 image already ran); base
  images and the compose services are version-pinned and bumped by Dependabot; the release
  attaches an SBOM and provenance to the image and runs Trivy (fails on fixable CRITICAL / HIGH).
  The Oracle Instant Client is fetched from Oracle at image build time against a pinned SHA-256
  instead of 146 MB of zips in git (a local copy still works for air-gapped builds).
- **Request ids and JSON logs.** Every response carries `X-Request-ID` (the caller's or a fresh
  one) and every log line written while handling it carries the same id; `[app] log_format =
  "json"` emits one JSON object per line.
- **New `liberty-ops` command for Python installs** (pipx or venv, with or without systemd) — the
  twin of `release/liberty`: `status`, `doctor`, `start` / `stop` / `restart` / `logs`, `backup` /
  `restore` (config dir, apps dir, SQLite file, `pg_dump`), `migrate`, `upgrade [--version X]
  [--apps WHEEL]` (doctor → backup gate → `pipx upgrade` or pinned install → apps wheel →
  migrations → restart → report → status) and `rollback` (previous version + the pre-upgrade
  backup). Same report in Settings → History → Upgrades as the Docker path.

## 7.0.57 — 2026-10-26

**Reload**
- **Fixed: a config reload left some subsystems on the previous pool registry.** Change packages,
  saved grid views, the nomaflow job database and (on the file-watcher path) the auth backend kept
  the registry from before the reload and, because a disposed registry silently rebuilt engines
  from its old configuration, kept running with the previous pool credentials until a restart.
  Every reload path (Settings → Reload, the file watcher, a license rotation) now goes through one
  `rebuild_runtime` that re-points every component and closes the old registry for good.
- The framework now boots when the default database is down at startup (nomaflow is disabled for
  that run with a warning instead of blocking the whole app). New `GET /ready` readiness probe:
  `SELECT 1` on the default pool, 503 when it fails; `/health` stays a pure liveness check.

**Security**
- **DB errors no longer echo the SQL statement and the bound values** to regular users: they get the
  driver message plus an `error_id`; superusers keep the full text. The statement and binds are
  written to the server log only when the pool's `debug_sql` is on.
- **Refresh tokens rotate.** Each `/auth/refresh` returns a new refresh token and the one presented
  is consumed; presenting it again more than `[auth] refresh_reuse_grace` seconds later (default
  60 s — two browser tabs racing the same stored token) is refused. API clients must store the
  refresh token from every reply (the web app already does).
- **Login throttle**: after `[auth] login_max_failures` failed logins for a username inside
  `login_window_seconds` (default 10 in 5 min; 5× that per client address), `/auth/login` answers
  429 with `Retry-After`. `login_max_failures = 0` disables it.
- JWTs are signed with PyJWT (python-jose, unmaintained, is gone — same claims and secret, existing
  sessions keep working). A `LIBERTY_JWT_SECRET` shorter than 32 bytes is flagged once at startup.
- Anonymous `/info` reports counts and flags only; connector / pool names, the auth store location
  and the AI model show to authenticated callers.
- `POST /admin/import-package`: 50 MB upload cap and a 200 MB unpacked-size guard.

**Install**
- **Optional extras.** WeasyPrint (PDF reports), ldap3 (the `ldap_sync` job step) and Alembic +
  psycopg2 (the apps' schema migrations) are no longer core dependencies: install
  `liberty-next[all]` (or `[reports]` / `[ldap]` / `[alembic]`). The Docker image ships every extra
  unchanged. A core-only install boots without Pango; a PDF request then answers 503 with the
  install hint and markdown reports keep working.
- **Fixed: Package & Deploy upload never worked outside a venv that happened to carry
  `python-multipart`** — the dependency is now declared, and the upload check that rejected every
  real file as "missing 'package' file part" is corrected.

**Web app**
- **Faster first load**: the Monaco editor left the startup bundle (816 → 226 kB gzipped before the
  login page paints); it loads the first time a SQL editor opens.
- A rendering error in one tab no longer blanks the whole app: the tab shows the error with a
  Reload button and the other tabs keep working.
- The AI assistant reply can be **stopped** mid-stream; what was received is kept.
- The AI Assistant button follows the theme (a proper light-mode variant).

**Docs**
- `CLAUDE.md` is now a short map of the codebase; the full build narrative moved to
  `docs/history/`.

## 7.0.56 — 2026-10-26

**Connectors**
- **Fixed:** a hot reload of `connectors.toml` / `dictionary.toml` rebuilt the Oracle pools as *thin*
  engines (the file watcher didn't carry `[app] oracle_thick` into the rebuilt registry), so Native
  Network Encryption connections failed after any config edit until the next restart.

**Build, release and tests**
- **CI gates every release.** A new CI workflow runs the backend test suite and the frontend
  TypeScript check + production build on every push to `develop` and every pull request; the
  release workflow now waits for it, so nothing reaches PyPI or the Docker registry red.
- **Release notes are mandatory.** A release stops with a clear error when `RELEASE.md` has no
  section for the version being published (the previous behaviour inserted an empty placeholder —
  7.0.55 shipped that way). The git tag is now created *before* the PyPI publish.
- **Frontend lockfile repaired.** `package-lock.json` carried an inconsistent `yaml` entry that
  npm 10 rejected in the image build; it is regenerated and the image (and CI) now install with
  `npm ci`, which fails loudly if the lockfile ever drifts again.
- The health-endpoint tests no longer depend on the developer machine's local configuration.
- Dependabot keeps Python, npm, GitHub Actions and Docker base-image dependencies current
  (weekly, grouped, against `develop`).

**Docs**
- Removed references to planning documents that no longer exist (`docs/PLAN.md`,
  `docs/PHASE13.md`) and to a `liberty-apps/Dockerfile` that never did; the nomaflow operating
  guide lives in the apps repo (`docs/NOMAFLOW.md`).

## 7.0.55 — 2026-07-16

**Connectors — Oracle thick mode (Native Network Encryption)**
- **App-wide `[app] oracle_thick`.** A customer enabled Oracle Native Network Encryption, which
  python-oracledb's thin (pure-Python) mode can't negotiate (`DPY-3001`). When the flag is on, every
  Oracle pool is built on the **thick** OCI client (the Instant Client bundled in the image) instead
  of the thin async driver — `ThickAsyncEngine` presents the same `AsyncEngine` surface the framework
  uses (execute / stream / begin / dispose) over a sync SQLAlchemy engine, running each connection's
  DB calls on its own single-thread executor (oracledb connections aren't thread-safe). Postgres
  pools are untouched.
- The flag is **process-wide, not per pool**: `init_oracle_client()` is global to the process, so
  thick vs thin is all-or-nothing. It's exposed in Settings → App; a restart applies it.

## 7.0.54 — 2026-07-14

**Connectors — multi-environment (one connector, many pools)**
- **A SQL connector can now run against several pools.** Declare `pools = ["…"]` alongside the
  default `pool`, and the *same* queries + screens run against any of them — one connector serving
  multiple DB / JDE instances, no cloning of connectors or duplicating screens. The pool is chosen
  at runtime:
  - **UI** — the app switcher shows a **Pool** picker when the current app spans a multi-pool
    connector; picking a pool re-runs its screens against that instance. The choice rides on the
    `X-Liberty-Pool` header and is applied only to connectors that actually have that pool (an app's
    screens hit several connectors — a single-pool one keeps its default rather than erroring). The
    pick is per app and persisted.
  - **Jobs** — `sql_copy` / `sql_query` steps take `source_pool` / `target_pool` to target a
    specific instance without new connectors.
- The connector's `pool` (default) and `pools` (extra) are edited from a **dropdown of configured
  pools** in Settings → Connectors → Settings…, instead of typing names.
- Fully back-compatible: a connector with only `pool` behaves exactly as before. The allowed set is
  `[pool] + pools`; a request/job can't reach a pool outside it. Pool *names* are exposed to the UI
  picker — never the pool URL or credentials.

## 7.0.53 — 2026-07-14

**nomaflow**
- **Schedulable presets.** A job preset (a saved set of run parameters) can now carry its own
  cron + timezone. The scheduler fires the job on that schedule with the preset's params /
  op_kwargs / step toggles / log level — so one job runs on several schedules with different
  parameters, without cloning. Each preset has its own **enable** toggle, **independent of the
  job's `enabled`**: an enabled preset fires even when the job's own schedule is off (the job's
  `enabled` gates only the job's own cron). The Schedule view now lists one row per schedule (the
  job's cron plus each preset's), and a scheduled-but-disabled trigger is marked so it's clear
  why it isn't firing.
- **Name a clone; delete a job.** Duplicating a job now prompts for the new id (the editor's id is
  immutable, so the old auto `<id>_copy` couldn't be renamed). A **Delete** action removes a job
  from `jobs.toml` (config only — past run history is kept).
- **Fixed** the Run-with-parameters modal overflowing horizontally and pushing the "Save as
  preset" button off-screen.

**Docker**
- **pgAdmin binds to IPv4.** Recent `dpage/pgadmin4` images default the gunicorn listen address to
  `[::]` (IPv6); on a host with IPv6 disabled that fails to bind (`Address family not supported by
  protocol`) and pgAdmin never starts. The full-stack compose now sets
  `PGADMIN_LISTEN_ADDRESS=0.0.0.0`.

## 7.0.52 — 2026-07-05

**Docker**
- **Oracle thick-mode client now loads on the current base image.** The bundled Instant Client
  needs `libaio.so.1`, but Debian trixie ships libaio as `libaio1t64` providing `libaio.so.1t64`
  (the time_t package rename) — so `init_oracle_client()` failed with `DPI-1047: libaio.so.1:
  cannot open shared object file` even though the client and libaio were both present. The image
  now installs libaio in its own layer (no `--no-install-recommends`, which had skipped the real
  package) and adds a `libaio.so.1 → libaio.so.1t64` compat symlink — ABI-identical on the 64-bit
  arches we build, so thick-mode LOB-over-dblink fetches work out of the box with no manual step.
- **Release notes now bundled in the image.** `.dockerignore` excluded `**/*.md`, which stripped
  `RELEASE.md` / `RELEASE.fr.md` from the build context before they could be packaged — so
  Settings → Release notes showed "No release notes bundled with this build" in the container
  (it worked from source on a dev box). The two release-note files are now re-included.

## 7.0.51 — 2026-07-05

**Connectors**
- **Thick-mode fetch for LOBs over a database link.** python-oracledb's async (thin) mode can't
  fetch a LOB across a DB link (fails with ORA-22992 / ORA-03149 — the LOB comes back as a remote
  locator). `liberty.connectors.thick.fetch_thick(pools, pool, sql)` runs such a query in a
  short-lived subprocess that turns on the thick (OCI) client *there and only there*, returning the
  rows (LOBs materialised as bytes) to the async caller — the main app stays thin/async. The Oracle
  **Instant Client is now bundled in the image** (amd64 + arm64), and `PoolRegistry.oracle_connect_params`
  exposes a pool's decrypted DSN/creds for it. Use only where thin genuinely can't (a LOB SELECT over
  a dblink); everything else stays on the async driver.

## 7.0.50 — 2026-07-04

**Connectors**
- **Per-schema DB links (`#DBLINK.<NAME>#`)** — a pool can now map a DB-link suffix per schema
  (`[pools.X] dblinks = { SY = "@ORCLPROD", … }`), appended to a table *after* its
  `#SCHEMA.<NAME>#` prefix (`…F0092#DBLINK.SY#` → `SY920.F0092@ORCLPROD`). An unmapped or empty
  token drops out, so the same query runs locally where the schema isn't remote; a non-empty value
  must be a bare `@link` reference (config-injection guard).

**nomaflow**
- **Plugin log lines now reach the UI run log.** The per-run `RunLogHandler` was only bound to the
  `liberty.*` logger tree, so a plugin namespace registered before startup (e.g. `nomasx1`) had its
  records appear on stdout but never in the UI run log. `install()` now binds *every* registered
  namespace, honouring the deferred-attach contract.
- **Configurable run-log buffer** — `[jobs] run_log_max_lines` (default 5000) caps the per-run log
  ring buffer; raise it for jobs that legitimately emit tens of thousands of lines (e.g. a per-table
  ETL over thousands of tables) so the run's head isn't dropped.

## 7.0.49 — 2026-06-21

**Docs**
- French release notes (`RELEASE.fr.md`) brought up to date through 7.0.48 — native French entries
  for 7.0.39–7.0.48 (the file had been frozen at 7.0.27).

## 7.0.48 — 2026-06-21

**Screens**
- **`default_when` lock flag** — a conditional default can now seed a value without locking the
  field. `lock = false` fills the value when the condition becomes active but leaves it editable
  (e.g. default a lookup column to `*ALL` while the operator can still narrow it); `lock` omitted /
  `true` keeps the previous force-and-disable behaviour.

**Settings**
- Release notes render at the panel's text scale (the changelog no longer shows oversized headings).

## 7.0.47 — 2026-06-15

**Dialog**
- Hidden / non-field **key columns now rebind correctly** on save — the edit dialog snapshots every
  loaded column for the `_put`'s `:<COL>_ORIGINAL` binds (not just the rendered fields), so a row
  whose key is a hidden column updates the right record.
- **Dirty-detection** is scoped to the editable fields again, so cancelling a dialog without changes
  no longer pops the "unsaved changes" prompt.

**Wizards**
- The CRUD generator emits **upper-cased** column identifiers and bind names (matching the SELECT
  wizard) — JDE columns come out uppercase.
- The lookup / sequence generator no longer requires a table: you can **write the SQL directly** and
  still "Use this query".

**SQL / errors**
- Database errors split the **SQL and bound parameters into readable blocks** (one bind per line) in
  the expandable error detail.
- Colons inside string literals are escaped before SQLAlchemy parses binds, so a literal like
  `':0'` is no longer mistaken for a bind parameter.

## 7.0.46 — 2026-06-15

**Auth**
- **Silent token refresh** — the access token is refreshed automatically (a proactive timer plus a
  refresh-and-retry on any 401), so an active session no longer drops roughly every hour.

**Errors**
- Raw database errors collapse to a **concise summary with an expandable detail** in the screen
  dialog and the grid bulk-edit / proxy banners, instead of dumping the whole driver message.

**Dialog**
- Disabled **BOOLEAN / ENUM** fields render as a read-only checkbox / label (matching the grid),
  not the raw stored code.

## 7.0.45 — 2026-06-14

**Screen Creation Assistant**
- Build a screen from an **existing connector query** (read-only reuse), not only a physical table;
  query-backed catalog presets reuse the query instead of generating a duplicate.
- The **Grid view** step (the default shared view) is separated from the optional **Dialog columns**
  step; the read query selects every column and the view/dialog choose what's shown.
- Created screens set **`auto_load`** and the workspace refreshes after scaffolding, so the new
  screen opens without a manual browser reload.
- Column pickers: **tree-style parent-menu** picker, **collapsible + searchable** source-table
  groups, full-height scroll panes, per-table "add all", and loading spinners.

## 7.0.44 — 2026-06-13

**Audit trail**
- **In-flight value diff** — a row expands to its field-level BEFORE / AFTER values parsed on demand
  from the stored DML statement, so the source values table can be purged and still reconstructed.
- **Purge** and **rebuild-values** jobs to manage the audit history.
- Summary-view UX refinements (native expandable sub-rows in place of a nested grid).

## 7.0.43 — 2026-06-13

**Grid**
- **Saved grid views** — named shared views plus per-user views (columns, sort, grouping, page
  size), available from the grid's view picker.
- **Summary view** — server-aggregated parent rows (accurate counts over the full set) with a
  chevron that lazy-loads the underlying rows; per-day / month / year bucketing.

**Filters & jobs**
- Day-grain filtering on timestamp columns; a **WARNING** job run level.

## 7.0.42 — 2026-06-13

**Security**
- **PASSWORD-ruled columns** are encrypted at rest (AES-GCM `ENC:`), and a blank password on an
  UPDATE preserves the stored secret instead of overwriting it.

## 7.0.41 — 2026-06-13

**Reports**
- **Run-form dropdowns** — report parameters can declare `options`, and the run dialog renders a
  searchable select instead of a free input. Choices resolve server-side (a static list, the
  configured connectors, a connector's schemas, or a named connector query mapped to value/label),
  and cascade — e.g. an Application picker that lists apps by name on the chosen connector.

## 7.0.40 — 2026-06-12

**Docs**
- README: upgrade history & release notes, `release/upgrade.sh`, and a failed-publish recovery note
  (incl. the GitHub-App workflow-file tag-push limitation).

## 7.0.39 — 2026-06-12

**Config history**
- **Upgrade history** tracks software version changes on startup — framework **and** licensed apps,
  independently — surfaced under Settings → History → Upgrades with the release notes inline.
- **Release notes** shipped in the wheel (`RELEASE.md` / `.fr`), served per component.

## 7.0.27 — 2026-06-12

**Screen Creation Assistant**
- New superuser **Screen Creation Assistant** (sidebar, above Monitoring) — a guided wizard that turns
  picked tables into a live screen + dialog + menu in one pass: tables & joins, columns → tabs,
  dictionary review, and menu placement.
- **Catalog presets** — operator-managed table presets (`config/presets/`), browsable and searchable;
  selecting one pre-wires the joins. Ships a JD Edwards Address Book catalog.

**Dictionary**
- Shared scan table between the Dictionary editor and the assistant: existing entries are detected and
  only missing ones are proposed, with Format/Rule dropdowns, rule value, **UDC lookup params**, and
  default.

**Config history**
- **Upgrade history** — Settings → History → Upgrades records each application version change.
- **Release notes** — this view.

## 7.0.26 — 2026-06-01

- Screen + dependency **bundle versioning** (Phase 2): every screen save snapshots its dependency
  closure; restore reverts the screen *with* its queries/lookups/dictionary entries.
- **Retention purge** job for config-version snapshots; per-version and per-file delete.
- Read-only screen mode; move a field between dialog tabs from the inspector.
