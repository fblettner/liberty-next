---
name: liberty-explorer
description: the map of liberty-next's Data Explorer (liberty/explorer: explorer.toml models, discovered fields, the query engine, calculated fields, saved analyses / dashboards, the server-side report, labels, API sources). Read it before changing or reviewing an Explorer model, an analysis or the engine.
---

# liberty-explorer

Moved verbatim from liberty-next's CLAUDE.md map on 2026-12-20 (it is loaded only when a task touches this domain). Keep it current when the code changes — a new module, a route, a rule — as CLAUDE.md is kept.

```
  explorer/               the Data Explorer (C3): config.py (explorer.toml: hub, entities (a query or a table)
                          with cardinality / key / measures / default_date, relations on column pairs, an
                          optional `preset`), model.py (fields discovered from each entity query's columns +
                          dictionary / screen hints, type classes, materialize_preset = apply_preset + resolve_relations
                          on data items with dd_prefix (the builder's "apply a preset", POST /admin/explorer/
                          from-preset), ModelCache per app / model cleared on reload), engine.py (one
                          GROUP BY per request: row sources ≤ one many-side entity, one-side LEFT
                          JOINs, correlated sub-queries / EXISTS for many-side measures / filters,
                          scope per entity via SQLConnector.scoped_select, buckets / merge / sort /
                          Top N in Python; detail mode paged + drill from a cell), calc.py (the
                          calculated-field language: typed, compiled to dialect SQL, never free SQL),
                          store.py (saved analyses / dashboards on the user-views store: shared under
                          the `*` user, private under the owner; sync_bundled applies the catalogue
                          of explorer.toml once, refreshes untouched copies, keeps deletions),
                          report.py (the server-side reading of a saved AnalysisDefinition: period
                          presets, forced window, build_sections → xlsx / pdf through reports/; labels.py = a coded
                          column written as its label / code / both), api_source.py (an entity that is an API endpoint
                          with rows: read once, filtered / grouped / paged in Python — the engine's entry points hand over;
                          stands alone, no calculated field; an `equals` on an endpoint parameter is sent to it)
```
