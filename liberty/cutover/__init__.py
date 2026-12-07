"""Cutover plans: the go-live of an upgrade or a project, task by task — planned, rehearsed, run live.

The engine (:mod:`.engine`, pure), the templates the applications ship (:mod:`.templates`), the store (:mod:`.store`),
a plan as a file to move it to another installation (:mod:`.transfer`, pure);
the routes are :mod:`liberty.web.cutover`, the page ``frontend/src/pages/Cutover``."""

from liberty.cutover.store import CutoverStore

__all__ = ["CutoverStore"]
