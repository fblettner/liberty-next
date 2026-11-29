"""A new database from Liberty Next (liberty.connectors.provision): what reaches a statement is checked first —
CREATE ROLE / CREATE DATABASE take no bound parameters. (The creation itself runs on PostgreSQL only; it was
checked on a throwaway server: account, database, a read-only account that reads tables created later.)"""
from __future__ import annotations

import asyncio

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from liberty.connectors.provision import ProvisionError, _literal, checked_name, create_postgres_database


def test_only_a_plain_name_reaches_a_statement() -> None:
    assert checked_name("newapp_2", "database") == "newapp_2"
    for bad in ("NewApp", "2app", "app;drop", "a b", "", "x" * 64, "app-1"):
        with pytest.raises(ProvisionError):
            checked_name(bad, "database")


def test_a_password_is_a_quoted_literal() -> None:
    assert _literal("it's") == "'it''s'"
    with pytest.raises(ProvisionError):
        _literal("a\x00b")


def test_only_postgresql_and_what_is_needed(tmp_path) -> None:
    sqlite = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'x.db'}")
    with pytest.raises(ProvisionError, match="PostgreSQL only"):
        asyncio.run(create_postgres_database(sqlite, database="newapp", owner="newapp", password="x"))
    asyncio.run(sqlite.dispose())
