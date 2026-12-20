"""The page contract as the applications' pages see it: the TypeScript declarations of the object the framework
hands a page (frontend/src/pages/AppPage/sdk.ts), shipped in the wheel so an application's build copies them
(liberty-apps scripts/build-pages.sh) instead of keeping its own."""
from __future__ import annotations

from pathlib import Path

SDK_DTS: Path = Path(__file__).with_name("sdk.d.ts")
