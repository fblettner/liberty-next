"""The licence usage report (environment, version, enabled accounts) sent once a day to the
licence management tool — the report NomaUBL sends, in the shape built into it — as a nomaflow
job the framework ships itself: visible, run now, paused like any job."""

from __future__ import annotations

import asyncio
import json
import time
import tomllib
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from liberty import __version__
from liberty.config import (
    AISettings, AppSettings, AuthSettings, ChartSettings, ConnectorSettings, DashboardSettings, JobsSettings,
    LicenseSettings, MenuSettings, ScreenSettings, Settings,
)
from liberty.jobs.builtin import USAGE_JOB_ID, builtin_jobs
from liberty.jobs.registry import load_jobs
from liberty.licensing import usage
from liberty.main import create_app
from tests.test_web_jobs import _CONNECTORS_TOML, _JOBS_TOML, JWT_SECRET, _h, _seed_db

URL = "https://lms.test/api/usage"


def _settings(tmp_path, *, key: str = "the.licence.key", url: str = URL, environment: str = "Production", seed: bool = True) -> Settings:
    """Settings on a database under *tmp_path*; ``seed=False`` for a second look at the same one."""
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    conn_toml = tmp_path / "connectors.toml"
    conn_toml.write_text(_CONNECTORS_TOML.format(db_url=db_url))
    jobs_toml = tmp_path / "jobs.toml"
    if seed:
        jobs_toml.write_text(_JOBS_TOML)
        _seed_db(db_url)
    return Settings(
        app=AppSettings(static_dir="", environment=environment),
        connectors=ConnectorSettings(config_path=Path(conn_toml)),
        menus=MenuSettings(config_path=tmp_path / "menus.toml"), screens=ScreenSettings(config_path=tmp_path / "screens.toml"),
        charts=ChartSettings(config_path=tmp_path / "charts.toml"), dashboards=DashboardSettings(config_path=tmp_path / "dashboards.toml"),
        auth=AuthSettings(backend="db", jwt_secret=JWT_SECRET, pool="default"),
        ai=AISettings(enabled=False),
        jobs=JobsSettings(config_path=Path(jobs_toml), pool="default"),
        license=LicenseSettings(key=key, usage_url=url),
    )


@pytest.fixture
def lms(monkeypatch):
    """A stand-in for the licence tool: records what it receives, answers as it does."""
    seen: list[dict] = []
    answer = {"status": 200, "body": {"ok": True, "full": False}}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append({"url": str(request.url), "auth": request.headers.get("authorization"), "body": json.loads(request.content)})
        return httpx.Response(answer["status"], json=answer["body"])

    real = httpx.AsyncClient
    monkeypatch.setattr(usage.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    return seen, answer


# -- the built-in job --------------------------------------------------------------------


def test_the_job_exists_only_where_there_is_something_to_report(tmp_path) -> None:
    usage = lambda settings: [j for j in builtin_jobs(settings) if j.id == USAGE_JOB_ID]   # noqa: E731
    (job,) = usage(_settings(tmp_path))
    assert [(s.schedule, s.enabled) for s in job.schedules] == [("17 4 * * *", True)]
    assert job.steps[0].callable == "liberty.licensing.usage:send_usage_report"
    assert usage(_settings(tmp_path, key="", seed=False)) == []             # the open framework: no key, no report, no job
    assert usage(_settings(tmp_path, key="   ", seed=False)) == []
    assert usage(_settings(tmp_path, url="", seed=False)) == []             # the address blanked: nothing is sent


def test_load_jobs_adds_a_built_in_unless_the_file_has_it(tmp_path) -> None:
    s = _settings(tmp_path)
    builtins = [j for j in builtin_jobs(s) if j.id == USAGE_JOB_ID]
    ids = [j.id for j in load_jobs(s.jobs.config_path, builtins=builtins).jobs()]
    assert ids[-1] == USAGE_JOB_ID and len(ids) == len(load_jobs(s.jobs.config_path).jobs()) + 1    # after the file's jobs
    # written into the file (paused, another hour): the file's version is the job
    path = Path(s.jobs.config_path)
    path.write_text(path.read_text() + f'\n[[jobs]]\nid = "{USAGE_JOB_ID}"\nenabled = false\nschedule = "0 6 * * 1"\n'
                    '[[jobs.steps]]\ntype = "python"\nname = "send"\ncallable = "liberty.licensing.usage:send_usage_report"\n')
    mine = load_jobs(path, builtins=builtins).get(USAGE_JOB_ID)
    assert [(s.schedule, s.enabled) for s in mine.schedules] == [("0 6 * * 1", False)]
    assert [j.id for j in load_jobs(path, builtins=builtins).jobs()].count(USAGE_JOB_ID) == 1
    # no jobs.toml at all: the built-in alone
    assert [j.id for j in load_jobs(tmp_path / "none.toml", builtins=builtins).jobs()] == [USAGE_JOB_ID]


# -- the report --------------------------------------------------------------------------


def test_the_report_is_nomaubls_shape_without_monthly_figures(tmp_path, monkeypatch) -> None:
    from liberty.runtime import load_registry

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    s, other = _settings(tmp_path / "a"), _settings(tmp_path / "b")

    async def go():
        reg = load_registry(s, None)
        try:
            return await usage.build_reports(s, reg), usage.fingerprint(s, reg), usage.fingerprint(other, load_registry(other, None))
        finally:
            await reg.aclose()

    monkeypatch.setattr(usage, "apps_version", lambda config_dir: None)
    reports, again, elsewhere = asyncio.run(go())
    framework = {"product": "liberty-next", "environment": "Production", "fingerprint": again, "version": __version__,
                 "users": 5, "full": True, "months": []}          # the five enabled accounts of the seed
    assert reports == [framework]                                    # no applications installed: the framework alone
    seen_dirs: list = []
    monkeypatch.setattr(usage, "apps_version", lambda config_dir: seen_dirs.append(config_dir) or "0.1.11")
    assert asyncio.run(go())[0] == [framework, {**framework, "product": "liberty-apps", "version": "0.1.11"}]   # the same, but product and version
    assert seen_dirs[0] == s.connectors.config_path.parent
    assert len(again) == 16 and elsewhere != again                   # another database, another installation
    # applications upgraded one by one as packages: the oldest says the version, each one its own (an optional field)
    monkeypatch.setattr(usage, "application_versions", lambda settings: {"nomasx1": "0.1.96", "nomaubl": "0.1.95", "jdedwards": "0.1.100"})
    reports = asyncio.run(go())[0]
    assert reports[0] == framework and "applications" not in reports[0]          # the framework's report: as before
    assert reports[1] == {**framework, "product": "liberty-apps", "version": "0.1.95",
                          "applications": {"nomasx1": "0.1.96", "nomaubl": "0.1.95", "jdedwards": "0.1.100"}}


def test_the_job_sends_the_report_and_shows_it(tmp_path, lms, monkeypatch) -> None:
    seen, answer = lms
    monkeypatch.setattr(usage, "apps_version", lambda config_dir: "0.1.11")
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        h = _h(client, "admin")
        listed = {j["id"]: j for j in client.get("/admin/jobs", headers=h).json()["jobs"]}
        assert USAGE_JOB_ID in listed and listed[USAGE_JOB_ID]["scheduled"] is True                     # visible like any job

        run_id = client.post(f"/admin/jobs/{USAGE_JOB_ID}/run", headers=h, json={}).json()["run_id"]
        detail = _finished(client, h, run_id)
        assert (detail.get("run") or detail)["state"] == "SUCCEEDED", detail
        assert len(seen) == 2 and {s["url"] for s in seen} == {URL} and {s["auth"] for s in seen} == {"Bearer the.licence.key"}
        base = {"environment": "Production", "fingerprint": seen[0]["body"]["fingerprint"], "users": 5, "full": True, "months": []}
        assert [s["body"] for s in seen] == [{"product": "liberty-next", "version": __version__, **base},
                                              {"product": "liberty-apps", "version": "0.1.11", **base}]
        assert "liberty-next" in json.dumps(detail) and "liberty-apps 0.1.11 -> HTTP 200" in json.dumps(detail)   # the run shows both sends

        # refused by the tool: the run fails with the reason
        answer.update(status=401, body={"detail": "Invalid licence key"})
        run_id = client.post(f"/admin/jobs/{USAGE_JOB_ID}/run", headers=h, json={}).json()["run_id"]
        detail = _finished(client, h, run_id)
        assert (detail.get("run") or detail)["state"] == "FAILED" and "liberty-next: HTTP 401" in json.dumps(detail) and "Invalid licence key" in json.dumps(detail)
        assert len(seen) == 3                                         # the first report refused: the second is not sent


def _finished(client: TestClient, h: dict, run_id: str) -> dict:
    for _ in range(100):
        d = client.get(f"/admin/jobs/runs/{run_id}", headers=h).json()
        if (d.get("run") or d).get("state") not in ("QUEUED", "RUNNING", "PENDING"):
            return d
        time.sleep(0.05)
    raise AssertionError("the run did not finish")


def test_pausing_the_built_in_job_writes_it_into_jobs_toml(tmp_path, lms) -> None:
    s = _settings(tmp_path)
    app = create_app(s)
    path = Path(s.jobs.config_path)
    assert USAGE_JOB_ID not in path.read_text()
    with TestClient(app) as client:
        h = _h(client, "admin")
        r = client.post(f"/admin/jobs/{USAGE_JOB_ID}/enabled", headers=h, json={"enabled": False})
        assert r.status_code == 200 and r.json() == {"job_id": USAGE_JOB_ID, "enabled": False, "next_run": None}
        written = {j["id"]: j for j in tomllib.loads(path.read_text())["jobs"]}
        assert written[USAGE_JOB_ID]["schedules"][0]["enabled"] is False and written[USAGE_JOB_ID]["steps"][0]["callable"] == "liberty.licensing.usage:send_usage_report"
        assert len(written) == len(tomllib.loads(_JOBS_TOML)["jobs"]) + 1                              # the other jobs untouched
        # a reload reads the file's version: still paused, still listed once
        assert client.post("/admin/jobs/reload", headers=h).status_code == 200
        listed = [j for j in client.get("/admin/jobs", headers=h).json()["jobs"] if j["id"] == USAGE_JOB_ID]
        assert len(listed) == 1 and listed[0]["scheduled"] is False
        assert client.post(f"/admin/jobs/{USAGE_JOB_ID}/enabled", headers=h, json={"enabled": True}).json()["enabled"] is True
        # a job that is neither in the file nor built in is still refused
        assert client.post("/admin/jobs/ghost/enabled", headers=h, json={"enabled": False}).status_code == 404


def test_the_editor_lists_the_built_in_job(tmp_path) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        jobs = client.get("/admin/config/jobs/parsed", headers=_h(client, "admin")).json()["jobs"]
        assert USAGE_JOB_ID in [j["id"] for j in jobs]


def test_saving_the_editor_list_leaves_the_untouched_built_in_job_out_of_the_file(tmp_path) -> None:
    s = _settings(tmp_path)
    app = create_app(s)
    path = Path(s.jobs.config_path)
    with TestClient(app) as client:
        h = _h(client, "admin")
        jobs = client.get("/admin/config/jobs/parsed", headers=h).json()["jobs"]
        assert client.put("/admin/config/jobs/parsed", headers=h, json={"jobs": jobs}).status_code == 200
        assert USAGE_JOB_ID not in path.read_text()                       # the framework's own definition stays the one used
        next(j for j in jobs if j["id"] == USAGE_JOB_ID)["timeout_seconds"] = 300   # changed: the installation's own copy
        assert client.put("/admin/config/jobs/parsed", headers=h, json={"jobs": jobs}).status_code == 200
        written = {j["id"]: j for j in tomllib.loads(path.read_text())["jobs"]}
        assert written[USAGE_JOB_ID]["timeout_seconds"] == 300


# -- what prevents a send ---------------------------------------------------------------


def test_nothing_is_sent_without_a_key_or_an_address(tmp_path, lms) -> None:
    seen, _ = lms
    _settings(tmp_path)
    for kw, reason in (({"key": ""}, "no licence key"), ({"url": ""}, "usage_url is blank"), ({"key": "ENC:abc"}, "no master key")):
        with pytest.raises(usage.UsageReportError, match=reason):
            asyncio.run(usage.send_usage_report(settings=_settings(tmp_path, seed=False, **kw), connectors=None))
    assert seen == []


def test_the_apps_version_of_a_development_checkout(tmp_path) -> None:
    """A server run from the liberty-apps repository has nothing installed and no materialised
    bundle: the version is the repository's own (`<config>/../pyproject.toml`)."""
    from liberty.config_merge import checkout_version

    config = tmp_path / "liberty-apps" / "config"
    config.mkdir(parents=True)
    assert checkout_version(config) is None                                    # no pyproject.toml
    (config.parent / "pyproject.toml").write_text('[project]\nname = "liberty-apps"\nversion = "0.1.11"\n')
    assert checkout_version(config) == "0.1.11"
    (config.parent / "pyproject.toml").write_text('[project]\nname = "something-else"\nversion = "9.9"\n')
    assert checkout_version(config) is None                                    # another project's folder is not the applications
    (config.parent / "pyproject.toml").write_text("not toml [")
    assert checkout_version(config) is None and checkout_version(None) is None


def _file_backend(folder: Path) -> Settings:
    return Settings(auth=AuthSettings(backend="toml", jwt_secret=JWT_SECRET, toml_path=folder / "auth.toml"))


def test_the_fingerprint_survives_a_new_host_name(tmp_path, monkeypatch) -> None:
    """In a container the host name is the container's id: an upgrade must not look like a new installation."""
    s = _file_backend(tmp_path)
    monkeypatch.setattr(usage.socket, "gethostname", lambda: "container-one")
    first = usage.fingerprint(s, None)
    monkeypatch.setattr(usage.socket, "gethostname", lambda: "container-two")
    assert usage.fingerprint(s, None) == first
    assert (tmp_path / usage.IDENTITY_FILE).read_text().strip()


def test_two_installations_have_two_fingerprints(tmp_path) -> None:
    assert usage.fingerprint(_file_backend(tmp_path / "a"), None) != usage.fingerprint(_file_backend(tmp_path / "b"), None)


def test_the_report_trusts_the_servers_own_certificates_or_none_when_told(tmp_path, monkeypatch) -> None:
    # the operating system's store (as pip does): a company authority added to the server is trusted
    import ssl

    import truststore

    settings = _settings(tmp_path, seed=False)
    check = usage.tls_check(settings)
    assert isinstance(check, truststore.SSLContext) and check.verify_mode == ssl.CERT_REQUIRED
    # the last resort, that report only: the certificate is not checked
    settings.license.usage_verify_tls = False
    assert usage.tls_check(settings) is False
    # and the client is built with it
    built: list[dict] = []
    real = httpx.AsyncClient
    monkeypatch.setattr(usage.httpx, "AsyncClient", lambda **kw: built.append(kw) or real(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})), **kw))
    monkeypatch.setattr(usage, "build_reports", lambda *a, **k: _reports())
    asyncio.run(usage.send_usage_report(settings=settings, connectors=None))
    assert built[0]["verify"] is False


async def _reports() -> list[dict]:
    return [{"product": "liberty-next", "version": "7", "environment": "Production", "users": 1}]


def test_several_keys_each_send_the_report(tmp_path, lms) -> None:
    """One key per application sold apart: the licence tool files a report under the key it comes with — each gets it."""
    seen, _ = lms
    s = _settings(tmp_path, key="key.one.a")
    s.license.keys = ["key.two.b", "key.one.a"]                       # a repeat counts once
    assert [j.id for j in builtin_jobs(_settings(tmp_path, key="", seed=False)) if j.id == USAGE_JOB_ID] == []
    s2 = _settings(tmp_path, key="", seed=False)
    s2.license.keys = ["key.two.b"]
    assert [j.id for j in builtin_jobs(s2) if j.id == USAGE_JOB_ID] == [USAGE_JOB_ID]   # a key in `keys` alone is enough
    from liberty.runtime import load_registry

    async def go():
        reg = load_registry(s, None)
        try:
            return await usage.send_usage_report(settings=s, connectors=reg)
        finally:
            await reg.aclose()

    out = asyncio.run(go())
    per_key = {a: len([x for x in seen if x["auth"] == a]) for a in ("Bearer key.one.a", "Bearer key.two.b")}
    assert per_key["Bearer key.one.a"] == per_key["Bearer key.two.b"] == len(seen) // 2 >= 1
    assert "(key 1 of 2)" in out["sent"] and "(key 2 of 2)" in out["sent"]
