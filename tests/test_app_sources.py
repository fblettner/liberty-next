"""liberty.app_sources: packages found in a GitHub repository (its own token, or the licence keys through the licence
tool) and taken into the library — GitHub and the licence tool stood in by an httpx mock transport."""
from __future__ import annotations

import asyncio
import gzip
import io
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from liberty import app_sources
from liberty.app_package import library_dir, package_info
from liberty.app_sources import SourceError, access, fetch, listing
from liberty.config import LicenseSettings, PackageSource
from tests.test_app_package_web import web as _web_fixture


def _zip(members: dict[str, str], top: str = "") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for n, data in members.items():
            zf.writestr(f"{top}{n}", data)
    return buf.getvalue()


PACKAGE = _zip({"demo/manifest.toml": 'id = "demo"\nlabel = "Demo"\nversion = "1.2.0"\n', "demo/load.py": "x = 1\n"})
ARCHIVE = _zip({"ws/shop/manifest.toml": 'id = "shop"\nlabel = "Shop"\nversion = "0.3.0"\n',
                "ws/shop/orders.py": "y = 2\n", "ws/shop/config/screens.toml": "",
                "ws/other.txt": "not an application"}, top="owner-ws-abc123/")


@pytest.fixture
def github(monkeypatch):
    """GitHub's API and the licence tool: what each call answers, and what was asked (with which token)."""
    seen: list[tuple[str, str | None]] = []
    state = {"lms_status": 200}

    def handler(request: httpx.Request) -> httpx.Response:
        url, auth = str(request.url), request.headers.get("authorization")
        seen.append((url, auth))
        if url.endswith("/api/git-credential"):
            if state["lms_status"] != 200:
                return httpx.Response(state["lms_status"], json={"detail": "The licence has expired"})
            return httpx.Response(200, json={"username": "x-access-token", "password": f"tok-for-{auth[-3:]}",
                                             "repository": "nomana/dist"})
        if url.endswith("/api/server/status"):
            if auth != "Bearer nlms_server":
                return httpx.Response(401, json={"detail": "Unknown server token"})
            return httpx.Response(200, json={"server": "srv", "products": [
                {"name": "liberty-apps", "repo": "nomana/dist", "licence_valid": True},
                {"name": "old", "repo": "nomana/old", "licence_valid": False}]})
        if url.startswith("https://lms.test/github/") and auth not in ("Bearer nlms_server", "Bearer key.one.aaa"):
            return httpx.Response(401, json={"detail": "refused"})
        url = url.replace("https://lms.test/github/", "https://api.github.com/")
        if url.endswith("/repos/nomana/dist") or url.endswith("/repos/owner/ws"):
            return httpx.Response(200, json={"default_branch": "main"})
        if "/git/trees/main" in url and state.get("mangled"):     # compressed bytes said to be JSON (no Content-Encoding)
            return httpx.Response(200, content=gzip.compress(b'{"tree": []}'), headers={"Content-Type": "application/json"})
        if "/git/trees/main" in url:
            tree = [{"path": "apps", "type": "tree"}, {"path": "apps/demo-1.2.0.zip", "type": "blob", "size": len(PACKAGE)},
                    {"path": "apps/demo-1.1.0.zip", "type": "blob", "size": 10}, {"path": "apps/notes.txt", "type": "blob"},
                    {"path": "ws/shop/manifest.toml", "type": "blob"}, {"path": "ws/shop/orders.py", "type": "blob"},
                    {"path": "ws/deep/x/manifest.toml", "type": "blob"}, {"path": "README.md", "type": "blob"}]
            return httpx.Response(200, json={"tree": tree, "truncated": False})
        if "/contents/apps/demo-1.2.0.zip" in url:
            return httpx.Response(200, content=PACKAGE)
        if "/contents/ws/shop/manifest.toml" in url:
            return httpx.Response(200, text='id = "shop"\nlabel = "Shop"\nversion = "0.3.0"\n')
        if "/zipball/main" in url:
            return httpx.Response(200, content=ARCHIVE)
        return httpx.Response(404, json={"message": "Not Found"})

    real = httpx.AsyncClient
    monkeypatch.setattr(app_sources.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    app_sources.forget()
    return seen, state


def _settings(*keys: str) -> SimpleNamespace:
    lic = LicenseSettings(key=keys[0] if keys else "", keys=list(keys[1:]), usage_url="https://lms.test/api/usage")
    return SimpleNamespace(license=lic, crypto=SimpleNamespace(master_key=""))


def test_a_github_source_lists_its_packages_and_folders(github) -> None:
    seen, _ = github
    src = PackageSource(name="ours", kind="github", repository="owner/ws", token="t0k")
    got = asyncio.run(listing(src, _settings()))
    assert got.error is None and got.repositories == ["owner/ws"]
    assert [(p.app, p.version, p.kind, p.path) for p in got.packages] == [
        ("demo", "1.2.0", "zip", "apps/demo-1.2.0.zip"), ("demo", "1.1.0", "zip", "apps/demo-1.1.0.zip"),
        ("shop", "0.3.0", "folder", "ws/shop")]
    assert all(auth == "Bearer t0k" for _url, auth in seen)
    # kept: no call the second time; refresh reads it again
    n = len(seen)
    asyncio.run(listing(src, _settings()))
    assert len(seen) == n
    asyncio.run(listing(src, _settings(), refresh=True))
    assert len(seen) > n
    # a path: only what is under it
    only = asyncio.run(listing(PackageSource(name="ws", kind="github", repository="owner/ws", path="ws"), _settings()))
    assert [p.app for p in only.packages] == ["shop"]


def test_a_nomalms_source_reads_with_each_licence_key(github) -> None:
    seen, state = github
    src = PackageSource(name="nomana", kind="nomalms", through="github")
    assert asyncio.run(listing(src, _settings())).note == "no licence key: nothing to read"
    got = asyncio.run(listing(src, _settings("key.one.aaa", "key.two.bbb")))
    assert got.error is None and got.repositories == ["nomana/dist"]                 # one repository, asked with each key
    assert [p.path for p in got.packages] == ["apps/demo-1.2.0.zip", "apps/demo-1.1.0.zip"]   # "apps" by default
    asked = [auth for url, auth in seen if url.endswith("/api/git-credential")]
    assert asked == ["Bearer key.one.aaa", "Bearer key.two.bbb"]
    assert all(auth == "Bearer tok-for-aaa" for url, auth in seen if "api.github.com" in url)
    state["lms_status"] = 403
    app_sources.forget()
    refused = asyncio.run(listing(src, _settings("key.one.aaa")))
    assert refused.error and "The licence has expired" in refused.error and refused.packages == []


def test_a_bad_source_says_why() -> None:
    bad = PackageSource(name="x", kind="github", repository="not a repo")
    with pytest.raises(SourceError, match="owner/name"):
        asyncio.run(access(bad, _settings()))


def test_taking_a_package_and_a_folder_into_the_library(github, tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    src = PackageSource(name="ours", kind="github", repository="owner/ws")
    kept = asyncio.run(fetch(src, _settings(), "apps/demo-1.2.0.zip", config))
    assert kept.parent == library_dir(config) and package_info(kept)["version"] == "1.2.0"
    folder = asyncio.run(fetch(src, _settings(), "ws/shop", config))
    info = package_info(folder)
    assert info["app"] == "shop" and info["version"] == "0.3.0" and folder.name == "shop-0.3.0.zip"
    names = zipfile.ZipFile(folder).namelist()
    assert sorted(n for n in names if not n.endswith("/")) == ["shop/config/screens.toml", "shop/manifest.toml", "shop/orders.py"]
    with pytest.raises(SourceError, match="not offered"):
        asyncio.run(fetch(src, _settings(), "apps/nothing-1.0.zip", config))


web = _web_fixture    # an installation with the demo application, its admin routes


def test_the_routes(github, web) -> None:
    """GET /admin/applications/sources says each package against the installation; POST …/get takes one and checks it."""
    client, s = web
    s.packages = SimpleNamespace(sources=[PackageSource(name="ours", kind="github", repository="owner/ws")])
    s.license, s.crypto = LicenseSettings(), SimpleNamespace(master_key="")
    r = client.get("/admin/applications/sources")
    assert r.status_code == 200, r.text
    (src,) = r.json()["sources"]
    by = {p["path"]: p for p in src["packages"]}
    assert by["ws/shop"]["state"] == "new" and by["ws/shop"]["kept"] is False
    assert by["apps/demo-1.2.0.zip"]["state"] == "newer" and by["apps/demo-1.2.0.zip"]["installed_version"] == "1.0.0"
    got = client.post("/admin/applications/sources/ours/get", json={"path": "ws/shop"})
    assert got.status_code == 200, got.text
    assert got.json()["file"] == "shop-0.3.0.zip" and got.json()["manifest"]["id"] == "shop"
    again = client.get("/admin/applications/sources").json()["sources"][0]
    assert {p["path"]: p["kept"] for p in again["packages"]}["ws/shop"] is True
    assert client.post("/admin/applications/sources/nope/get", json={"path": "x"}).status_code == 404
    assert client.post("/admin/applications/sources/ours/get", json={"path": "apps/x-1.zip"}).status_code == 422
    assert json.dumps(r.json())


def test_a_nomalms_source_through_nomalms_never_reaches_github(github, tmp_path: Path) -> None:
    """A server that cannot reach GitHub: every read goes through the licence tool's /github, with the server's token
    (its own, or the pool nomalms's password where the enrolment put it), else the licence keys."""
    seen, _ = github
    src = PackageSource(name="nomana", kind="nomalms", through="nomalms", token="nlms_server")
    got = asyncio.run(listing(src, _settings()))
    assert got.error is None and got.repositories == ["nomana/dist"]           # the valid product only
    assert [p.path for p in got.packages] == ["apps/demo-1.2.0.zip", "apps/demo-1.1.0.zip"]
    assert not any("api.github.com" in url for url, _a in seen)
    assert all(a == "Bearer nlms_server" for url, a in seen if "lms.test" in url)
    config = tmp_path / "config"
    config.mkdir()
    kept = asyncio.run(fetch(src, _settings(), "apps/demo-1.2.0.zip", config))
    assert package_info(kept)["version"] == "1.2.0" and not any("api.github.com" in url for url, _a in seen)
    # the token where nomahub's enrolment stores it: the pool nomalms
    app_sources.forget()
    pools = SimpleNamespace(_configs={"nomalms": SimpleNamespace(password="nlms_server")})
    from_pool = asyncio.run(listing(PackageSource(name="n", kind="nomalms", through="nomalms"), _settings(),
                                    connectors=SimpleNamespace(pools=pools)))
    assert from_pool.repositories == ["nomana/dist"]
    # no server token: the licence key, its repository said by the source
    app_sources.forget()
    by_key = asyncio.run(listing(PackageSource(name="k", kind="nomalms", through="nomalms", repository="nomana/dist"),
                                 _settings("key.one.aaa")))
    assert by_key.error is None and by_key.repositories == ["nomana/dist"] and by_key.packages
    # a wrong server token: said
    app_sources.forget()
    bad = asyncio.run(listing(PackageSource(name="b", kind="nomalms", through="nomalms", token="nlms_wrong"), _settings()))
    assert bad.error and "refused this server's token" in bad.error
    # an answer that is not JSON (NomaLMS passing GitHub's gzip on without its Content-Encoding): said, never a 500
    app_sources.forget()
    github[1]["mangled"] = True
    mangled = asyncio.run(listing(src, _settings()))
    assert mangled.error and "could not be read" in mangled.error and mangled.packages == []


def test_the_default_source_reads_through_nomalms() -> None:
    from liberty.config import PackagesSettings

    (src,) = PackagesSettings().sources
    assert (src.name, src.kind, src.through) == ("nomana", "nomalms", "nomalms")
