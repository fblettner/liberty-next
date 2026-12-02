"""JobRegistry — owns the parsed ``jobs.toml`` and answers job lookups.

Mirrors :class:`~liberty.connectors.registry.ConnectorRegistry` in shape: a
parsed Pydantic config goes in, the registry exposes accessor methods, and
:func:`load_jobs` is the factory that wires path → TOML → ``${VAR}`` substitution
→ ``step_defaults`` merge → Pydantic validation. Hot-reload (Phase 13c) will
construct a fresh registry from a fresh file and swap it into ``app.state``.
"""

from __future__ import annotations

import tomllib
from copy import deepcopy
from pathlib import Path
from typing import Any

from liberty.config import substitute_env
from liberty.jobs.schema import Job, JobsFile


class UnknownJobError(LookupError):
    """Raised by :meth:`JobRegistry.get` for an unknown job id."""

    def __init__(self, job_id: str) -> None:
        super().__init__(f"unknown job id: {job_id!r}")
        self.job_id = job_id


class JobRegistry:
    """Holds the parsed :class:`JobsFile` and lets callers look up jobs by id."""

    def __init__(self, config: JobsFile) -> None:
        self._config = config
        self._jobs: dict[str, Job] = {j.id: j for j in config.jobs}

    @property
    def config(self) -> JobsFile:
        return self._config

    def jobs(self) -> list[Job]:
        """All jobs, in file order."""
        return list(self._jobs.values())

    def replace(self, job: Job) -> None:
        """Swap one job in place (same id) — the pause / resume route updates the live registry
        without a full reload; the file order is kept."""
        if job.id not in self._jobs:
            raise UnknownJobError(job.id)
        self._jobs[job.id] = job
        self._config.jobs = [job if j.id == job.id else j for j in self._config.jobs]

    def get(self, job_id: str) -> Job:
        try:
            return self._jobs[job_id]
        except KeyError:
            raise UnknownJobError(job_id) from None

    def scheduled_jobs(self) -> list[Job]:
        """The jobs the scheduler registers: those with at least one schedule that fires. A job with none
        is run by hand only (still triggerable via :samp:`POST /admin/jobs/{id}/run`)."""
        return [j for j in self._jobs.values() if j.active_schedules()]


# --------------------------------------------------------------------------- #
# loader
# --------------------------------------------------------------------------- #


def load_jobs(
    path: Path | str,
    *,
    env: dict[str, str] | None = None,
    builtins: list[Job] | None = None,
    unlicensed: frozenset[str] | set[str] | None = None,
) -> JobRegistry:
    """Read ``jobs.toml`` at *path* and build a :class:`JobRegistry`.

    Order of operations:

    1. Read the file (a missing file → empty registry; no error).
    2. ``${NAME}`` / ``${NAME:-default}`` substitution against ``env`` (or the
       process environment when *env* is None).
    3. For each job, pop ``step_defaults`` and merge it into every step (the
       step's own values win on conflict; nested ``source``/``target``/``mapping``
       dicts are shallow-merged so step ``source.table`` doesn't wipe out
       ``source.connector`` from the defaults).
    4. Pydantic validation of the resulting :class:`JobsFile`.

    *builtins* are the jobs the framework ships itself (:mod:`liberty.jobs.builtin`): each is
    added after the file's jobs unless the file has a job of that id — the file's version wins.

    *unlicensed*: the licensed applications the key does not cover (the connector registry's). A job that names
    its ``applications`` is left out when none of them is offered — not listed, not scheduled, not run. The editor
    reads without it: it shows the whole file.

    Returns an empty registry for a missing file — the framework should boot
    without nomaflow as long as the operator hasn't provided a catalogue yet.
    """
    path = Path(path)
    if not path.exists():
        return JobRegistry(JobsFile(jobs=list(builtins or [])))
    with path.open("rb") as f:
        data: dict[str, Any] = tomllib.load(f)
    config = parse_jobs_data(data, env=env)
    in_file = {j.id for j in config.jobs}
    config.jobs = [*config.jobs, *(b for b in builtins or [] if b.id not in in_file)]
    if unlicensed:
        config.jobs = [j for j in config.jobs if not j.applications or any(a not in unlicensed for a in j.applications)]
    return JobRegistry(config)


def parse_jobs_data(data: dict[str, Any], *, env: dict[str, str] | None = None) -> JobsFile:
    """The content of a ``jobs.toml`` (already read as a dict) as the loader takes it: ``${…}``
    resolved, each job's ``step_defaults`` merged into its steps, then validated. What checks a
    file about to be written must read it this way too — validating the raw content refuses the
    ``step_defaults`` a job legitimately carries on disk."""
    data = substitute_env(data, env=env)
    for job in data.get("jobs", []):
        defaults = job.pop("step_defaults", None)
        if defaults:
            job["steps"] = [
                _merge_step_defaults(defaults, step) for step in job.get("steps", [])
            ]
    return JobsFile.model_validate(data)


_MERGEABLE_DICTS = ("source", "target", "headers", "mapping", "op_kwargs")


def _merge_step_defaults(defaults: dict[str, Any], step: dict[str, Any]) -> dict[str, Any]:
    """One-level deep-merge of *defaults* into *step* (step's values win).

    The known nested-dict fields (``source``, ``target``, ``headers``,
    ``mapping``, ``op_kwargs``) get shallow-merged so a step that sets
    ``source.table`` keeps ``source.connector`` inherited from the defaults.
    Everything else is a straight overlay: if the step provides the key, it
    wins; otherwise it falls back to the default.
    """
    out: dict[str, Any] = deepcopy(defaults)
    for k, v in step.items():
        if k in _MERGEABLE_DICTS and isinstance(v, dict) and isinstance(out.get(k), dict):
            merged = dict(out[k])
            merged.update(v)
            out[k] = merged
        else:
            out[k] = v
    return out


# --------------------------------------------------------------------------- #
# the jobs as the file writes them (``${…}`` not resolved)
# --------------------------------------------------------------------------- #


def raw_job_tables(path: Path | str) -> dict[str, dict[str, Any]]:
    """``{job id: the job's table}`` as *path* writes it — ``step_defaults`` merged into its steps, the ``${…}``
    references NOT resolved. A missing or unreadable file → ``{}``."""
    p = Path(path)
    try:
        data = tomllib.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for j in data.get("jobs") or []:
        if not isinstance(j, dict):
            continue
        j = dict(j)
        defaults = j.pop("step_defaults", None)
        if defaults:
            j["steps"] = [_merge_step_defaults(defaults, st) for st in j.get("steps", [])]
        out[str(j.get("id"))] = j
    return out


def restore_env_refs(new: Any, raw: Any) -> Any:
    """*new* (a job loaded with ``${…}`` resolved) with each value that equals the resolution of the file's ``${…}``
    reference at the same place put back as that reference — so what a page shows, or a save writes, is never the
    environment's value (a password, a server's path). Lists of named entries (steps, params) pair by ``name``, other
    lists by position."""
    from liberty.config import _as_text, substitute_env

    if isinstance(raw, str) and "${" in raw:
        resolved = substitute_env(raw)
        if resolved == new or (_as_text(new) is not None and resolved == _as_text(new)):
            return raw
        return new
    if isinstance(new, dict) and isinstance(raw, dict):
        return {k: restore_env_refs(v, raw.get(k)) for k, v in new.items()}
    if isinstance(new, list) and isinstance(raw, list):
        named = all(isinstance(x, dict) and "name" in x for x in raw)
        by_name = {x["name"]: x for x in raw} if named else {}
        return [restore_env_refs(v, by_name.get(v.get("name")) if named and isinstance(v, dict) else (raw[i] if i < len(raw) else None))
                for i, v in enumerate(new)]
    return new


def unresolved_dump(job: Job, raw: dict[str, Any] | None) -> dict[str, Any]:
    """*job* as the editor and the job pages read it: its terse dump with every ``${…}`` reference of *raw* (its
    table in the file) put back unresolved."""
    dump = job.model_dump(by_alias=True, exclude_defaults=True, exclude_none=True)
    return restore_env_refs(dump, raw) if raw else dump
