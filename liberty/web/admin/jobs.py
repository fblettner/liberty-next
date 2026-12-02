"""``/admin`` — nomaflow jobs.toml (split from ``liberty/web/admin.py``)."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import tomlkit
from fastapi import HTTPException, Request, status
from liberty.web.admin._base import _drop_none, _snapshot_config, router
from pydantic import BaseModel, ValidationError

from liberty.web.jobs import Editor as JobsEditor
from liberty.web.deps import request_language
from liberty.web.save_errors import config_invalid

# ── nomaflow jobs.toml (Phase 13 — see docs/NOMAFLOW-UI.md §5) ────────────────────────────────
# Unlike pools/connectors/charts/dashboards (dict-keyed sections), jobs.toml's top level is a
# ``[[jobs]]`` *array of tables*. So the wire shape is a list, not a {key: value} map: GET
# returns ``{path, jobs: [...]}``, PUT accepts ``{jobs: [...]}``. The GET returns *merged* jobs
# (``[jobs.step_defaults]`` expanded into each step) — the editor works on fully-expanded steps;
# see NOMAFLOW-UI.md §4.


# The jobs editor is open to ``nomaflow:edit`` (see liberty/web/jobs.py), not only a superuser.


@router.get("/config/jobs/parsed", summary="Get jobs config")
async def get_jobs_parsed(request: Request, _: JobsEditor) -> dict[str, Any]:
    """The current ``jobs.toml`` parsed and normalised — ``{path, meta, jobs: [<Job dict>...]}``.

    A missing file → an empty job list (+ default meta). ``step_defaults`` is merged into
    each step (the loader does this); default-valued keys are dropped so the wire payload
    stays terse. ``by_alias=True`` so the ``schema`` field on SQL endpoints round-trips as
    ``schema`` (the model's Python attribute is ``schema_`` — see
    :class:`liberty.jobs.schema.SqlEndpoint`).

    ``meta`` carries the file-level settings — today the version + the retention policy.
    Returned with defaults included (``exclude_defaults=False``) so the UI sees the
    EFFECTIVE policy (30 / 100 / 60) rather than ``{}`` for a meta block that's still
    using the schema defaults — without this, the RetentionPanel can't initialise its
    inputs to the values the scheduler is actually using."""
    from liberty.jobs import load_jobs

    from liberty.jobs.builtin import builtin_jobs

    from liberty.jobs.registry import raw_job_tables, unresolved_dump

    path = Path(request.app.state.settings.jobs.config_path)
    # with the framework's built-in jobs: the editor shows them, and saving one writes it to the file
    registry = load_jobs(path, builtins=builtin_jobs(request.app.state.settings))
    # the jobs as the file writes them: a ``${VAR}`` reference is sent as written, never the environment's value
    # (a description or a step naming ``${LIBERTY_MASTER_KEY}`` would show the key) — the runner resolves at run time
    raw = raw_job_tables(path)
    approvals = getattr(getattr(request.app.state, "jobs", None), "approvals", None)
    return {
        "path": str(path),
        # Defaults included on purpose — see docstring. Without this the panel inputs
        # would be blank for a fresh install where the operator hasn't customised meta.
        "meta": registry.config.meta.model_dump(),
        "jobs": [unresolved_dump(j, raw.get(j.id)) for j in registry.jobs()],
        # each job holding steps that reach the server: approved, or awaiting a superuser's approval (liberty.jobs.approval)
        "approvals": {j.id: st for j in registry.jobs() if approvals is not None and (st := approvals.state_of(j)) is not None},
    }


class JobsBody(BaseModel):
    jobs: list[dict[str, Any]]
    # Optional so existing callers that only PUT ``jobs`` (the JobEditor save flow)
    # keep working unchanged — when omitted, the file's existing [meta] block is
    # preserved. The RetentionPanel always sends meta so its edits land.
    meta: dict[str, Any] | None = None




def _restore_env_refs(new: Any, raw: Any) -> Any:
    """See :func:`liberty.jobs.registry.restore_env_refs`."""
    from liberty.jobs.registry import restore_env_refs

    return restore_env_refs(new, raw)


def _merge_jobs(doc: Any, text: str, path: Path, submitted: list[dict[str, Any]], builtins: dict[str, Any] | None = None) -> Any:
    """The ``jobs`` array to write: a submitted job identical to what the file loads to keeps its
    table as it is on disk (text, comments, ``${…}`` references, ``step_defaults``); a changed or new
    job is written from the submission with its ``${…}`` references restored. Order, additions and
    deletions follow the submission.

    A framework built-in job (*builtins*, :mod:`liberty.jobs.builtin`) the file does not hold is written
    only when it was changed: the editor lists it with the others, and saving any job put it in the file
    as it is — a copy that then outlives the framework's own definition."""
    from liberty.config import substitute_env
    from liberty.jobs import load_jobs
    from liberty.jobs.registry import _merge_step_defaults
    from liberty.jobs.schema import Job

    old_tables = {str(t.get("id")): t for t in (doc.get("jobs") or [])}
    raw_jobs: dict[str, dict[str, Any]] = {}
    for j in (tomllib.loads(text).get("jobs") or []) if text.strip() else []:
        j = dict(j)
        defaults = j.pop("step_defaults", None)
        if defaults:
            j["steps"] = [_merge_step_defaults(defaults, st) for st in j.get("steps", [])]
        raw_jobs[str(j.get("id"))] = j
    loaded = {j.id: j for j in load_jobs(path).jobs()} if path.exists() else {}
    out = tomlkit.aot()
    for job in submitted:
        jid = str(job.get("id"))
        if jid not in old_tables and builtins and jid in builtins and Job.model_validate(substitute_env(_drop_none(job))) == builtins[jid]:
            continue
        if jid in old_tables and jid in loaded and Job.model_validate(substitute_env(_drop_none(job))) == loaded[jid]:
            out.append(old_tables[jid])
        else:
            out.append(_drop_none(_restore_env_refs(job, raw_jobs.get(jid))))
    return out


@router.put("/config/jobs/parsed", summary="Update jobs config")
async def put_jobs_parsed(body: JobsBody, request: Request, principal: JobsEditor) -> dict[str, object]:
    """Validate the submitted jobs (+ optional meta) against :class:`liberty.jobs.JobsFile`,
    then rewrite ``jobs.toml`` via ``tomlkit`` — preserving comments + formatting on
    untouched sections. Re-parses the result before writing. Does not reload — call
    ``POST /admin/reload`` afterwards to apply.

    The body carries already-expanded steps (no ``step_defaults``); ``Job``'s ``extra="forbid"``
    rejects a stray ``step_defaults`` key. Saving a job therefore normalises its hand-authored
    ``step_defaults`` block away (NOMAFLOW-UI.md §4); the jobs left unchanged keep their text as it
    is on disk, ``${…}`` references included (``_merge_jobs``).

    ``meta`` is optional: when present it REPLACES the file's existing ``[meta]`` block
    (so retention edits land); when absent the existing block is preserved. The JobEditor
    flow omits meta + the RetentionPanel sends it — neither steps on the other.

    ``nomaflow:edit`` saves the jobs; the ``[meta]`` policies (retention, missed schedule) stay
    with a superuser."""
    from liberty.config import substitute_env
    from liberty.jobs import JobsFile

    if body.meta is not None and not principal.is_superuser:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Superuser required for the jobs policies ([meta])")

    # The editor sends the jobs as the file writes them (``${VAR}`` unresolved — see the GET): they are checked as the
    # loader will read them, resolved.
    try:
        validate_payload: dict[str, Any] = {"jobs": body.jobs}
        if body.meta is not None:
            validate_payload["meta"] = body.meta
        JobsFile.model_validate(substitute_env(validate_payload))
    except ValidationError as exc:
        raise config_invalid("jobs", exc, validate_payload, JobsFile, language=request_language(request)) from exc
    # an active schedule that leaves a required parameter empty would fail at each fire: refused here, said by name —
    # for the jobs this save changes (another job of the file, saved before, does not block it)
    from liberty.jobs import load_jobs
    from liberty.jobs.schema import Job

    cfg_path = Path(request.app.state.settings.jobs.config_path)
    on_file = {j.id: j for j in load_jobs(cfg_path).jobs()} if cfg_path.exists() else {}
    submitted = [Job.model_validate(substitute_env(_drop_none(raw))) for raw in body.jobs]
    problems = [p for job in submitted if on_file.get(job.id) != job for p in job.schedule_problems()]
    if problems:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="; ".join(problems))
    # the function a changed python step names: an application's or one of the framework's job functions only
    # (liberty.jobs.allowed) — a job left as it is on disk is not asked again
    for i, (raw_job, job) in enumerate(zip(body.jobs, submitted, strict=True)):
        if on_file.get(job.id) == job:
            continue
        try:
            Job.model_validate(substitute_env(_drop_none(raw_job)), context={"saving": True})
        except ValidationError as exc:
            raise config_invalid("jobs", exc, raw_job, Job, prefix=("jobs", i), language=request_language(request)) from exc

    path = Path(request.app.state.settings.jobs.config_path)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    doc = tomlkit.parse(text) if text.strip() else tomlkit.document()
    if body.jobs:
        # Only the jobs that changed are rewritten (``_merge_jobs``): the builder sends every job
        # loaded with ``${…}`` resolved, and writing them all back put one server's paths in the file.
        # TOML has no null: a cleared field (``null``) is dropped — the model's default takes over.
        from liberty.jobs.builtin import builtin_jobs

        builtins = {j.id: j for j in builtin_jobs(request.app.state.settings)}
        doc["jobs"] = _merge_jobs(doc, text, path, body.jobs, builtins)
    elif "jobs" in doc:
        del doc["jobs"]
    # Replace the [meta] block when one was submitted. Assigning a plain dict lets
    # tomlkit lay it out as nested tables (``[meta]`` + ``[meta.retention]``) the
    # same way a hand-authored file would; the round-trip parse below catches any
    # malformed shape before it touches disk.
    if body.meta is not None:
        doc["meta"] = _drop_none(body.meta)   # a policy field left blank (files_days) arrives as null

    new_text = tomlkit.dumps(doc)
    try:
        # Validate the FULL re-parsed document, not just the jobs list — a meta-only
        # change wouldn't be caught by the jobs-only validate above. Read as the loader reads it:
        # a job left unchanged keeps its ``step_defaults`` on disk, which the bare model refuses —
        # saving any job then failed as soon as another job of the file carried that block.
        from liberty.jobs.registry import parse_jobs_data

        parse_jobs_data(tomllib.loads(new_text))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"resulting jobs are invalid: {exc}") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    _snapshot_config(request, path)
    path.write_text(new_text, encoding="utf-8")
    approvals = await _record_approvals(request, principal, on_file, new_text)
    return {"saved": True, "path": str(path), **({"approvals": approvals} if approvals else {})}


async def _record_approvals(request: Request, principal: Any, on_file: dict[str, Any], new_text: str) -> dict[str, Any]:
    """What a save means for the approvals (:mod:`liberty.jobs.approval`), for each job whose steps that reach the
    server this save changed: saved by a superuser, approved in his name; by anyone else, awaiting approval — the
    superusers are told in their inbox. Returns ``{job id: its approval state}`` of those jobs."""
    import logging

    from liberty.jobs.registry import parse_jobs_data

    approvals = getattr(getattr(request.app.state, "jobs", None), "approvals", None)
    if approvals is None:
        return {}
    out: dict[str, Any] = {}
    newly: list[Any] = []
    try:
        written = parse_jobs_data(tomllib.loads(new_text)).jobs
        for job in written:
            d = approvals.digest(job)
            before = on_file.get(job.id)
            if d is None or (before is not None and approvals.digest(before) == d):
                continue
            if principal.is_superuser:
                await approvals.approve(job, principal.username)
            elif await approvals.record_change(job, principal.username):
                newly.append(job)
            out[job.id] = approvals.state_of(job)
    except Exception as exc:  # noqa: BLE001 — the file is saved; a job then waits for its approval
        logging.getLogger(__name__).warning("nomaflow.approval: the save's approvals were not recorded: %s", exc)
    if newly:
        await _tell_superusers(request, principal, newly)
    return out


async def _tell_superusers(request: Request, principal: Any, jobs: list[Any]) -> None:
    """A portal notification to every active superuser: these jobs await their approval. Best-effort."""
    import logging

    from liberty.jobs.approval import steps_needing_approval

    dispatcher = getattr(request.app.state, "notify", None)
    backend = getattr(request.app.state, "auth_backend", None)
    if dispatcher is None or backend is None:
        return
    try:
        from liberty.notify.dispatcher import Message

        users = [u for u in await backend.list_users() if getattr(u, "is_superuser", False) and getattr(u, "is_active", True)]
        recipients = [f"user:{u.username}" for u in users if u.username != principal.username]
        if not recipients:
            return
        for job in jobs:
            steps = ", ".join(f"{s.name} ({s.type.value}{': ' + s.callable if s.callable else ''})"
                              for s in steps_needing_approval(job, work_area=request.app.state.jobs.approvals.work_area, protected=request.app.state.jobs.approvals.protected))
            await dispatcher.dispatch(Message(
                subject=f"Job {job.id} awaits your approval",
                body=f"{principal.username} changed the job {job.id}: its step(s) {steps} reach the server. It does not run "
                     f"until a superuser approves it (Nomaflow → Jobs).",
                link=f"/nomaflow/jobs/{job.id}", rule=f"job:{job.id}:approval", payload={"job": job.id, "changed_by": principal.username},
            ), channels=["portal"], recipients=recipients)
    except Exception as exc:  # noqa: BLE001 — a notification never fails a save
        logging.getLogger(__name__).warning("nomaflow.approval: superusers not notified: %s", exc)
