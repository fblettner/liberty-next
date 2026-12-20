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
