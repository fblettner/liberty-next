"""The nomaflow jobs the framework ships itself — in the list like the jobs of ``jobs.toml``
(visible, run now, paused, rescheduled), without having to be written there.

A built-in job is added to what :func:`liberty.jobs.registry.load_jobs` reads when no job of
``jobs.toml`` carries its id. The first change made to it — a pause, a new schedule in the job
editor — writes it into ``jobs.toml``, and from then on the file's version is the job: a
built-in can be paused or changed, not removed (deleted from the file, it is back as shipped).

Today: ``liberty-usage-report``, the daily licence usage report (:mod:`liberty.licensing.usage`)
— only on an installation that has a licence key and an address to report to; and
``liberty-databases-snapshot``, the daily line of each PostgreSQL database the Databases page reads its growth from
(:mod:`liberty.databases`) — on every installation; ``liberty-app-add`` / ``liberty-app-remove``, an application
added from the last shipment (its install jobs run) or removed from the configuration (its data kept), and
``liberty-app-import``, one imported or upgraded from a package (:mod:`liberty.app_package`) —
:mod:`liberty.jobs.applications`, a superuser's only (:data:`liberty.auth.principal.SUPERUSER_ONLY`).
"""

from __future__ import annotations

from typing import Any

from liberty.jobs.schema import Job

USAGE_JOB_ID = "liberty-usage-report"
DATABASES_JOB_ID = "liberty-databases-snapshot"
APP_ADD_JOB_ID = "liberty-app-add"
APP_REMOVE_JOB_ID = "liberty-app-remove"
APP_IMPORT_JOB_ID = "liberty-app-import"
APP_UPGRADE_ALL_JOB_ID = "liberty-app-upgrade-all"


def builtin_jobs(settings: Any) -> list[Job]:
    """The built-in jobs that apply to this installation."""
    jobs: list[Job] = []
    license_ = getattr(settings, "license", None)
    keys = [k for k in [getattr(license_, "key", ""), *(getattr(license_, "keys", None) or [])] if str(k or "").strip()]
    if license_ is not None and keys and (license_.usage_url or "").strip():
        jobs.append(Job.model_validate({
            "id": USAGE_JOB_ID,
            "label": "Licence usage report", "l": {"fr": "Rapport d'utilisation de la licence"}, "category": "maintenance",
            "description": (
                "Licence usage report — once a day, tells the licence management tool which environment this is, "
                "its version and its number of enabled accounts. Nothing else is sent; each run shows what was. "
                "Pause it here, or blank [license] usage_url, to send nothing."
            ),
            "schedules": [{"name": "Every night", "schedule": "17 4 * * *"}],
            "tags": ["license", "maintenance"],
            "timeout_seconds": 120,
            "steps": [{"type": "python", "name": "send", "callable": "liberty.licensing.usage:send_usage_report"}],
        }))
    jobs.append(Job.model_validate({
        "id": DATABASES_JOB_ID,
        "label": "Databases snapshot", "l": {"fr": "Instantané des bases de données"}, "category": "monitoring",
        "description": (
            "Keeps, once a day, the size, tables, rows, dead rows and connections of each PostgreSQL database of the "
            "pools: what Liberty Next → Operate → Databases reads the growth from. Reading only; 400 days kept."
        ),
        "schedules": [{"name": "Every night", "schedule": "40 2 * * *"}],
        "tags": ["databases", "monitoring"],
        "timeout_seconds": 600,
        "steps": [{"type": "python", "name": "snapshot", "callable": "liberty.databases:j_snapshot"}],
    }))
    jobs.append(Job.model_validate({
        "id": APP_ADD_JOB_ID,
        "label": "Add an application", "l": {"fr": "Ajouter une application"}, "category": "maintenance",
        "description": (
            "Adds an application of the last delivery (an optional one, or one removed here) to this installation: its "
            "menu, screens, models, dictionary, connector and pool, roles and jobs are written into the configuration "
            "(each file kept in its history first), the configuration is reloaded, its database is checked, then its "
            "install jobs run one after the other. The database itself must exist. The next upgrades keep it up to date."
        ),
        "tags": ["applications", "maintenance"],
        "timeout_seconds": 3600,
        "steps": [{"type": "python", "name": "add", "callable": "liberty.jobs.applications:add_application"}],
        "user_params": [{"name": "application", "label": "Application", "l": {"fr": "Application"}, "step": "add",
                         "required": True, "choices_from": "applications:addable"}],
    }))
    jobs.append(Job.model_validate({
        "id": APP_REMOVE_JOB_ID,
        "label": "Remove an application", "l": {"fr": "Retirer une application"}, "category": "maintenance",
        "description": (
            "Removes an application from this installation's configuration: its menu, screens, models, dictionary, "
            "connector, the pools nothing else uses, roles and jobs (each file kept in its history first), then reloads. "
            "Its data stays: the database and its tables are not touched, the run's log says where they are. The next "
            "upgrades do not bring it back. Refused for an application another one uses (the log says which)."
        ),
        "tags": ["applications", "maintenance"],
        "timeout_seconds": 600,
        "steps": [{"type": "python", "name": "remove", "callable": "liberty.jobs.applications:remove_application"}],
        "user_params": [{"name": "application", "label": "Application", "l": {"fr": "Application"}, "step": "remove",
                         "required": True, "choices_from": "applications:removable"}],
    }))
    jobs.append(Job.model_validate({
        "id": APP_IMPORT_JOB_ID,
        "label": "Import an application", "l": {"fr": "Importer une application"}, "category": "maintenance",
        "description": (
            "Imports an application from a package (Liberty Next → Applications → Import an application), or upgrades it: its "
            "configuration is merged as an upgrade does (what this installation changed is kept, what the package "
            "withdrew is removed when untouched; each file kept in its history first), its folder (code, pages, "
            "catalogue) is written, the configuration reloaded, then its install jobs run (a first install: its "
            "database checked first) or its database migrations (an upgrade: never its install jobs again). "
            "Refused, nothing written, for a package that would touch another application. Code it brings is "
            "installed only when trusted."
        ),
        "tags": ["applications", "maintenance"],
        "timeout_seconds": 3600,
        "steps": [{"type": "python", "name": "import", "callable": "liberty.jobs.applications:import_application"}],
        "user_params": [
            {"name": "package", "label": "Package", "l": {"fr": "Paquet"}, "step": "import", "required": True,
             "choices_from": "applications:packages"},
            {"name": "trust_code", "label": "Trust its code", "l": {"fr": "Faire confiance à son code"}, "step": "import",
             "choices": ["false", "true"], "default": "false"},
            {"name": "allow_older", "label": "Go back to an older version", "l": {"fr": "Revenir à une version plus ancienne"},
             "step": "import", "choices": ["false", "true"], "default": "false"},
        ],
    }))
    jobs.append(Job.model_validate({
        "id": APP_UPGRADE_ALL_JOB_ID,
        "label": "Upgrade every application", "l": {"fr": "Mettre à jour toutes les applications"}, "category": "maintenance",
        "description": (
            "Upgrades every installed application a newer package is kept for in the library (Liberty Next → "
            "Applications → Upgrade all), one after the other, what an application requires first: each checked, imported as an "
            "upgrade (what this installation changed is kept), its migrations run. One that fails does not stop the "
            "others; those that require it are left as they are. The log says each step."
        ),
        "tags": ["applications", "maintenance"],
        "timeout_seconds": 7200,
        "steps": [{"type": "python", "name": "upgrade", "callable": "liberty.jobs.applications:upgrade_all"}],
        "user_params": [
            {"name": "trust_code", "label": "Trust their code", "l": {"fr": "Faire confiance à leur code"}, "step": "upgrade",
             "choices": ["false", "true"], "default": "false"},
        ],
    }))
    return jobs


def builtin_ids(settings: Any) -> set[str]:
    return {j.id for j in builtin_jobs(settings)}
