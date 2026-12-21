"""License-key verification — RS256-signed JWTs, checked against an embedded public key.

The open framework is free; *licensed* connectors (e.g. ``nomasx1`` / ``nomajde``, configured
with ``licensed = true``) are unlocked by a license key — an RS256 JWT the vendor signs with the
matching private key (a separate key-gen tool; the public half ships here as ``public.pem``).
This module only *verifies*: a valid signature + a not-past ``exp`` → ``mode = "full"`` and the
claims; anything else → ``mode = "restricted"`` (the licensed connectors are then not loaded).

Ported from nomaubl's ``custom.ubl.license.LicenseVerifier``; same JWT shape and the same key.
No external JWT library — :mod:`cryptography` (already a dep) does the RSA verify.

Claims used: ``customer`` / ``email`` / ``plan`` (informational), ``apps`` (optional list of
the licensed applications this key covers — absent ⇒ every one; this is how a plan sells one
application, another, or all), ``jti`` (the licence id: a renewed key keeps it), ``exp`` (epoch
seconds; absent ⇒ no expiry), ``iat`` (ignored). What a key does not cover is not offered at all:
see :func:`offered`.

An installation may hold SEVERAL keys (``[license] key`` + ``[license] keys``: one per application
sold apart, each with its own end date): :func:`verify_licenses` reads them as one licence — an
application is covered when one valid key covers it, so a key that expires switches off only
what it covers. Each key's own state stays in ``LicenseResult.keys``.
"""
from __future__ import annotations

import base64
import binascii
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey

_log = logging.getLogger(__name__)

_PUBLIC_KEY_PATH = Path(__file__).with_name("public.pem")
_cached_key: RSAPublicKey | None = None

# Connectors that are ALWAYS licensed — operators can't bypass this via the
# Settings checkbox or by hand-editing connectors.toml. The loader gates them
# even when their entry sets ``licensed = false`` on disk (see
# :func:`liberty.connectors.registry.load_connectors`); the admin PUT endpoint
# rewrites ``licensed = true`` for these names on save. Add a name here when a
# new vendor-licensed connector ships.
ALWAYS_LICENSED_CONNECTORS: frozenset[str] = frozenset({"nomasx1", "nomajde", "nomadoc"})


@dataclass(frozen=True, slots=True)
class LicenseResult:
    """Outcome of :func:`verify_license`.

    ``mode`` is ``"full"`` (a valid, unexpired key) or ``"restricted"`` (no key / invalid /
    expired). ``apps`` is the list of connector names the key covers (``None`` ⇒ all licensed
    connectors). ``expires_at`` is epoch seconds (``None`` ⇒ no expiry).
    """

    mode: str = "restricted"
    customer: str | None = None
    email: str | None = None
    plan: str | None = None
    apps: list[str] | None = None
    expires_at: int | None = None
    error: str | None = None
    licence_id: str | None = None
    # several keys read as one (verify_licenses): each key's own result, in the order configured
    keys: tuple[LicenseResult, ...] = ()

    @property
    def valid(self) -> bool:
        return self.mode == "full"

    def covers(self, connector_name: str) -> bool:
        """Whether a ``licensed`` connector named *connector_name* is unlocked by this key
        (valid, and either no ``apps`` claim or this name is in it)."""
        return self.valid and (self.apps is None or connector_name in self.apps)

    def public_dict(self) -> dict[str, Any]:
        """The license status as a wire-safe dict (no key material) — for ``GET /api/license``."""
        d: dict[str, Any] = {"mode": self.mode, "valid": self.valid}
        for k in ("customer", "email", "plan", "error"):
            v = getattr(self, k)
            if v:
                d[k] = v
        if self.apps is not None:
            d["apps"] = self.apps
        if self.expires_at is not None:
            d["expires_at"] = self.expires_at
        if self.licence_id:
            d["licence_id"] = self.licence_id
        if self.keys:
            d["keys"] = [k.public_dict() for k in self.keys]
        return d


def _restricted(error: str) -> LicenseResult:
    return LicenseResult(mode="restricted", error=error)


def _load_public_key(pem: str | bytes | None = None) -> RSAPublicKey:
    """Load the verification key — *pem* if given (for tests), else the embedded ``public.pem`` (cached)."""
    global _cached_key
    if pem is not None:
        data = pem.encode() if isinstance(pem, str) else pem
        key = serialization.load_pem_public_key(data)
        if not isinstance(key, RSAPublicKey):
            raise ValueError("license public key is not RSA")
        return key
    if _cached_key is None:
        key = serialization.load_pem_public_key(_PUBLIC_KEY_PATH.read_bytes())
        if not isinstance(key, RSAPublicKey):
            raise ValueError("embedded license public key is not RSA")
        _cached_key = key
    return _cached_key


def _b64url(seg: str) -> bytes:
    return base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4))


def verify_license(
    key: str | None,
    *,
    public_key_pem: str | bytes | None = None,
    master_key: str = "",
) -> LicenseResult:
    """Verify an RS256 JWT license *key*. Returns a :class:`LicenseResult` — never raises.

    *public_key_pem* overrides the embedded key (testing only). An empty/blank key →
    ``restricted`` (the normal "running the open framework" state).

    *master_key*: when the stored key is ENC:-encrypted (Settings UI save encrypts
    with the install's master key), decrypt it before verification. An empty
    master_key + ENC value → restricted with a clear error."""
    if not key or not key.strip():
        return _restricted("No license key configured")
    if key.startswith("ENC:"):
        if not master_key:
            return _restricted("License key is encrypted but no master_key configured")
        try:
            from liberty.crypto import decrypt
            key = decrypt(key, master_key)
        except Exception as exc:  # noqa: BLE001 — surface decrypt failure as a license error
            return _restricted(f"License key decryption failed: {exc}")
    try:
        parts = key.strip().split(".")
        if len(parts) != 3:
            return _restricted("Invalid license key format")
        header_b, payload_b, sig_b = parts

        header = json.loads(_b64url(header_b))
        if str(header.get("alg", "")).upper() != "RS256":
            return _restricted(f"Unsupported license key algorithm: {header.get('alg')!r}")

        try:
            pub = _load_public_key(public_key_pem)
        except Exception as exc:  # noqa: BLE001 — bad/missing key material
            _log.warning("license: cannot load public key — %s: %s", type(exc).__name__, exc)
            return _restricted("License public key unavailable")

        signed = f"{header_b}.{payload_b}".encode()
        try:
            pub.verify(_b64url(sig_b), signed, padding.PKCS1v15(), hashes.SHA256())
        except InvalidSignature:
            return _restricted("Invalid license key signature")

        payload = json.loads(_b64url(payload_b))
        exp = payload.get("exp")
        exp_i = int(exp) if isinstance(exp, (int, float)) else None
        apps_raw = payload.get("apps")
        apps = [str(a) for a in apps_raw] if isinstance(apps_raw, list) else None
        if exp_i is not None and exp_i < time.time():
            # restricted, but still saying whose key it is and when it ended (what to renew; a renewal replaces it)
            return LicenseResult(
                mode="restricted", error="License key expired", customer=_str_or_none(payload.get("customer")),
                plan=_str_or_none(payload.get("plan")), apps=apps, expires_at=exp_i,
                licence_id=_str_or_none(payload.get("jti")),
            )
        return LicenseResult(
            mode="full",
            customer=_str_or_none(payload.get("customer")),
            email=_str_or_none(payload.get("email")),
            plan=_str_or_none(payload.get("plan")),
            apps=apps,
            expires_at=exp_i,
            licence_id=_str_or_none(payload.get("jti")),
        )
    except (binascii.Error, ValueError, json.JSONDecodeError) as exc:
        return _restricted(f"Malformed license key: {exc}")
    except Exception as exc:  # noqa: BLE001 — never let a license problem crash startup
        _log.warning("license: verification error — %s: %s", type(exc).__name__, exc)
        return _restricted(f"License verification error: {exc}")


def verify_licenses(
    keys: list[str] | tuple[str, ...],
    *,
    public_key_pem: str | bytes | None = None,
    master_key: str = "",
) -> LicenseResult:
    """Verify every key of the installation and read them as ONE licence. Never raises.

    - no key → restricted, as :func:`verify_license` says;
    - one key → that key's result (as before several keys existed), its ``keys`` = itself;
    - several → ``full`` when at least one is valid: ``apps`` = every application a valid key names (``None`` when a
      valid key names none — it covers every one), ``customer`` / ``email`` / ``licence_id`` the first valid key's,
      ``plan`` the valid keys' plans, ``expires_at`` the soonest end among the valid keys (what to renew first).
      None valid → restricted with the first key's reason. Each key's own result is in ``keys``."""
    given = [str(k).strip() for k in keys or () if str(k or "").strip()]
    seen: set[str] = set()
    unique = [k for k in given if not (k in seen or seen.add(k))]
    results = tuple(verify_license(k, public_key_pem=public_key_pem, master_key=master_key) for k in unique)
    if not results:
        return verify_license("", public_key_pem=public_key_pem, master_key=master_key)
    if len(results) == 1:
        return _with_keys(results[0], results)
    valid = [r for r in results if r.valid]
    if not valid:
        return LicenseResult(mode="restricted", error=results[0].error, keys=results)
    apps: list[str] | None = []
    for r in valid:
        if r.apps is None:
            apps = None
            break
        apps += [a for a in r.apps if a not in apps]
    ends = [r.expires_at for r in valid if r.expires_at is not None]
    plans = [r.plan for r in valid if r.plan]
    first = valid[0]
    return LicenseResult(
        mode="full", customer=first.customer, email=first.email,
        plan=", ".join(dict.fromkeys(plans)) or None, apps=apps,
        expires_at=min(ends) if ends else None, licence_id=first.licence_id, keys=results,
    )


def _with_keys(result: LicenseResult, keys: tuple[LicenseResult, ...]) -> LicenseResult:
    from dataclasses import replace

    return replace(result, keys=keys)


def latest_per_licence(keys: list[str], *, master_key: str = "", public_key_pem: str | bytes | None = None) -> list[str]:
    """*keys* (as stored: plain or ``ENC:``) with, for two keys of the same licence (the same ``jti``: a renewal added
    beside the key it renews), only the one that ends last — in the place of the first. Blanks and repeats left out;
    a key that does not read keeps its place (its state says why)."""
    out: list[str] = []
    where: dict[str, int] = {}
    ends: dict[str, float] = {}
    for key in keys:
        key = str(key or "").strip()
        if not key or key in out:
            continue
        r = verify_license(key, master_key=master_key, public_key_pem=public_key_pem)
        lid = r.licence_id
        if not lid:
            out.append(key)
            continue
        end = float(r.expires_at) if r.expires_at is not None else float("inf")
        if lid in where:
            if end > ends[lid]:
                out[where[lid]] = key
                ends[lid] = end
            continue
        where[lid], ends[lid] = len(out), end
        out.append(key)
    return out


def settings_license(settings: Any) -> LicenseResult:
    """The licence in force for *settings* (``[license] key`` and ``[license] keys``, ``ENC:`` ones decrypted with
    ``[crypto] master_key``) — what the server, the CLIs and a save of the settings all verify."""
    return verify_licenses(settings.license.all_keys(), master_key=settings.crypto.master_key)


def covers_application(license: LicenseResult | None, application: str, licensed_with: Any = ()) -> bool:
    """Whether *license* unlocks the licensed *application*: the key names it, or one of the applications it is
    sold with (its connector's ``licensed_with``, e.g. NomaExch with NomaJDE). An always-licensed application
    (:data:`ALWAYS_LICENSED_CONNECTORS`) is unlocked by its own name only — a configuration cannot include it in
    another one's licence."""
    if license is None or not license.valid:
        return False
    if license.covers(application):
        return True
    if application in ALWAYS_LICENSED_CONNECTORS:
        return False
    return any(license.covers(str(a)) for a in licensed_with or () if str(a) and str(a) != application)


def offered(connectors: Any, application: str | None) -> bool:
    """Whether *application* is offered on this installation — false only for a LICENSED application the key does
    not cover. *connectors*: the :class:`~liberty.connectors.ConnectorRegistry` (its ``unlicensed`` names, set when
    it is loaded). What asks: the menus, the applications' pages and functions, the jobs, the Explorer models, the
    predefined roles. Such an application's connector may still be loaded, for another application that reads its
    data (``applications`` on the connector) — which is why being loaded is not the question."""
    return not application or application not in (getattr(connectors, "unlicensed", None) or ())


def application_of(ref: str | None) -> str:
    """The application a plugin reference belongs to: the first part of ``app.module:function`` (or ``app:page``)."""
    return str(ref or "").split(":", 1)[0].split(".", 1)[0].strip()


def _str_or_none(v: Any) -> str | None:
    return str(v) if v not in (None, "") else None


__all__ = [
    "ALWAYS_LICENSED_CONNECTORS", "LicenseResult", "application_of", "covers_application", "offered",
    "latest_per_licence", "settings_license", "verify_license", "verify_licenses",
]
