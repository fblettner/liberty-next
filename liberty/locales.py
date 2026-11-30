"""Languages as something an installation holds — not a list in the code.

The interface ships in the languages of its own locale files (the frontend's ``locales/<code>.ts``). An installation
adds to them with TOML files, one per language, shaped like the interface's own texts (the same nested keys):

* ``<config>/locales/<code>.toml`` — the installation's own words: a language the product does not ship (``es.toml``:
  what it holds is in Spanish, what it leaves out falls back to English), or a few texts of a shipped language said
  the installation's way (``fr.toml`` with only those keys);
* ``plugins/<app>/locales/<code>.toml`` — an application's own texts, served under ``apps.<app>`` (its pages and its
  functions read them there).

``GET /api/locales`` (public: the sign-in page is in the reader's language too) gives every language found and its
texts; the browser lays them over the ones it was built with. A file that does not parse is left out and logged —
never a reason for the interface not to start. Config records carry their own texts (``l.<code>`` on a screen, a
menu entry, a dictionary item): those are not here.
"""
from __future__ import annotations

import logging
import re
import tomllib
from pathlib import Path
from typing import Any

_log = logging.getLogger(__name__)
#: a language code as a file may be named: ``es``, ``pt-BR``
CODE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")
#: where a file may say what its language is called, in that language (``[_language] name = "Español"``)
META = "_language"


def read_dir(path: Path | None) -> dict[str, dict[str, Any]]:
    """Every ``<code>.toml`` of *path*, by language code — a missing folder is none; a file that is not named by a
    language code or does not parse is left out (logged)."""
    out: dict[str, dict[str, Any]] = {}
    if path is None or not path.is_dir():
        return out
    for file in sorted(path.glob("*.toml")):
        code = file.stem
        if not CODE.match(code):
            _log.warning("locale file %s: %r is not a language code (es, pt-BR…)", file, code)
            continue
        try:
            out[code] = tomllib.loads(file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
            _log.warning("locale file %s left out: %s", file, exc)
    return out


def laid_over(base: dict[str, Any], top: dict[str, Any]) -> dict[str, Any]:
    """*top* laid over *base*, table by table: a text of *top* replaces the one of *base*, the others stay."""
    out = dict(base)
    for key, value in top.items():
        out[key] = laid_over(out[key], value) if isinstance(value, dict) and isinstance(out.get(key), dict) else value
    return out


def installed(config_dir: Path | None, plugins_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    """The texts an installation holds, by language: each application's (under ``apps.<app>``), then the
    installation's own laid over them — so an installation may also reword an application's text."""
    out: dict[str, dict[str, Any]] = {}
    if plugins_dir is not None and plugins_dir.is_dir():
        for app in sorted(p for p in plugins_dir.iterdir() if p.is_dir() and (p / "locales").is_dir()):
            for code, texts in read_dir(app / "locales").items():
                out[code] = laid_over(out.get(code, {}), {"apps": {app.name: texts}})
    for code, texts in read_dir(config_dir).items():
        out[code] = laid_over(out.get(code, {}), texts)
    return out


def languages(bundles: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    """The languages found, each with the name its file gives it (``""`` when it gives none: the browser names it)."""
    return [{"code": code, "name": str((texts.get(META) or {}).get("name") or "") if isinstance(texts.get(META), dict) else ""}
            for code, texts in sorted(bundles.items())]
