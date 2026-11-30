"""``GET /api/locales`` — the languages an installation adds to the interface, and their texts.

Public (no sign-in): the sign-in page is drawn in the reader's language too. See :mod:`liberty.locales` for where
the files are and how they lay over one another.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from liberty.locales import installed, languages
from liberty.plugins.invoke import plugins_root

router = APIRouter(prefix="/api", tags=["theme"])


@router.get("/locales", summary="Get installed languages")
async def get_locales(request: Request) -> dict[str, Any]:
    """``{languages: [{code, name}], bundles: {code: texts}}`` — the languages found in the installation's
    ``locales`` folder and in its applications', with their texts (shaped like the interface's own); the browser
    lays them over the languages it was built with. Empty when the installation adds none."""
    bundles = installed(request.app.state.settings.app.locales_dir, plugins_root())
    return {"languages": languages(bundles), "bundles": bundles}
