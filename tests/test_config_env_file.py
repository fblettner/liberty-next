"""``${NAME}`` in any TOML also resolves from ``NAME_FILE`` — Docker / Swarm / Kubernetes secrets
are mounted as files, not environment variables."""

from __future__ import annotations

from pathlib import Path

from liberty.config import substitute_env


def test_file_backed_secret(tmp_path: Path) -> None:
    f = tmp_path / "master_key"
    f.write_text("s3cret\n")
    assert substitute_env("${LIBERTY_MASTER_KEY}", env={"LIBERTY_MASTER_KEY_FILE": str(f)}) == "s3cret"
    assert substitute_env({"k": ["${LIBERTY_MASTER_KEY}"]}, env={"LIBERTY_MASTER_KEY_FILE": str(f)}) == {"k": ["s3cret"]}


def test_env_var_wins_over_file(tmp_path: Path) -> None:
    f = tmp_path / "k"
    f.write_text("from-file")
    assert substitute_env("${K}", env={"K": "from-env", "K_FILE": str(f)}) == "from-env"


def test_missing_file_falls_back_to_default(tmp_path: Path) -> None:
    assert substitute_env("${K:-dflt}", env={"K_FILE": str(tmp_path / "nope")}) == "dflt"
    assert substitute_env("${K}", env={"K_FILE": str(tmp_path / "nope")}) == ""


# --------------------------------------------------------------------------- #
# The environment alone (a pip / pipx install with no app.toml): the secrets and the accounts
# backend are read from it; a value app.toml sets wins.
# --------------------------------------------------------------------------- #

_ENV = {
    "LIBERTY_JWT_SECRET": "jwt-from-env", "LIBERTY_MASTER_KEY": "key-from-env", "LIBERTY_LICENSE_KEY": "lic-from-env",
    "ANTHROPIC_API_KEY": "ai-from-env", "LIBERTY_AUTH_BACKEND": "db",
}


def test_no_app_toml_runs_on_the_environment(tmp_path: Path) -> None:
    from liberty.config import load_settings
    s = load_settings(tmp_path / "absent.toml", env=_ENV)
    assert (s.auth.jwt_secret, s.crypto.master_key, s.license.key, s.ai.api_key) == ("jwt-from-env", "key-from-env", "lic-from-env", "ai-from-env")
    assert s.auth.backend == "db"


def test_app_toml_wins_and_an_empty_value_falls_back(tmp_path: Path) -> None:
    from liberty.config import load_settings
    p = tmp_path / "app.toml"
    p.write_text('[auth]\nbackend = "toml"\njwt_secret = ""\n[crypto]\nmaster_key = "from-file"\n[license]\nkey = "${NOT_SET}"\n')
    s = load_settings(p, env=_ENV)
    assert s.auth.backend == "toml" and s.crypto.master_key == "from-file"
    assert s.auth.jwt_secret == "jwt-from-env" and s.license.key == "lic-from-env"


def test_a_secret_mounted_as_a_file(tmp_path: Path) -> None:
    from liberty.config import load_settings
    f = tmp_path / "jwt"
    f.write_text("jwt-from-file\n")
    assert load_settings(tmp_path / "absent.toml", env={"LIBERTY_JWT_SECRET_FILE": str(f)}).auth.jwt_secret == "jwt-from-file"
