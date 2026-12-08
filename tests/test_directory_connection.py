"""liberty.connectors.directory.bound_connection — an LDAP connection opened, bound and always closed.

ldap3's ``auto_bind=True`` raises from inside ``Connection(...)`` when the directory cannot be reached: the caller
never holds the connection and its socket stays open (a pool's *Test connection*, the ldap_sync step)."""
from __future__ import annotations

import asyncio
import gc
import warnings

import pytest

pytest.importorskip("ldap3")

from ldap3 import MOCK_SYNC, OFFLINE_SLAPD_2_4, Server  # noqa: E402
from ldap3.core.exceptions import LDAPBindError, LDAPException  # noqa: E402

from liberty.connectors.directory import DirectoryTarget, bound_connection, try_directory  # noqa: E402


def _unclosed_sockets(action) -> list[str]:
    """The ResourceWarnings about sockets left open by *action*, once it is done and collected."""
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always", ResourceWarning)
        action()
        gc.collect()
    return [str(w.message) for w in seen if issubclass(w.category, ResourceWarning) and "socket" in str(w.message)]


def test_a_directory_that_cannot_be_reached_leaves_no_socket_open() -> None:
    def reach() -> None:
        with pytest.raises(LDAPException):
            with bound_connection(Server("ldap://127.0.0.1:9", connect_timeout=1), user=None, password=None):
                pass                                                    # never reached

    assert _unclosed_sockets(reach) == []


def test_testing_a_directory_pool_leaves_no_socket_open() -> None:
    target = DirectoryTarget(host="127.0.0.1", port=9, use_ssl=False, user=None, password=None, base=None)
    out: dict = {}
    assert _unclosed_sockets(lambda: out.update(asyncio.run(try_directory(target, timeout=1)))) == []
    assert out["ok"] is False and out["dialect"] == "ldap"


def _mock() -> Server:
    from ldap3 import Connection

    server = Server("directory", get_info=OFFLINE_SLAPD_2_4)
    seed = Connection(server, user="cn=admin,dc=example", password="secret", client_strategy=MOCK_SYNC)
    seed.strategy.add_entry("cn=admin,dc=example", {"userPassword": "secret", "sn": "admin"})
    return server


def test_bound_then_closed() -> None:
    with bound_connection(_mock(), user="cn=admin,dc=example", password="secret", client_strategy=MOCK_SYNC) as conn:
        assert conn.bound
    assert conn.closed and not conn.bound


def test_wrong_credentials_say_what_auto_bind_said() -> None:
    with pytest.raises(LDAPBindError, match="automatic bind not successful - invalidCredentials"):
        with bound_connection(_mock(), user="cn=admin,dc=example", password="wrong", client_strategy=MOCK_SYNC):
            pass
