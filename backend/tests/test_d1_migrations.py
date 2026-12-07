"""D1 verification tests: Alembic full migration chain 001 -> 009 vs ORM models."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.compiler import compiles

from app.models import Base


def test_alembic_single_head_and_postgres_offline_sql(capsys):
    """Verify linear 001->009 revision graph and clean PostgreSQL DDL emission."""
    backend_dir = Path(__file__).resolve().parent.parent
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    assert not (alembic_cfg.get_main_option("sqlalchemy.url") or "").strip(), (
        "alembic.ini must leave sqlalchemy.url blank so env.py loads settings.DATABASE_URL"
    )
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option(
        "sqlalchemy.url", "postgresql+psycopg2://user:pass@localhost/ghostforge"
    )

    script = ScriptDirectory.from_config(alembic_cfg)
    assert len(script.get_heads()) == 1
    assert script.get_current_head() == "009"

    capsys.readouterr()
    command.upgrade(alembic_cfg, "head", sql=True)
    sql_output = capsys.readouterr().out
    assert "CREATE TABLE campaigns" in sql_output
    assert "CREATE TABLE deployments" in sql_output
    assert "CREATE TABLE rl_experiences" in sql_output
    assert "ADD COLUMN scope_hash" in sql_output
    assert "ADD COLUMN tokens_valid_after" in sql_output
    assert "ADD COLUMN password_reset_token" in sql_output
    assert "DROP INDEX ix_iocs_ioc_hash" in sql_output
    assert "idx_ioc_org_hash" in sql_output


def test_alembic_upgrade_head_on_sqlite_matches_orm_models(tmp_path):
    """Execute 001->009 on SQLite (bridging PG syntax) and verify all ORM columns."""
    db_file = tmp_path / "alembic_test.sqlite3"
    backend_dir = Path(__file__).resolve().parent.parent
    engine = create_engine(f"sqlite:///{db_file}")

    @compiles(postgresql.UUID, "sqlite")
    def _uuid(element, compiler, **kw):
        return "VARCHAR(36)"

    @compiles(postgresql.JSONB, "sqlite")
    def _jsonb(element, compiler, **kw):
        return "TEXT"

    @compiles(postgresql.ARRAY, "sqlite")
    def _array(element, compiler, **kw):
        return "TEXT"

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def _translate_pg_sql(conn, cursor, statement, parameters, context, executemany):
        stmt = statement.replace("DEFAULT now()", "DEFAULT CURRENT_TIMESTAMP")
        return stmt, parameters

    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file}")

    # Inject pre-configured engine via alembic env connection if needed, or hook global
    try:
        import alembic.env  # noqa: F401
    except Exception:
        pass

    # Run via custom connection passed through attributes or monkeypatch engine_from_config
    import sqlalchemy as sa
    orig_efc = sa.engine_from_config

    def _mock_efc(*args, **kwargs):
        return engine

    sa.engine_from_config = _mock_efc
    try:
        command.upgrade(alembic_cfg, "head")
    finally:
        sa.engine_from_config = orig_efc

    try:
        inspector = inspect(engine)
        migrated_tables = set(inspector.get_table_names())
        for table_name, table in Base.metadata.tables.items():
            assert table_name in migrated_tables, f"Missing migrated table: {table_name}"
            migrated_cols = {c["name"] for c in inspector.get_columns(table_name)}
            model_cols = {col.name for col in table.columns}
            missing = model_cols - migrated_cols
            assert not missing, f"Table {table_name} missing columns after 009: {missing}"
    finally:
        engine.dispose()
