"""The licence usage report — what a licensed installation tells the licence management tool
(nomalms) once a day: which environment it is, its version and how many enabled accounts it
has. Nothing else: no figure of the applications, no name, no data.

The same report NomaUBL sends (``custom.ubl.license.UsageReport``), to the same address, in the
same shape — which is built into NomaUBL and must not change: ``POST <url>`` with the licence
key as bearer and ``{environment, fingerprint, version, users, full, months}``, plus ``product``
(an optional field the tool files the installation by). Liberty is two products there, so two
reports go, the same but for those two fields: ``liberty-next`` with the framework's version,
always, and ``liberty-apps`` when applications are installed: the oldest version among them (each one is upgraded as
its own package), with ``applications`` = each one's version (an optional field: the tool ignores what it does not
know, and NomaUBL's report, built into NomaUBL, sends none).
Liberty has no monthly figures, so ``months`` is empty and ``full`` is true.

It runs as the nomaflow job ``liberty-usage-report`` (:mod:`liberty.jobs.builtin`), visible and
pausable like any job, on purpose: the customer can see what is sent, when, and what the tool
answered. Without a licence key or with ``[license] usage_url`` blank, nothing is sent.
"""

from __future__ import annotations

import hashlib
import logging
import socket
import ssl
import uuid
from pathlib import Path
from typing import Any

import httpx

from liberty.config import Settings
from liberty.config_merge import apps_version

_log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 20.0
# The licence tool's product names — exact: it files each report under the product of that name.
FRAMEWORK_PRODUCT = "liberty-next"
APPS_PRODUCT = "liberty-apps"


class UsageReportError(RuntimeError):
    """The report could not be sent — the job run shows the reason."""


def licence_keys(settings: Settings) -> list[str]:
    """Every licence key as issued (``[license] key`` then ``[license] keys``, decrypted when stored ``ENC:``): the
    licence tool files a report under the key it is sent with, so each key the installation holds gets it — an
    expired one too (the tool accepts it: a customer who did not renew keeps reporting). [] when there is none."""
    out: list[str] = []
    for key in settings.license.all_keys():
        if key.startswith("ENC:"):
            from liberty.crypto import decrypt

            if not settings.crypto.master_key:
                raise UsageReportError("the licence key is encrypted but no master key is configured, nothing sent")
            try:
                key = decrypt(key, settings.crypto.master_key).strip()
            except Exception as exc:  # noqa: BLE001
                raise UsageReportError(f"the licence key could not be decrypted, nothing sent ({exc})") from exc
        if key and key not in out:
            out.append(key)
    return out


def tls_check(settings: Settings) -> ssl.SSLContext | bool:
    """How the report checks the address's certificate: against the operating system's store (what
    pip does — a company authority added to the server is trusted, the public ones too), or not at
    all when ``[license] usage_verify_tls`` is off; httpx's own list when truststore is missing."""
    if not settings.license.usage_verify_tls:
        return False
    try:
        import truststore
    except ImportError:  # pragma: no cover - a dependency of liberty-next
        return True
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


IDENTITY_FILE = ".installation"


def installation_identity(folder: Path) -> str:
    """This installation's own identity: a random value written once next to the accounts file,
    read from then on — "" when the folder cannot be written (the caller falls back)."""
    path = folder / IDENTITY_FILE
    try:
        kept = path.read_text(encoding="utf-8").strip()
        if kept:
            return kept
    except OSError:
        pass
    made = uuid.uuid4().hex
    try:
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(made + "\n", encoding="utf-8")
    except OSError as exc:
        _log.warning("usage report: the installation's identity could not be kept in %s (%s)", path, exc)
        return ""
    return made


def fingerprint(settings: Settings, connectors: Any) -> str:
    """Tells one installation from another without naming it: a short hash of where its accounts
    live — the auth pool's address (two servers on one database are one installation), or, for
    the file backend, an identity kept next to the file. Never the host name alone: in a
    container it is the container's id, new at each upgrade, and the licence tool then saw a
    new installation each time."""
    auth = settings.auth
    if auth.backend == "db":
        from sqlalchemy.engine import make_url

        cfg = connectors.pools._config(auth.pool)
        url = make_url(cfg.url)
        where = f"{url.host or ''}:{url.port or ''}/{url.database or ''}"
    else:
        path = auth.toml_path.resolve()
        where = installation_identity(path.parent) or f"{socket.gethostname()}|{path}"
    return hashlib.sha256(where.lower().encode("utf-8")).hexdigest()[:16]


async def enabled_users(settings: Settings, connectors: Any) -> int | None:
    """The enabled accounts, or None when the store cannot be read (the report goes without)."""
    from liberty.auth.authstore import build_auth_backend

    try:
        backend = build_auth_backend(settings, connectors.pools)
        return sum(1 for u in await backend.list_users() if u.is_active)
    except Exception as exc:  # noqa: BLE001
        _log.warning("usage report: the accounts could not be counted (%s)", exc)
        return None


def application_versions(settings: Settings) -> dict[str, str]:
    """``{app: version}`` of the applications installed here (each upgraded as its own package), those whose version is
    known; empty when none is, or when they cannot be read (the report goes anyway, with the delivery's version)."""
    try:
        from liberty.app_package import Places, installed_applications, installed_version

        places = Places.of(settings)
        found = {a: installed_version(places, a) for a in sorted(installed_applications(places))}
    except Exception as exc:  # noqa: BLE001 — the report never fails for this
        _log.warning("usage report: the applications' versions could not be read (%s)", exc)
        return {}
    return {a: v for a, v in found.items() if v}


async def build_reports(settings: Settings, connectors: Any) -> list[dict[str, Any]]:
    """What is sent: one report per product of the installation, the same but for ``product``
    and ``version`` — the framework always, the applications when they are installed. The names
    are the licence tool's exact product names (a plain "liberty" would match neither)."""
    from liberty import __version__

    products = [(FRAMEWORK_PRODUCT, __version__)]
    installed = apps_version(settings.connectors.config_path.parent)
    apps = application_versions(settings)
    if apps:
        # each application is upgraded as its own package: the oldest one says whether an upgrade is waiting
        from liberty.app_manifest import version_tuple

        products.append((APPS_PRODUCT, min(apps.values(), key=version_tuple)))
    elif installed:
        products.append((APPS_PRODUCT, installed))
    environment = (settings.app.environment or "").strip()
    print_ = fingerprint(settings, connectors)
    users = await enabled_users(settings, connectors)
    reports: list[dict[str, Any]] = []
    for product, version in products:
        report: dict[str, Any] = {"product": product, "environment": environment, "fingerprint": print_, "version": version}
        if users is not None:
            report["users"] = users
        if product == APPS_PRODUCT and apps:
            report["applications"] = apps   # {app: version}: an optional field, ignored by a tool that does not know it
        report["full"] = True       # no monthly figures: this is the whole report
        report["months"] = []
        reports.append(report)
    return reports


async def send_usage_report(*, settings: Settings, connectors: Any, **_: object) -> dict[str, Any]:
    """Send the reports; the job run's result says what was sent and what the tool answered.
    Anything that prevents a send is raised, so the run fails with the reason."""
    url = (settings.license.usage_url or "").strip()
    if not url:
        raise UsageReportError("no address configured ([license] usage_url is blank), nothing sent")
    keys = licence_keys(settings)
    if not keys:
        raise UsageReportError("no licence key, nothing sent")
    reports = await build_reports(settings, connectors)
    sent: list[str] = []
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, verify=tls_check(settings)) as client:
        for n, key in enumerate(keys, 1):
            which = f" (key {n} of {len(keys)})" if len(keys) > 1 else ""
            for report in reports:
                try:
                    res = await client.post(url, json=report, headers={"Authorization": f"Bearer {key}"})
                except httpx.HTTPError as exc:
                    raise UsageReportError(f"{report['product']}{which}: {type(exc).__name__} from {url}: {exc}") from exc
                answer = res.text.strip()
                if not res.is_success:
                    raise UsageReportError(f"{report['product']}{which}: HTTP {res.status_code} from {url}"
                                           + (f" : {answer[:300]}" if answer else ""))
                sent.append(f"{report['product']} {report['version']}{which} -> HTTP {res.status_code}")
    first = reports[0]
    summary = (
        f"environment {first['environment'] or '(unnamed)'}"
        + (f", {first['users']} enabled account(s)" if "users" in first else "")
        + " — " + "; ".join(sent)
    )
    _log.info("usage report sent to %s: %s", url, summary)
    return {"sent": summary, "to": url, "reports": reports}
