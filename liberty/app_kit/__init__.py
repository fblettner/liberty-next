"""The kit of an applications workspace: what Claude needs to build and evolve Liberty Next applications as packages
outside Nomana's repositories — a customer's own applications, a partner's — written by ``liberty-app kit``.

``CLAUDE.md`` (the workspace: a package folder per application, the installation, the loop export → edit → check →
import → pack) and the skills ``build-app`` (a new application from a need) and ``evolve-app`` (change an existing
one), the generic editions of the ones liberty-next keeps in its own ``.claude/skills`` for Nomana's applications:
a change to one is made to the other when it is not about Nomana's repositories."""
from __future__ import annotations

import shutil
from pathlib import Path

KIT_DIR: Path = Path(__file__).parent
#: The kit's files, as written into a workspace (its path there → its source here).
FILES: dict[str, str] = {
    "CLAUDE.md": "CLAUDE.md",
    ".claude/skills/build-app/SKILL.md": "skills/build-app/SKILL.md",
    ".claude/skills/build-app/references/shapes.md": "skills/build-app/references/shapes.md",
    ".claude/skills/evolve-app/SKILL.md": "skills/evolve-app/SKILL.md",
}


def write_kit(dest: Path | str, *, force: bool = False) -> tuple[list[str], list[str]]:
    """Write the kit into the workspace *dest*. A file there that differs is kept unless *force* (the workspace's own
    CLAUDE.md may say more). Returns ``(written, kept)``."""
    dest = Path(dest)
    written: list[str] = []
    kept: list[str] = []
    for rel, src in FILES.items():
        target, source = dest / rel, KIT_DIR / src
        if target.is_file() and target.read_bytes() == source.read_bytes():
            continue
        if target.exists() and not force:
            kept.append(rel)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        written.append(rel)
    return written, kept


# ── a workspace to build an application in (VS Code, Claude Code): the kit, a README, the application ──────────────────
#: A new application's starting point (``starter/``): a table the framework creates, a screen on it, a menu with a
#: page and that screen, a Python function the page calls, a role — a small working application to grow, its names
#: ``__app__`` / ``__APP__`` / ``__Label__`` replaced.
STARTER_DIR: Path = KIT_DIR / "starter"
#: The starter's files that are text to fill in (the others are copied as they are).
_TEXT = {".toml", ".py", ".tsx", ".ts", ".md", ".json"}

README = """# {label} — a Liberty Next application

This folder is a workspace: `{app}/` is the application as a package (its manifest, `config/` with its own
configuration, its Python, `pages/` with its pages), `CLAUDE.md` and `.claude/skills/` are what Claude Code needs to
build it with you. Open the folder in VS Code (with Claude Code) and say what the application must do.

## What to install on this machine

    python3 -m venv .venv && .venv/bin/pip install liberty-next    # the `liberty-app` command (check, build, pack)
    node --version                                                  # Node.js, to build the pages (npx esbuild)

## The loop

    liberty-app check {app}            # every file loaded as the server loads it; fix every PROBLEM
    liberty-app build {app} --check    # the pages: pages/*.tsx → pages/*.js
    liberty-app pack {app} -o {app}-<version>.zip

Then, on a Liberty Next installation (a development one first): Liberty Next → Applications → **Import an
application** with that zip — it checks it, says what it changes, asks to trust its code. Set the pool `{app}`
(Liberty Next → Administer → Pools: its database): the import creates its table when the pool is set; set after, create
it from its table's Structure (Apply to the database) or with `liberty-admin migrate`. Or push this folder to a GitHub
repository and name it in Settings → App → Package sources: Liberty Next → Applications offers each version you push
(raise `version` in `{app}/manifest.toml`).

With an installation on this machine, `liberty-app import {app} --force` puts it there directly
(`LIBERTY_APP_CONFIG` / `LIBERTY_APPS_DIR` say which one).
"""

GITIGNORE = """__pycache__/
*.pyc
.venv/
node_modules/
*.zip
"""


def write_starter(dest: Path | str, app: str, *, label: str = "", liberty: str = "") -> Path:
    """The starter application written as ``dest/<app>`` (refused when it exists). Returns that folder."""
    root = Path(dest) / app
    if root.exists():
        raise FileExistsError(f"{root} exists already")
    words = {"__app__": app, "__APP__": app.upper(), "__Label__": label or app, "__liberty__": liberty}
    for src in sorted(p for p in STARTER_DIR.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        target = root / src.relative_to(STARTER_DIR)
        target.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix in _TEXT:
            text = src.read_text(encoding="utf-8")
            for k, v in words.items():
                text = text.replace(k, v)
            if src.name == "manifest.toml" and not liberty:
                text = "\n".join(line for line in text.splitlines() if not line.startswith("liberty = ")) + "\n"
            target.write_text(text, encoding="utf-8")
        else:
            shutil.copyfile(src, target)
    return root


def write_workspace(dest: Path | str, app: str, *, label: str = "", folder: Path | str | None = None,
                    liberty: str = "") -> Path:
    """A workspace in *dest* for *app*: the kit (``CLAUDE.md``, ``.claude/skills``), a README, a ``.gitignore``, and the
    application — *folder* (a package folder, an exported application) copied, else the starter — with the page
    contract's types in its ``pages/sdk.d.ts``. Returns the application's folder."""
    from liberty.app_sdk import SDK_DTS

    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_kit(dest)
    if folder is not None:
        root = dest / app
        if root.exists():
            raise FileExistsError(f"{root} exists already")
        shutil.copytree(folder, root, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
    else:
        root = write_starter(dest, app, label=label, liberty=liberty)
    (root / "pages").mkdir(exist_ok=True)
    shutil.copyfile(SDK_DTS, root / "pages" / "sdk.d.ts")
    for name, text in (("README.md", README.format(app=app, label=label or app)), (".gitignore", GITIGNORE)):
        if not (dest / name).exists():
            (dest / name).write_text(text, encoding="utf-8")
    return root
