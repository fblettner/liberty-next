"""Shared by the tests: ``tests/`` importable (``from _apps import superuser_app``)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
