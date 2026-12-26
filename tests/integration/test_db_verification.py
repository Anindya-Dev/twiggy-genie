"""Database schema, foreign key, Alembic migration, and seeding verification tests."""

import os
from pathlib import Path
import subprocess
import sys

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed import seed_catalog
from app.db.session import create_engine_from_url, normalize_database_url

EXPECTED_TABLES = {
    "restaurants",
    "dishes",
    "users",
    "carts",
    "cart_items",
    "orders",
    "order_items",
    "order_confirmations",
}


async def test_all_eight_tables_and_foreign_keys_exist(db_session: AsyncSession) -> None:
    """Verify all 8 tables, expected profile columns, and foreign keys exist."""
    conn = await db_session.connection()

    def _inspect_schema(sync_conn):
        inspector = inspect(sync_conn)
        tables = set(inspector.get_table_names())
        assert EXPECTED_TABLES.issubset(tables), f"Missing tables: {EXPECTED_TABLES - tables}"

        user_cols = {col["name"] for col in inspector.get_columns("users")}
        for required_col in ("address", "diet", "allergens", "city", "budget"):
            assert required_col in user_cols, f"Missing users.{required_col}"

        fk_targets = {
            "dishes": {"restaurants"},
            "carts": {"users", "restaurants"},
            "cart_items": {"carts", "dishes"},
            "orders": {"users", "restaurants"},
            "order_items": {"orders", "dishes"},
            "order_confirmations": {"users"},
        }
        for table_name, expected_refs in fk_targets.items():
            fks = inspector.get_foreign_keys(table_name)
            actual_refs = {fk["referred_table"] for fk in fks}
            assert expected_refs.issubset(actual_refs), (
                f"Table {table_name} missing FKs to {expected_refs - actual_refs}"
            )

    await conn.run_sync(_inspect_schema)


async def test_alembic_upgrade_downgrade_upgrade_on_disposable_db(tmp_path: Path) -> None:
    """Verify Alembic upgrade -> downgrade base -> upgrade head on a disposable SQLite DB."""
    db_file = tmp_path / "disposable_alembic.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    env = os.environ.copy()
    env["DATABASE_URL"] = db_url

    alembic_exe = str(Path(sys.executable).parent / "alembic.exe")
    if not Path(alembic_exe).exists():
        alembic_exe = "alembic"

    for args in (["upgrade", "head"], ["downgrade", "base"], ["upgrade", "head"]):
        result = subprocess.run(
            [alembic_exe, *args],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, f"alembic {' '.join(args)} failed:\n{result.stderr}"

    engine = create_engine_from_url(db_url)
    try:
        async with engine.connect() as conn:
            tables = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
            assert EXPECTED_TABLES.issubset(tables)
    finally:
        await engine.dispose()


async def test_postgresql_database_url_compatibility() -> None:
    """Verify PostgreSQL URLs normalize to asyncpg and create a valid AsyncEngine."""
    assert (
        normalize_database_url("postgres://user:pass@db.example.com:5432/twiggy")
        == "postgresql+asyncpg://user:pass@db.example.com:5432/twiggy"
    )
    assert (
        normalize_database_url("postgresql://user:pass@db.example.com:5432/twiggy")
        == "postgresql+asyncpg://user:pass@db.example.com:5432/twiggy"
    )

    pg_engine = create_engine_from_url("postgresql://user:pass@localhost:5432/twiggy")
    try:
        assert pg_engine.dialect.name == "postgresql"
        assert pg_engine.dialect.driver == "asyncpg"
    finally:
        await pg_engine.dispose()


async def test_seeding_idempotency_after_fresh_schema(tmp_path: Path) -> None:
    """Verify seed_catalog remains idempotent on a freshly migrated disposable database."""
    db_file = tmp_path / "disposable_seed.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    env = os.environ.copy()
    env["DATABASE_URL"] = db_url

    alembic_exe = str(Path(sys.executable).parent / "alembic.exe")
    subprocess.run([alembic_exe, "upgrade", "head"], env=env, check=True, capture_output=True)

    engine = create_engine_from_url(db_url)
    try:
        from sqlalchemy.ext.asyncio import AsyncSession as _AsyncSession, async_sessionmaker

        session_factory = async_sessionmaker(bind=engine, class_=_AsyncSession, expire_on_commit=False)
        async with session_factory() as session:
            first = await seed_catalog(session, Path("twiggy_genie_v1"))
            second = await seed_catalog(session, Path("twiggy_genie_v1"))
            assert first == (120, 3000)
            assert second == (0, 0)
    finally:
        await engine.dispose()


async def test_postgresql_database_url_compatibility() -> None:
    """Verify PostgreSQL URLs normalize to asyncpg and create a valid AsyncEngine."""
    assert (
        normalize_database_url("postgres://user:pass@db.example.com:5432/twiggy")
        == "postgresql+asyncpg://user:pass@db.example.com:5432/twiggy"
    )
    assert (
        normalize_database_url("postgresql://user:pass@db.example.com:5432/twiggy")
        == "postgresql+asyncpg://user:pass@db.example.com:5432/twiggy"
    )

    pg_engine = create_engine_from_url("postgresql://user:pass@localhost:5432/twiggy")
    try:
        assert pg_engine.dialect.name == "postgresql"
        assert pg_engine.dialect.driver == "asyncpg"
    finally:
        await pg_engine.dispose()

