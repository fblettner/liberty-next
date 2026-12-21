"""``liberty-app`` — an application as one package, from the command line (:mod:`liberty.app_package`).

    liberty-app new <app> [--label L] [--label-fr L] [--pitch P] [--author A] [--plugins DIR]
    liberty-app export <app> [-o FILE.zip | --folder DIR] [--version V]
    liberty-app check <package>                       # what importing it would do, and whether it works once there
    liberty-app import <package> [--dry-run] [--trust-code] [--allow-older] [--force]
    liberty-app pack <folder> [-o FILE.zip]            # an application's folder (with its config/) → a package
    liberty-app build <folder> [--check]               # its pages: the contract's types copied, .tsx → .js
    liberty-app kit [<workspace>] [--force]            # CLAUDE.md + the skills build-app / evolve-app, for Claude

``export`` / ``check`` / ``import`` work on the installation the settings describe (``LIBERTY_APP_CONFIG``,
``LIBERTY_APPS_DIR``…, or ``--config-app``) — files only, no database is opened. An import writes the configuration
(each file kept in its history first) and the application's folder; the running server takes it on its next
reload (Liberty Next → Reload, or ``POST /admin/reload``), then ``liberty-admin run-install-jobs --app <app>`` creates
what it needs. From the web, Liberty Next → Applications → *Import an application* does all of it in one go.

Exit codes: 0 done, 1 refused / problems found, 2 a usage error.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from liberty.app_package import (
    INFO_FILE,
    PACKAGE_FORMAT,
    PackageError,
    apply_import,
    check_package,
    export_application,
    folder_files,
    foreign_entities,
    new_application_folder,
    open_package,
    package_name,
    plan_import,
    zip_folder,
)


def _settings(args: argparse.Namespace) -> Any:
    from liberty.config import load_settings

    return load_settings(args.config_app) if getattr(args, "config_app", None) else load_settings()


def _plugins_dir(args: argparse.Namespace) -> Path:
    if args.plugins:
        return Path(args.plugins)
    try:
        from liberty.app_manifest import plugins_dir_of
        from liberty.jobs.applications import config_dir

        return plugins_dir_of(config_dir(_settings(args)))
    except Exception:  # noqa: BLE001 — no installation here: the current folder's plugins/
        return Path("plugins")


def _print(obj: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def cmd_new(args: argparse.Namespace) -> int:
    if args.workspace is not None:
        from liberty import __version__
        from liberty.app_kit import write_workspace
        from liberty.app_manifest import version_tuple
        from liberty.app_package import _APP, FRAMEWORK_APPS

        if not _APP.match(args.app or "") or args.app in FRAMEWORK_APPS:
            raise PackageError(f"{args.app!r} cannot be an application's name (lower-case letters, digits and _)")
        running = ".".join(str(n) for n in version_tuple(__version__)) if any(version_tuple(__version__)) else ""
        try:
            root = write_workspace(Path(args.workspace), args.app, label=args.label or "", liberty=running)
        except FileExistsError as exc:
            raise PackageError(str(exc)) from exc
        print(f"{root}: a working application to grow — a table, a screen, a menu with a page, a Python function, a role.\n"
              f"The workspace ({args.workspace}): CLAUDE.md and .claude/skills for Claude Code, README.md for the loop:\n"
              f"  liberty-app check {args.app}   ·   liberty-app build {args.app} --check   ·   liberty-app pack {args.app}")
        return 0
    root = new_application_folder(args.app, _plugins_dir(args), label=args.label or "", label_fr=args.label_fr or "",
                                  pitch=args.pitch or "", author=args.author or "")
    print(f"{root}: manifest.toml, catalog/catalog.toml, __init__.py, pages/ — the application's folder.\n"
          "Next: create its connector, screens and menu in Liberty → New application (or the Studio), then\n"
          f"  liberty-app export {args.app}        # the package to hand over\n"
          "With Claude: `liberty-app kit` in the workspace writes its CLAUDE.md and the skills build-app / evolve-app.")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    settings = _settings(args)
    if args.folder:
        out, as_folder = Path(args.folder), True
    else:
        out, as_folder = Path(args.output or package_name(args.app, args.version)), False
    res = export_application(args.app, settings, out, as_folder=as_folder, version=args.version,
                             who=os.environ.get("USER") or None)
    if args.json:
        _print(res.to_dict(), True)
        return 0
    print(f"{res.path}")
    print(f"  {args.app} {res.version or '(no version)'}: " + ", ".join(f"{f} {n}" for f, n in res.counts.items()))
    if res.actions:
        print(f"  shared actions taken with it: {', '.join(res.actions)}")
    if res.pools:
        print(f"  its pools (no password carried): {', '.join(res.pools)}")
    if res.shared:
        print("  it uses, and does not carry (the installation receiving it must have them):")
        for s in res.shared:
            print(f"    {s}")
    print(f"  {res.files} file(s), {res.code} of code; {res.secrets_blanked} secret(s) blanked")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    settings = _settings(args)
    with open_package(args.package) as pkg:
        rep = asyncio.run(check_package(pkg, settings))
    if args.json:
        _print(rep.to_dict(), True)
        return 0 if rep.ok else 1
    shown = set(rep.plan.warnings) if rep.plan is not None else set()
    if rep.plan is not None:
        print(rep.plan.summary())                         # its warnings among its lines
    for w in rep.warnings:
        if w not in shown:
            print(f"warning: {w}")
    for p in rep.problems:
        print(f"PROBLEM: {p}")
    print("OK — it can be imported" if rep.ok else f"{len(rep.problems)} problem(s): not importable as it is")
    return 0 if rep.ok else 1


def cmd_import(args: argparse.Namespace) -> int:
    settings = _settings(args)
    with open_package(args.package) as pkg:
        plan = plan_import(pkg, settings, force=args.force)
        print(plan.summary())
        if plan.problems:
            print("refused: nothing written")
            return 1
        if args.dry_run:
            print("dry run: nothing written")
            return 0
        if plan.needs_trust and not args.trust_code:
            print(f"the package brings code ({len(plan.code_changed)} file(s) new or changed): run again with "
                  "--trust-code once you trust its source")
            return 1
        from liberty.jobs.applications import _versions

        if plan.older and not args.allow_older:
            print(f"{pkg.version} is older than the installed {plan.installed_version}: run again with --allow-older to go back")
            return 1
        res = apply_import(pkg, settings, trust_code=args.trust_code, who=os.environ.get("USER") or "liberty-app",
                           versions=_versions(settings, None), plan=plan, allow_older=args.allow_older)
    print(f"imported: {', '.join(res.written) or 'configuration unchanged'}; {res.code_written} file(s) of its folder "
          f"written, {res.code_removed} removed")
    if plan.installed:                                  # an upgrade: its migrations, never its install jobs again
        print("next: reload the server (Liberty Next → Reload), then  liberty-admin migrate --app " + res.app)
    else:
        print("next: reload the server (Liberty Next → Reload), then  liberty-admin run-install-jobs --app " + res.app)
    return 0


def cmd_pack(args: argparse.Namespace) -> int:
    from liberty import __version__

    with open_package(args.folder) as pkg:
        foreign = foreign_entities(pkg)
        if foreign:
            for f in foreign:
                print(f"PROBLEM: not {pkg.app}'s — {f}")
            return 1
        out = Path(args.output or package_name(pkg.app, pkg.version))
        with tempfile.TemporaryDirectory(prefix="liberty-pack-") as tmp:
            target = Path(tmp) / pkg.app
            shutil.copytree(pkg.root, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store", "node_modules"))
            from liberty.app_package import _digest

            info = dict(pkg.info)
            info.update({"format": PACKAGE_FORMAT, "app": pkg.app, "version": pkg.version, "packed_with": __version__,
                         "files": {rel: _digest(target / rel) for rel in folder_files(target)}})
            (target / INFO_FILE).write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
            zip_folder(target, out.resolve())
    print(out)
    return 0


def cmd_kit(args: argparse.Namespace) -> int:
    from liberty.app_kit import write_kit

    written, kept = write_kit(Path(args.dir), force=args.force)
    for rel in written:
        print(f"{Path(args.dir) / rel}")
    for rel in kept:
        print(f"kept (it differs; --force replaces it): {Path(args.dir) / rel}")
    if not written and not kept:
        print("the kit is there, up to date")
    return 0


def _esbuild() -> list[str]:
    if os.environ.get("ESBUILD"):
        return os.environ["ESBUILD"].split()
    found = shutil.which("esbuild")
    return [found] if found else ["npx", "--yes", "esbuild@0.25.12"]


#: The pages' JSX is the framework's React.createElement (``h``), typed loosely — what liberty-apps' build-pages.sh
#: --check declares too.
_JSX_SHIM = """declare global {
  namespace JSX {
    type Element = any
    interface IntrinsicElements { [tag: string]: any }
    interface IntrinsicAttributes { key?: string | number | bigint | null }
    interface ElementChildrenAttribute { children: unknown }
  }
}
export {}
"""


def _type_check(pages: Path) -> bool:
    """tsc over the pages (and their lib/) against the contract's types: strict, an implicit any allowed (the contract is
    loose). TypeScript from ``TSC``, else ``tsc`` on the path, else npx."""
    tsc = os.environ.get("TSC", "").split() or ([shutil.which("tsc")] if shutil.which("tsc") else
                                                ["npx", "--yes", "-p", "typescript@5.6.3", "tsc"])
    with tempfile.TemporaryDirectory(prefix="liberty-tsc-") as work:
        (Path(work) / "jsx.d.ts").write_text(_JSX_SHIM, encoding="utf-8")
        root = pages.resolve()
        (Path(work) / "tsconfig.json").write_text(json.dumps({
            "compilerOptions": {
                "target": "ES2020", "module": "ESNext", "moduleResolution": "bundler", "lib": ["ES2022", "DOM", "DOM.Iterable"],
                "jsx": "react", "jsxFactory": "h", "jsxFragmentFactory": "Fragment", "strict": True, "noImplicitAny": False,
                "noEmit": True, "skipLibCheck": True, "isolatedModules": True, "types": [],
            },
            "include": [f"{work}/jsx.d.ts", f"{root}/**/*.ts", f"{root}/**/*.tsx"],
        }), encoding="utf-8")
        return subprocess.run([*tsc, "-p", f"{work}/tsconfig.json"]).returncode == 0


def cmd_build(args: argparse.Namespace) -> int:
    """The pages of an application folder: the contract's types (liberty.app_sdk) copied into pages/, each
    pages/<page>.tsx built into <page>.js — the same build as liberty-apps' scripts/build-pages.sh."""
    from liberty.app_sdk import SDK_DTS

    pages = Path(args.folder) / "pages"
    sources = sorted(pages.glob("*.tsx")) if pages.is_dir() else []
    if not sources:
        print(f"no page to build ({pages}/<page>.tsx)")
        return 0
    if not (pages / "sdk.d.ts").is_file() or (pages / "sdk.d.ts").read_bytes() != SDK_DTS.read_bytes():
        shutil.copyfile(SDK_DTS, pages / "sdk.d.ts")
        print(f"{pages / 'sdk.d.ts'}: the page contract's types, from this Liberty Next")
    if args.check and not _type_check(pages):
        print("type errors: nothing built")
        return 1
    # run from the folder's parent: the built files name their sources <app>/pages/…, never a path of this machine
    base = Path(args.folder).resolve().parent
    rel = [str(p.resolve().relative_to(base)) for p in sources]
    cmd = [*_esbuild(), *rel, "--bundle", "--format=esm", "--target=es2020", "--jsx=transform",
           "--jsx-factory=h", "--jsx-fragment=Fragment", f"--outdir={pages.resolve().relative_to(base)}", "--log-level=warning"]
    if subprocess.run(cmd, cwd=base).returncode != 0:
        return 1
    for s in sources:
        print(f"{s.with_suffix('.js')}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="liberty-app", description="An application of Liberty Next as one package.")
    p.add_argument("--config-app", help="app.toml to read the settings from (default: LIBERTY_APP_CONFIG / config/app.toml)")
    p.add_argument("--json", action="store_true", help="answer in JSON")
    sub = p.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("new", help="the folder of a new application (manifest, catalogue, Python package, pages)")
    n.add_argument("app")
    n.add_argument("--label")
    n.add_argument("--label-fr")
    n.add_argument("--pitch")
    n.add_argument("--author")
    n.add_argument("--plugins", help="the applications' folder (default: the installation's plugins/)")
    n.add_argument("--workspace", nargs="?", const=".", default=None, metavar="DIR",
                   help="a workspace to build it in, no installation needed: a working starter application, the kit for "
                        "Claude Code (CLAUDE.md, skills), a README (default: here)")
    n.set_defaults(func=cmd_new)

    e = sub.add_parser("export", help="an application of this installation as a package")
    e.add_argument("app")
    e.add_argument("-o", "--output", help="the zip to write (default: <app>-<version>.zip)")
    e.add_argument("--folder", help="write the package as a folder in this directory instead of a zip")
    e.add_argument("--version", help="the version the package carries (default: its manifest's)")
    e.set_defaults(func=cmd_export)

    c = sub.add_parser("check", help="what importing a package would do here, and whether it works once there")
    c.add_argument("package")
    c.set_defaults(func=cmd_check)

    i = sub.add_parser("import", help="import (or upgrade) an application from a package")
    i.add_argument("package")
    i.add_argument("--dry-run", action="store_true", help="say what it would do, write nothing")
    i.add_argument("--trust-code", action="store_true", help="install the code it brings (Python, pages)")
    i.add_argument("--allow-older", action="store_true", help="import a version older than the installed one (go back)")
    i.add_argument("--force", action="store_true",
                   help="the package's version of everything it carries wins, even what this installation changed "
                        "(a developer's own checkout, the package being their work; an override flag still wins)")
    i.set_defaults(func=cmd_import)

    k = sub.add_parser("pack", help="an application's folder (with its config/) as a package")
    k.add_argument("folder")
    k.add_argument("-o", "--output")
    k.set_defaults(func=cmd_pack)

    w = sub.add_parser("kit", help="the workspace's kit for Claude: CLAUDE.md and the skills build-app / evolve-app")
    w.add_argument("dir", nargs="?", default=".", help="the workspace (default: here)")
    w.add_argument("--force", action="store_true", help="replace the kit's files that differ")
    w.set_defaults(func=cmd_kit)

    b = sub.add_parser("build", help="build an application folder's pages (.tsx → .js)")
    b.add_argument("folder")
    b.add_argument("--check", action="store_true", help="type-check the pages first (tsc), build nothing on an error")
    b.set_defaults(func=cmd_build)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except PackageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
