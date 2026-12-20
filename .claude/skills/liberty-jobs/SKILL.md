---
name: liberty-jobs
description: the map of liberty-next's jobs engine nomaflow (liberty/jobs: approval, allowed callables, schedules, registry, runner, scheduler, missed runs, retention, the steps — sql_query, sql_copy, http, python, ldap_sync, call_job, report, notify, file_load —, the work area) and liberty/etl. Read it before changing or reviewing a job, a step, a schedule or a load.
---

# liberty-jobs

Moved verbatim from liberty-next's CLAUDE.md map on 2026-12-20 (it is loaded only when a task touches this domain). Keep it current when the code changes — a new module, a route, a rule — as CLAUDE.md is kept.

```
  jobs/ (nomaflow)        approval.py (a step that reaches the server — `python`, a `file_load` outside the work area: `needs_approval` —
                          runs only once a superuser approved its digest; ly2_job_approval, never config; delivered / builtin jobs trusted, and the jobs of a package imported here — <config>/.bundled/apps/<app>/config/jobs.toml),
                          allowed.py (a python step's callable: the applications' plugins and the framework's own job functions only), schema.py (jobs.toml), a job's `schedules` (each named: cron, timezone, enabled, preset, pool, params — `with_schedules` reads the older `schedule` / `enabled` on the job and on a preset into it; the scheduler's trigger id is `<job>::schedule::<name>`), its `label` / `l` (its short name per language) and `category` (JOB_CATEGORIES, or the installation's own: the Jobs page groups by application then category — frontend services/jobGroups.ts, tested), registry (load_jobs adds builtin.py's jobs — the framework's own, e.g.
                          liberty-usage-report — unless jobs.toml has the id), runner (state machine, retries,
                          cancel), scheduler (APScheduler, single process), recovery, retention,
                          missed.py (missed-schedule check: expected cron instants vs the run
                          history → MISSED runs + the `missed` job event), runlog, wiring, steps/{sql_query,sql_copy,http,python,ldap_sync,call_job,report (a saved
                          explorer analysis / dashboard or a plugin report → xlsx / pdf in the run's work area, under
                          a user's or role's scope), notify (the dispatcher, the run's files attached; `user:{USER}` = who started the run),
                          file_load (xlsx / csv → table, replace_partition in one transaction; numbers written as text read by `parse_number` / `decimal_separator`; the file
                          from `path`, a per-fire upload or a watched folder)}, files.py (the work area:
                          `[jobs] files_dir`, uploads, rejects reports)
  etl/                    streaming copy + snapshot / truncate / audit primitives for the steps
```
