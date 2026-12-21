"""Several licence keys read as one licence (one key per application sold apart): liberty.licensing.verify_licenses,
latest_per_licence, LicenseSettings.all_keys (the settings save and Instance.add_license_key: tests/test_instance.py)."""
from __future__ import annotations

import time

from liberty.config import LicenseSettings
from liberty.licensing import latest_per_licence, verify_license, verify_licenses
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from tests.test_license import _SUITE_TOML, _make_token

DAY = 86400


@pytest.fixture(scope="module")
def keypair():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)


def _key(priv, *, apps=None, jti=None, days=30, customer="Acme"):
    payload = {"customer": customer, "plan": "p", "exp": int(time.time()) + days * DAY}
    if apps is not None:
        payload["apps"] = apps
    if jti:
        payload["jti"] = jti
    return _make_token(priv, payload)


def test_no_key_and_one_key_read_as_before(keypair) -> None:
    priv, pub = keypair
    assert verify_licenses([], public_key_pem=pub).error == "No license key configured"
    assert verify_licenses(["", "  "], public_key_pem=pub).mode == "restricted"
    k = _key(priv, apps=["nomasx1"], jti="L1")
    one, alone = verify_licenses([k], public_key_pem=pub), verify_license(k, public_key_pem=pub)
    assert one.valid and one.apps == alone.apps and one.licence_id == "L1" and one.keys == (alone,)
    assert one.public_dict()["keys"] == [alone.public_dict()]


def test_two_keys_cover_both_applications_and_end_at_the_soonest(keypair) -> None:
    priv, pub = keypair
    a, b = _key(priv, apps=["nomasx1"], jti="A", days=10), _key(priv, apps=["nomajde"], jti="B", days=300)
    lic = verify_licenses([a, b, a], public_key_pem=pub)     # a repeat counts once
    assert lic.valid and lic.apps == ["nomasx1", "nomajde"] and len(lic.keys) == 2
    assert lic.covers("nomasx1") and lic.covers("nomajde") and not lic.covers("nomaubl")
    assert lic.expires_at == lic.keys[0].expires_at          # what to renew first
    # a key that names no application covers every one
    assert verify_licenses([a, _key(priv, jti="C")], public_key_pem=pub).apps is None


def test_an_expired_key_switches_off_only_its_applications(keypair) -> None:
    priv, pub = keypair
    old, live = _key(priv, apps=["nomaubl"], jti="U", days=-1), _key(priv, apps=["nomasx1"], jti="S")
    lic = verify_licenses([old, live], public_key_pem=pub)
    assert lic.valid and lic.covers("nomasx1") and not lic.covers("nomaubl")
    expired = lic.keys[0]
    assert not expired.valid and expired.error == "License key expired"
    assert expired.licence_id == "U" and expired.apps == ["nomaubl"] and expired.customer == "Acme"   # what to renew
    # no valid key at all: restricted, the first key's reason, each key's state kept
    none = verify_licenses([old, "not-a-key"], public_key_pem=pub)
    assert none.mode == "restricted" and none.error == "License key expired" and len(none.keys) == 2


def test_connectors_load_for_every_application_a_key_covers(tmp_path, keypair) -> None:
    from liberty.connectors import load_connectors
    from liberty.licensing import offered

    priv, pub = keypair
    p = tmp_path / "connectors.toml"
    p.write_text(_SUITE_TOML)
    lic = verify_licenses([_key(priv, apps=["admin"], jti="A"), _key(priv, apps=["audit"], jti="B")], public_key_pem=pub)
    reg = load_connectors(p, license=lic)
    assert set(reg.names()) == {"free", "admin", "admin_services", "audit"}
    assert offered(reg, "admin") and offered(reg, "audit")
    # admin's key expired: admin goes, audit stays
    lic = verify_licenses([_key(priv, apps=["admin"], jti="A", days=-1), _key(priv, apps=["audit"], jti="B")], public_key_pem=pub)
    reg = load_connectors(p, license=lic)
    assert set(reg.names()) == {"free", "audit"} and offered(reg, "audit") and not offered(reg, "admin")


def test_one_key_per_licence_the_one_that_ends_last(keypair) -> None:
    priv, pub = keypair
    old, renewed = _key(priv, apps=["nomasx1"], jti="S", days=-5), _key(priv, apps=["nomasx1"], jti="S", days=365)
    other = _key(priv, apps=["nomajde"], jti="J")
    # the renewal added after: it takes the old key's place
    assert latest_per_licence([old, other, renewed], public_key_pem=pub) == [renewed, other]
    # the old key added after the renewal: the renewal stays
    assert latest_per_licence([renewed, other, old], public_key_pem=pub) == [renewed, other]
    # a key that does not read keeps its place; blanks and repeats go
    assert latest_per_licence(["junk", "", other, other], public_key_pem=pub) == ["junk", other]


def test_settings_all_keys() -> None:
    assert LicenseSettings().all_keys() == []
    assert LicenseSettings(key="a", keys=["b", " ", "a", "c"]).all_keys() == ["a", "b", "c"]
    assert LicenseSettings(key="", keys=["b"]).all_keys() == ["b"]
