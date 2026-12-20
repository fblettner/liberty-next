"""The page contract's declarations shipped in the wheel (liberty/app_sdk/sdk.d.ts): there, package data, and naming
the contract version the frontend hands a page (frontend/src/pages/AppPage/sdk.ts). The fields themselves are
checked against the real object by the frontend's tests (pages/AppPage/sdkTypes.test.ts)."""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

from liberty.app_sdk import SDK_DTS

ROOT = Path(__file__).resolve().parent.parent


def test_the_declarations_are_there() -> None:
    assert SDK_DTS.is_file()
    assert "export interface PageSdk" in SDK_DTS.read_text(encoding="utf-8")


def test_they_ship_in_the_wheel() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "sdk.d.ts" in project["tool"]["setuptools"]["package-data"]["liberty.app_sdk"]


def test_they_name_the_contract_version() -> None:
    sdk_ts = (ROOT / "frontend" / "src" / "pages" / "AppPage" / "sdk.ts").read_text(encoding="utf-8")
    frontend = re.search(r"export const PAGE_SDK_VERSION = (\d+)", sdk_ts)
    declared = re.search(r"Page contract version:\s*(\d+)", SDK_DTS.read_text(encoding="utf-8"))
    assert frontend and declared
    assert declared.group(1) == frontend.group(1)
