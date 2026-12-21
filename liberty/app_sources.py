"""The package sources: where an installation finds application packages without a command line.

A source (``[packages] sources`` of app.toml — :class:`liberty.config.PackageSource`, edited in Settings → App) is a
GitHub repository. Under its ``path`` it may hold

* packages, ``<app>-<version>.zip`` (what ``liberty-app pack`` and the applications' build make — the distribution
  repository keeps them under ``apps/``), and
* application folders, ``<app>/manifest.toml`` beside its ``config/`` and code (a workspace, as ``liberty-app kit``
  lays it out — a customer's or a partner's applications kept in git).

Two kinds: ``github`` (the repository, read with a token of its own, or none when public) and ``nomalms`` (the
repositories the installation's licence keys give access to: each key is sent to the licence tool's
``POST /api/git-credential``, which answers with a one-hour, read-only token for its product's repository — nothing is
stored). The repository is read through GitHub's REST API (no ``git`` needed on the server).

What is done with what is found is the library's (:mod:`liberty.app_package`): :func:`fetch` puts a package — or a
folder made a package — into ``<config>/../packages``, and the import's check, its rules and its trust take over.
"""
from __future__ import annotations

import io
import re
import shutil
import tempfile
import time
import tomllib
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

import httpx

from liberty.app_manifest import AppManifest

API = "https://api.github.com"
TIMEOUT = 30.0
#: The largest package (or repository archive, for a folder) taken from a source.
MAX_BYTES = 300 * 1024 * 1024
#: How long a source's listing is kept before it is read again (Refresh reads it at once).
LISTING_SECONDS = 300
#: Where the distribution repository keeps its packages (a nomalms source without a path).
NOMALMS_PATH = "apps"

_ZIP = re.compile(r"^(?P<app>[a-z][a-z0-9_]*)-(?P<version>\d[0-9A-Za-z.\-+]*)\.zip$")
_REPO = re.compile(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+$")
_cache: dict[str, tuple[float, dict[str, Any]]] = {}


class SourceError(RuntimeError):
    """A source could not be read, or a package could not be taken from it — the message says why."""


@dataclass
class Available:
    """A package a source offers: a zip, or an application folder (``kind``)."""

    app: str
    version: str
    kind: str                       # zip | folder
    path: str                       # its path in the repository
    repository: str
    label: str = ""
    size: int = 0


@dataclass
class Listing:
    source: str
    kind: str
    repositories: list[str] = field(default_factory=list)
    packages: list[Available] = field(default_factory=list)
    error: str | None = None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"source": self.source, "kind": self.kind, "repositories": self.repositories, "error": self.error,
                "note": self.note, "packages": [asdict(p) for p in self.packages]}


# ── access: which repositories, with which token ─────────────────────────────────────────────────────────────────────
def _secret(value: str, settings: Any) -> str:
    value = (value or "").strip()
    if value.startswith("ENC:"):
        from liberty.crypto import decrypt

        return decrypt(value, settings.crypto.master_key).strip()
    return value


def lms_base(source: Any, settings: Any) -> str:
    """The licence tool's address: the source's ``url``, else the one ``[license] usage_url`` reports to."""
    if (source.url or "").strip():
        return source.url.strip().rstrip("/")
    parts = urlsplit(settings.license.usage_url or "")
    if not parts.scheme or not parts.netloc:
        raise SourceError("no licence tool address: set the source's address (or [license] usage_url)")
    return f"{parts.scheme}://{parts.netloc}"


def _verify(settings: Any) -> Any:
    from liberty.licensing.usage import tls_check

    return tls_check(settings)


@dataclass
class Access:
    """A repository a source reads: its name, the token, and the API it is read through (GitHub's, or the licence
    tool's ``/github`` for a server that cannot reach GitHub)."""

    repository: str
    token: str
    api: str = API


async def access(source: Any, settings: Any, connectors: Any = None) -> list[Access]:
    """The repositories the source reads. ``github``: its repository and token (none: public). ``nomalms``: one per
    licence key the tool gives a repository for (a key whose product is not distributed that way is passed over) —
    none when the installation holds no key; *through* ``nomalms``: read through the licence tool with the server's
    token (its own, else the pool ``nomalms``'s password from *connectors*), or the licence keys."""
    if source.kind == "github":
        repo = (source.repository or "").strip().removesuffix(".git")
        if not _REPO.match(repo):
            raise SourceError(f"{source.name}: the repository must be owner/name")
        return [Access(repo, _secret(source.token, settings))]
    base = lms_base(source, settings)
    if getattr(source, "through", "github") == "nomalms":
        return await _through_lms(source, settings, connectors, base)
    from liberty.licensing.usage import UsageReportError, licence_keys

    try:
        keys = licence_keys(settings)
    except UsageReportError as exc:
        raise SourceError(str(exc).replace(", nothing sent", "")) from exc
    if not keys:
        return []
    out: dict[str, str] = {}
    refused: list[str] = []
    async with httpx.AsyncClient(timeout=TIMEOUT, verify=_verify(settings)) as client:
        for key in keys:
            data = await _credential(client, base, key, refused)
            if data is None:
                continue
            repo, token = str(data.get("repository") or "").strip(), str(data.get("password") or "").strip()
            if (source.repository or "").strip() and repo.lower() != source.repository.strip().lower():
                continue
            if repo and token:
                out.setdefault(repo, token)
    if not out and refused:
        raise SourceError(f"the licence tool refused: {refused[0]}")
    return [Access(repo, token) for repo, token in out.items()]


async def _credential(client: httpx.AsyncClient, base: str, key: str, refused: list[str]) -> dict[str, Any] | None:
    """What the licence tool's ``/api/git-credential`` answers for *key*: ``{repository, password}``; None when its
    product is not distributed through a repository (404) or it refuses (said in *refused*)."""
    try:
        r = await client.post(f"{base}/api/git-credential", headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as exc:
        raise SourceError(f"the licence tool ({base}) could not be reached: {type(exc).__name__}: {exc}") from exc
    if r.status_code == 404:
        return None
    if not r.is_success:
        refused.append(_detail(r))
        return None
    return r.json() if r.content else {}


def _pool_password(connectors: Any, settings: Any, name: str) -> str:
    """The password of the pool *name* (decrypted), "" when there is none."""
    pools = getattr(connectors, "pools", None)
    cfg = getattr(pools, "_configs", {}).get(name) if pools is not None else None
    try:
        return _secret(str(getattr(cfg, "password", "") or ""), settings) if cfg is not None else ""
    except Exception:  # noqa: BLE001 — an unreadable secret is no token
        return ""


async def _through_lms(source: Any, settings: Any, connectors: Any, base: str) -> list[Access]:
    """Every read through the licence tool (``<base>/github``): with the server's token, the repositories of the
    products its customer holds a valid licence for (``/api/server/status``); else with each licence key, its
    product's repository (said by the source, else asked of ``/api/git-credential``)."""
    api = f"{base}/github"
    token = _secret(source.token, settings) or _pool_password(connectors, settings, "nomalms")
    wanted = (source.repository or "").strip()
    async with httpx.AsyncClient(timeout=TIMEOUT, verify=_verify(settings)) as client:
        if token:
            try:
                r = await client.get(f"{base}/api/server/status", headers={"Authorization": f"Bearer {token}"})
            except httpx.HTTPError as exc:
                raise SourceError(f"the licence tool ({base}) could not be reached: {type(exc).__name__}: {exc}") from exc
            if not r.is_success:
                raise SourceError(f"the licence tool refused this server's token: {_detail(r)}")
            repos = [str(p.get("repo") or "") for p in (r.json() or {}).get("products") or [] if p.get("licence_valid")]
            return [Access(repo, token, api) for repo in dict.fromkeys(repos)
                    if repo and (not wanted or repo.lower() == wanted.lower())]
        from liberty.licensing.usage import UsageReportError, licence_keys

        try:
            keys = licence_keys(settings)
        except UsageReportError as exc:
            raise SourceError(str(exc).replace(", nothing sent", "")) from exc
        out: dict[str, str] = {}
        refused: list[str] = []
        for key in keys:
            repo = wanted
            if not repo:
                data = await _credential(client, base, key, refused)
                repo = str((data or {}).get("repository") or "").strip()
            if repo:
                out.setdefault(repo, key)
    if not out and refused:
        raise SourceError(f"the licence tool refused: {refused[0]}")
    return [Access(repo, key, api) for repo, key in out.items()]


def _detail(r: httpx.Response) -> str:
    try:
        d = r.json()
        msg = d.get("detail") if isinstance(d, dict) else None
    except ValueError:
        msg = None
    return f"HTTP {r.status_code}" + (f" — {msg}" if msg else "")


def _headers(token: str, accept: str = "application/vnd.github+json") -> dict[str, str]:
    h = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "liberty-next"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


async def _get(client: httpx.AsyncClient, url: str, token: str, *, accept: str = "application/vnd.github+json",
               what: str = "") -> httpx.Response:
    try:
        r = await client.get(url, headers=_headers(token, accept), follow_redirects=True)
    except httpx.HTTPError as exc:
        raise SourceError(f"GitHub could not be reached{what}: {type(exc).__name__}: {exc}") from exc
    if r.status_code in (401, 403, 404):
        raise SourceError(f"GitHub refused{what} ({_detail(r)}): the repository, the branch or the token is wrong, or "
                          "the token cannot read it")
    if not r.is_success:
        raise SourceError(f"GitHub answered{what}: {_detail(r)}")
    return r


async def _branch(client: httpx.AsyncClient, repo: str, token: str, branch: str, api: str = API) -> str:
    if branch.strip():
        return branch.strip()
    r = await _get(client, f"{api}/repos/{repo}", token, what=f" for {repo}")
    return str(r.json().get("default_branch") or "main")


def _folder(source: Any) -> str:
    path = (source.path or "").strip().strip("/")
    return path or (NOMALMS_PATH if source.kind == "nomalms" else "")


# ── what a source offers ─────────────────────────────────────────────────────────────────────────────────────────────
async def listing(source: Any, settings: Any, *, refresh: bool = False, connectors: Any = None) -> Listing:
    """The packages *source* offers (read again after :data:`LISTING_SECONDS`, or at once with *refresh*). Never
    raises: a source that cannot be read says why in ``error``."""
    import hashlib

    held = "|".join(settings.license.all_keys()) if source.kind == "nomalms" else source.token
    key = (f"{source.name}|{source.kind}|{source.repository}|{source.branch}|{source.path}|{source.url}|"
           f"{getattr(source, 'through', '')}|"
           + hashlib.sha256((held or "").encode()).hexdigest()[:16])
    hit = _cache.get(key)
    if hit and not refresh and time.monotonic() - hit[0] < LISTING_SECONDS:
        return Listing(**{**hit[1], "packages": [Available(**p) for p in hit[1]["packages"]]})
    out = Listing(source=source.name, kind=source.kind)
    try:
        repos = await access(source, settings, connectors)
        if not repos:
            out.note = "no licence key: nothing to read" if source.kind == "nomalms" else None
        folder = _folder(source)
        async with httpx.AsyncClient(timeout=TIMEOUT, verify=_verify(settings)) as client:
            for a in repos:
                out.repositories.append(a.repository)
                branch = await _branch(client, a.repository, a.token, source.branch, a.api)
                out.packages += await _list_repo(client, a.repository, a.token, branch, folder, a.api)
    except SourceError as exc:
        out.error = str(exc)
    except ValueError as exc:            # an answer that is not the JSON asked for (a proxy that mangled it): said, never a 500
        out.error = f"the source's answer could not be read ({type(exc).__name__}): {str(exc)[:200]}"
    out.packages.sort(key=lambda p: (p.app, _vt(p.version)), reverse=True)
    out.packages.sort(key=lambda p: p.app)
    if out.error is None and out.repositories:
        _cache[key] = (time.monotonic(), out.to_dict())
    return out


async def _list_repo(client: httpx.AsyncClient, repo: str, token: str, branch: str, folder: str,
                     api: str = API) -> list[Available]:
    r = await _get(client, f"{api}/repos/{repo}/git/trees/{branch}?recursive=1", token, what=f" for {repo}@{branch}")
    tree = r.json().get("tree") or []
    prefix = f"{folder}/" if folder else ""
    out: list[Available] = []
    manifests: list[str] = []
    for item in tree:
        p = str(item.get("path") or "")
        if not p.startswith(prefix):
            continue
        if item.get("type") != "blob":
            continue
        name = PurePosixPath(p).name
        m = _ZIP.match(name)
        if m:
            out.append(Available(app=m["app"], version=m["version"], kind="zip", path=p, repository=repo,
                                 size=int(item.get("size") or 0)))
        elif name == "manifest.toml" and "/" in p[len(prefix):]:      # an application folder (named as its manifest says)
            manifests.append(p)
    for p in manifests:
        try:
            raw = await _get(client, f"{api}/repos/{repo}/contents/{p}?ref={branch}", token,
                             accept="application/vnd.github.raw", what=f" for {p}")
            manifest = AppManifest.model_validate(tomllib.loads(raw.text))
        except Exception:  # noqa: BLE001 — a folder whose manifest cannot be read is not offered; the others are
            continue
        if manifest.id != PurePosixPath(p).parent.name:
            continue
        out.append(Available(app=manifest.id, version=manifest.version or "", kind="folder", path=str(PurePosixPath(p).parent),
                             repository=repo, label=manifest.label or ""))
    return out


def _vt(version: str) -> tuple[int, ...]:
    from liberty.app_manifest import version_tuple

    return version_tuple(version)


# ── taking one ───────────────────────────────────────────────────────────────────────────────────────────────────────
async def fetch(source: Any, settings: Any, path: str, config_dir: Path, *, connectors: Any = None) -> Path:
    """Take the package at *path* of *source* (as :func:`listing` gave it) into the library (``<config>/../packages``):
    a zip as it is, a folder made a package. Returns the file in the library. Raises :class:`SourceError`."""
    from liberty.app_package import keep_in_library, package_info, zip_folder

    found = next((p for p in (await listing(source, settings, connectors=connectors)).packages if p.path == path), None)
    if found is None:
        found = next((p for p in (await listing(source, settings, refresh=True, connectors=connectors)).packages
                      if p.path == path), None)
    if found is None:
        raise SourceError(f"{path} is not offered by {source.name}")
    a = next((x for x in await access(source, settings, connectors) if x.repository == found.repository), None)
    if a is None:
        raise SourceError(f"no access to {found.repository} any more")
    token, api = a.token, a.api
    async with httpx.AsyncClient(timeout=max(TIMEOUT, 120.0), verify=_verify(settings)) as client:
        branch = await _branch(client, found.repository, token or "", source.branch, api)
        with tempfile.TemporaryDirectory(prefix="liberty-source-") as tmp:
            work = Path(tmp)
            if found.kind == "zip":
                r = await _get(client, f"{api}/repos/{found.repository}/contents/{found.path}?ref={branch}", token or "",
                               accept="application/vnd.github.raw", what=f" for {found.path}")
                if len(r.content) > MAX_BYTES:
                    raise SourceError(f"{found.path} is larger than {MAX_BYTES // (1024 * 1024)} MB")
                got = work / PurePosixPath(found.path).name
                got.write_bytes(r.content)
            else:
                r = await _get(client, f"{api}/repos/{found.repository}/zipball/{branch}", token or "",
                               accept="application/vnd.github+json", what=f" for {found.repository}")
                if len(r.content) > MAX_BYTES:
                    raise SourceError(f"{found.repository} is larger than {MAX_BYTES // (1024 * 1024)} MB")
                folder = _extract_folder(r.content, found.path, work / "unpacked") / found.app
                got = zip_folder(folder, work / f"{found.app}-{found.version or 'source'}.zip")
            if package_info(got) is None:
                raise SourceError(f"{found.path} is not a package (no manifest naming {found.app})")
            return keep_in_library(got, config_dir)


def _extract_folder(archive: bytes, path: str, dest: Path) -> Path:
    """The folder *path* of a repository archive (GitHub's zipball: everything under one top folder) written under
    ``dest/<its name>``. Links and anything outside that folder are left out."""
    want = PurePosixPath(path)
    out = dest / want.name
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        for info in zf.infolist():
            parts = PurePosixPath(info.filename).parts
            if len(parts) < 2:
                continue
            rel = PurePosixPath(*parts[1:])                         # under the archive's top folder
            try:
                inside = rel.relative_to(want)
            except ValueError:
                continue
            if info.is_dir() or not inside.parts or ".." in inside.parts or (info.external_attr >> 16) & 0o170000 == 0o120000:
                continue
            target = out.joinpath(*inside.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, target.open("wb") as fh:
                shutil.copyfileobj(src, fh)
    if not (out / "manifest.toml").is_file():
        raise SourceError(f"{path} has no manifest.toml in the repository")
    return dest


def forget() -> None:
    """Drop every listing kept (a source's settings changed)."""
    _cache.clear()
