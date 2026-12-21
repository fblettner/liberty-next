"""The installation itself, as an application's function may change it: ``instance`` — handed to a plugin function
that declares the parameter (:mod:`liberty.plugins.invoke`), like ``connectors`` or ``settings``.

Two things an application may need to set and that only the Settings pages could: the licence key and a pool's
secret (the password of a database, the token of an HTTP server). Neither is a second path: each one calls the code
behind the page that sets it —

* :meth:`Instance.set_license_key` → ``PUT /admin/config/app/parsed`` (:func:`liberty.web.admin.app_settings.put_app_parsed`)
  with the ``[license] key`` alone: encrypted with the master key, written to ``app.toml`` (snapshotted), verified,
  the connectors rebuilt under the new licence (:func:`liberty.runtime.rebuild_runtime`). The key is verified offline
  FIRST, and one that does not verify is refused: a working key is never replaced by a bad one;
  :meth:`Instance.add_license_key` the same, the key ADDED beside the others (one per application sold apart; a
  renewal replaces the key it renews);
* :meth:`Instance.set_pool_secret` → :func:`liberty.web.admin.builders.save_pool_tables`, what the Pools editor and the
  environments form write through: the secret encrypted (``ENC:``), the rest of the pool as it stands (its ``${VAR}``
  references kept), the file snapshotted, then the runtime rebuilt.

Who may: a superuser, as on those pages — or the server's own code (a job: nobody is signed in). The permission to
run the function (``plugin:<ref>``) is not enough. After either call the connector registry the function was handed
has been replaced and disposed: read what you need before, return after.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from liberty.auth.principal import Principal, current_principal
from liberty.licensing import LicenseResult, verify_license


class _Holder:
    """What the admin code reads of a request: its application."""

    def __init__(self, app: Any) -> None:
        self.app = app


class Instance:
    def __init__(self, app: Any) -> None:
        self._app = app

    @staticmethod
    def _superuser() -> Principal | None:
        """The caller when somebody is signed in — refused unless a superuser; ``None`` for the server's own code."""
        p = current_principal.get()
        if p is not None and not p.is_superuser:
            raise PermissionError("a superuser is needed to change the licence key or a pool's secret")
        return p

    async def notify(self, *, subject: str, recipients: list[str], body: str | None = None, link: str | None = None,
                     channels: list[str] | tuple[str, ...] = ("portal",), attachments: list[tuple[str, bytes]] | None = None) -> dict[str, Any]:
        """Tell people something, as a notification rule does — *recipients* ``user:<name>`` / ``role:<name>`` /
        ``email:<address>``, *channels* ``portal`` (the bell, live) and / or ``email`` (with *attachments*: ``(name,
        bytes)``). Answers who was reached: ``{portal_users, emails, errors}``. Any caller may: what is sent is the
        function's own business, as a job's notify step."""
        dispatcher = getattr(self._app.state, "notify", None)
        if dispatcher is None:
            raise RuntimeError("notifications are not set up on this server")
        from liberty.notify.dispatcher import Message
        report = await dispatcher.dispatch(Message(subject=subject, body=body, link=link), channels=list(channels), recipients=list(recipients),
                                           attachments=attachments)
        return report.to_dict()

    async def people(self) -> dict[str, Any]:
        """The active users and the roles, for a picker (give access to, signal to): ``{users: [{username, full_name,
        roles, has_email}], roles: [{name, description}]}`` — never an address, a hash or a permission."""
        backend = getattr(self._app.state, "auth_backend", None)
        if backend is None:
            return {"users": [], "roles": []}
        users = [{"username": u.username, "full_name": u.full_name or "", "roles": list(u.roles or []), "has_email": bool(u.email)}
                 for u in await backend.list_users() if u.is_active]
        roles = [{"name": r[0], "description": r[2] or ""} for r in await backend.list_roles()]
        return {"users": sorted(users, key=lambda u: u["username"].lower()), "roles": sorted(roles, key=lambda r: r["name"].lower())}

    def check_may_change(self) -> None:
        """Raise unless the caller may change the licence key or a pool's secret AND the installation can keep a secret
        (a master key encrypts it) — to ask BEFORE doing what cannot be done twice (a one-time code exchanged)."""
        self._superuser()
        if not str(getattr(self._app.state.settings.crypto, "master_key", "") or "").strip():
            raise RuntimeError("this installation has no master key (LIBERTY_MASTER_KEY): a secret cannot be stored encrypted")

    def license(self) -> LicenseResult:
        """The licence in force (no key material)."""
        return getattr(self._app.state, "license", None) or LicenseResult()

    async def set_license_key(self, key: str) -> LicenseResult:
        """Verify *key* offline, then set it as the Settings page does. Returns the licence in force afterwards;
        raises ``ValueError`` (the reason) for a key that does not verify — nothing is written then."""
        caller = self._superuser()
        self.check_may_change()
        key = str(key or "").strip()
        checked = verify_license(key)
        if not checked.valid:
            raise ValueError(checked.error or "the licence key is not valid")
        from liberty.web.admin.app_settings import AppConfigBody, put_app_parsed

        await put_app_parsed(AppConfigBody(license={"key": key}), _Holder(self._app), caller)  # type: ignore[arg-type]
        return self.license()

    async def add_license_key(self, key: str) -> LicenseResult:
        """Verify *key* offline, then ADD it to the installation's keys (``[license] keys``): the keys of the other
        applications stay; a key of the same licence (a renewal) replaces the one it renews — the one that ends last
        is kept. Otherwise as :meth:`set_license_key`."""
        caller = self._superuser()
        self.check_may_change()
        key = str(key or "").strip()
        checked = verify_license(key)
        if not checked.valid:
            raise ValueError(checked.error or "the licence key is not valid")
        from liberty.web.admin.app_settings import AppConfigBody, put_app_parsed

        held = self._app.state.settings.license
        # `key` is left as written (it may be a ${VAR} reference): the new key goes into `keys` — or into `key`, when
        # the installation holds none at all
        body = {"keys": [*held.keys, key]} if held.all_keys() else {"key": key}
        await put_app_parsed(AppConfigBody(license=body), _Holder(self._app), caller)  # type: ignore[arg-type]
        return self.license()

    def pool_has_secret(self, pool: str) -> bool:
        """Whether *pool* holds a password / token (never the value)."""
        from liberty.config import substitute_env

        return bool(str(substitute_env(self._raw_pools().get(pool) or {}).get("password") or "").strip())

    async def set_pool_secret(self, pool: str, password: str, *, url: str | None = None) -> None:
        """Set the password / token of the existing *pool*, as the Pools editor saves it (encrypted), and reload.
        *url*: its address too, when it is to change with it (one save)."""
        self.check_may_change()
        if not str(password or "").strip():
            raise ValueError("a password or token")
        stored = self._raw_pools().get(pool)
        if stored is None:
            raise ValueError(f"there is no pool {pool!r}")
        from liberty.config import substitute_env
        from liberty.runtime import rebuild_runtime
        from liberty.web.admin.builders import save_pool_tables

        # as the editor reads it (references resolved): the save writes back the references still true
        values = dict(substitute_env(dict(stored)))
        values["password"] = str(password).strip()
        if str(url or "").strip():
            values["url"] = str(url).strip()
        save_pool_tables(_Holder(self._app), {pool: values})  # type: ignore[arg-type]
        await rebuild_runtime(self._app)

    def _raw_pools(self) -> dict[str, Any]:
        from liberty.connectors.config import read_raw_pools

        s = self._app.state.settings.connectors
        return {**read_raw_pools(Path(s.config_path)), **read_raw_pools(s.pools_path)}


__all__ = ["Instance"]
