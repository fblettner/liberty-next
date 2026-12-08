"""The requirements of liberty-next and of some of its extras, one per line, read from pyproject.toml.

The image installs the dependencies BEFORE the code, so their layer is taken from the build cache
while they do not change (the code — and the version line of pyproject.toml — change at every
release). This prints what ``pip install ".[<extras>]"`` would ask for, the project's own references
(``liberty-next[a,b]``) expanded, so ``pip install -c requirements.txt -r <this>`` resolves exactly
as before; the project itself is then installed with ``--no-deps``.

    python deps.py pyproject.toml --base all      # the base dependencies + the `all` extra
    python deps.py pyproject.toml mssql db2       # only those extras' own requirements
"""
from __future__ import annotations

import re
import sys
import tomllib


def requirements(project: dict, extras: list[str], *, base: bool) -> list[str]:
    name = re.sub(r"[-_.]+", "-", project["name"]).lower()
    optional = project.get("optional-dependencies", {})
    out: list[str] = list(project.get("dependencies", [])) if base else []
    seen: set[str] = set()
    todo = list(extras)
    while todo:
        extra = todo.pop(0)
        if extra in seen:
            continue
        if extra not in optional:
            raise SystemExit(f"no extra {extra!r} in pyproject.toml")
        seen.add(extra)
        for req in optional[extra]:
            m = re.fullmatch(r"\s*([A-Za-z0-9_.-]+)\s*\[([^\]]*)\]\s*", req)
            if m and re.sub(r"[-_.]+", "-", m.group(1)).lower() == name:
                todo += [e.strip() for e in m.group(2).split(",") if e.strip()]     # the project's own extras
            else:
                out.append(req)
    return list(dict.fromkeys(out))


def main(argv: list[str]) -> None:
    path, *rest = argv
    base = "--base" in rest
    extras = [a for a in rest if a != "--base"]
    with open(path, "rb") as fh:
        project = tomllib.load(fh)["project"]
    print("\n".join(requirements(project, extras, base=base)))


if __name__ == "__main__":
    main(sys.argv[1:])
