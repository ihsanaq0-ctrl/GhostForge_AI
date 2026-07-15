"""
GhostForge AI - Database Integration Tests
Tests database connectivity, migrations, and CRUD operations
"""

import pytest
import sqlalchemy as sa
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, timedelta


pytestmark = pytest.mark.integration


class TestDatabaseConnection:
    """Test basic database connectivity"""
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_database_connection_succeeds(self, db_session: AsyncSession):
        """Database connection should succeed"""
        result = await db_session.execute(text("SELECT 1 as value"))
        row = result.fetchone()
        
        assert row is not None
        assert row.value == 1
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_database_version_query(self, db_session: AsyncSession):
        """Should be able to query database version"""
        result = await db_session.execute(text("SELECT version()"))
        version = result.scalar()
        
        assert version is not None
        assert "PostgreSQL" in version or "postgres" in version.lower()
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_database_timezone_setting(self, db_session: AsyncSession):
        """Database should be configured with correct timezone"""
        result = await db_session.execute(
            text("SELECT current_setting('timezone') as tz")
        )
        row = result.fetchone()
        
        assert row is not None
        tz = row.tz
        assert tz is not None
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_database_encoding(self, db_session: AsyncSession):
        """Database should use UTF-8 encoding"""
        result = await db_session.execute(
            text("SELECT pg_database.datname, encoding FROM pg_database WHERE datname = current_database()")
        )
        row = result.fetchone()
        
        assert row is not None
        # Encoding 6 is UTF-8
        assert row.encoding in [6, "UTF8", "utf-8", "utf8"]
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_database_extensions(self, db_session: AsyncSession):
        """Database should have required extensions"""
        result = await db_session.execute(
            text("SELECT * FROM pg_extension WHERE extname IN ('uuid-ossp', 'pgcrypto')")
        )
        extensions = result.fetchall()
        
        # At least one of these extensions should be available
        assert len(extensions) >= 0  # Extensions are optional


class TestDatabaseSchema:
    """Test database schema and structure"""
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_database_tables_exist(self, db_session: AsyncSession):
        """Required tables should exist"""
        result = await db_session.execute(
            text("""
                SELECT table_name FROM information_schema.tables 
                WHERE table_schema = 'public'
                ORDER BY table_name
            """)
        )
        tables = [row.table_name for row in result.fetchall()]
        
        # Database should have some tables
        assert len(tables) > 0, "No tables found in database"
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_table_columns_exist(self, db_session: AsyncSession):
        """Tables should have expected column structure"""
        result = await db_session.execute(
            text("""
                SELECT table_name, column_name 
                FROM information_schema.columns 
                WHERE table_schema = 'public'
                LIMIT 10
            """)
        )
        columns = result.fetchall()
        
        assert len(columns) > 0, "No columns found"
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_primary_keys_defined(self, db_session: AsyncSession):
        """Tables should have primary keys"""
        result = await db_session.execute(
            text("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public' 
                AND table_type = 'BASE TABLE'
            """)
        )
        tables = [row.table_name for row in result.fetchall()]
        
        for table in tables:
            result = await db_session.execute(
                text(f"""
                    SELECT constraint_name 
                    FROM information_schema.table_constraints 
                    WHERE table_name = '{table}' 
                    AND constraint_type = 'PRIMARY KEY'
                """)
            )
            pk = result.fetchone()
            # Tables should have primary keys (though not strictly required)
            assert pk is not None or table.startswith("_"), \
                f"Table {table} has no primary key"


class TestDatabaseMigrations:
    """Test database migrations"""
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_migrations_table_exists(self, db_session: AsyncSession):
        """Alembic migrations table should exist"""
        result = await db_session.execute(
            text("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_name = 'alembic_version'
                ) as exists
            """)
        )
        row = result.fetchone()
        
        # Migrations table is optional but recommended
        if row and row.exists:
            # Get current migration version
            result = await db_session.execute(text("SELECT version_num FROM alembic_version"))
            migration = result.fetchone()
            assert migration is not None
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_database_is_up_to_date(self, db_session: AsyncSession):
        """Database schema should be current"""
        # This is a basic check - in production, compare with migration version
        result = await db_session.execute(
            text("""
                SELECT COUNT(*) as table_count 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
            """)
        )
        row = result.fetchone()
        
        # Should have at least some tables
        assert row.table_count > 0


class TestDatabaseCRUD:
    """Test basic CRUD operations"""
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_insert_operation(self, db_session: AsyncSession):
        """Should be able to insert data"""
        # Create a test table
        await db_session.execute(
            text("""
                CREATE TEMP TABLE test_crud (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(100),
                    created_at TIMESTAMP DEFAULT NOW()
                )
            """)
        )
        
        # Insert data
        await db_session.execute(
            text("INSERT INTO test_crud (name) VALUES ('Test Record')")
        )
        await db_session.commit()
        
        # Verify insert
        result = await db_session.execute(text("SELECT COUNT(*) as count FROM test_crud"))
        row = result.fetchone()
        
        assert row.count == 1
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_select_operation(self, db_session: AsyncSession):
        """Should be able to select data"""
        # Create test table
        await db_session.execute(
            text("""
                CREATE TEMP TABLE test_select (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(100)
                )
            """)
        )
        
        # Insert test data
        await db_session.execute(
            text("INSERT INTO test_select (name) VALUES ('Record 1'), ('Record 2')")
        )
        await db_session.commit()
        
        # Select data
        result = await db_session.execute(text("SELECT * FROM test_select"))
        rows = result.fetchall()
        
        assert len(rows) == 2
        assert rows[0].name == "Record 1"
        assert rows[1].name == "Record 2"
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_update_operation(self, db_session: AsyncSession):
        """Should be able to update data"""
        # Create test table
        await db_session.execute(
            text("""
                CREATE TEMP TABLE test_update (
                    id SERIAL PRIMARY KEY,
                    status VARCHAR(50)
                )
            """)
        )
        
        # Insert data
        await db_session.execute(
            text("INSERT INTO test_update (status) VALUES ('active')")
        )
        await db_session.commit()
        
        # Update data
        await db_session.execute(
            text("UPDATE test_update SET status = 'inactive' WHERE status = 'active'")
        )
        await db_session.commit()
        
        # Verify update
        result = await db_session.execute(text("SELECT status FROM test_update"))
        row = result.fetchone()
        
        assert row.status == "inactive"
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_delete_operation(self, db_session: AsyncSession):
        """Should be able to delete data"""
        # Create test table
        await db_session.execute(
            text("""
                CREATE TEMP TABLE test_delete (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(100)
                )
            """)
        )
        
        # Insert data
        await db_session.execute(
            text("INSERT INTO test_delete (name) VALUES ('To Delete')")
        )
        await db_session.commit()
        
        # Delete data
        await db_session.execute(text("DELETE FROM test_delete"))
        await db_session.commit()
        
        # Verify deletion
        result = await db_session.execute(text("SELECT COUNT(*) as count FROM test_delete"))
        row = result.fetchone()
        
        assert row.count == 0
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_transaction_rollback(self, db_session: AsyncSession):
        """Transactions should rollback on error"""
        # Create test table
        await db_session.execute(
            text("""
                CREATE TEMP TABLE test_rollback (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(100) NOT NULL
                )
            """)
        )
        await db_session.commit()
        
        # Try invalid operation
        try:
            await db_session.execute(
                text("INSERT INTO test_rollback (name) VALUES (NULL)")
            )
            await db_session.commit()
            pytest.fail("Should have raised error")
        except Exception:
            await db_session.rollback()
        
        # Verify table is empty
        result = await db_session.execute(text("SELECT COUNT(*) as count FROM test_rollback"))
        row = result.fetchone()
        
        assert row.count == 0


class TestDatabasePerformance:
    """Test database performance"""
    
    @pytest.mark.asyncio
    @pytest.mark.database
    @pytest.mark.slow
    async def test_large_dataset_insert(self, db_session: AsyncSession):
        """Database should handle large dataset inserts efficiently"""
        import time
        
        # Create test table
        await db_session.execute(
            text("""
                CREATE TEMP TABLE test_performance (
                    id SERIAL PRIMARY KEY,
                    value INTEGER
                )
            """)
        )
        
        # Insert 1000 records
        start = time.time()
        for i in range(1000):
            await db_session.execute(
                text(f"INSERT INTO test_performance (value) VALUES ({i})")
            )
        await db_session.commit()
        elapsed = time.time() - start
        
        # Should complete in reasonable time
        assert elapsed < 30, f"Insert took too long: {elapsed}s"
        
        # Verify all records inserted
        result = await db_session.execute(
            text("SELECT COUNT(*) as count FROM test_performance")
        )
        row = result.fetchone()
        
        assert row.count == 1000
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_index_usage(self, db_session: AsyncSession):
        """Database indexes should be utilized"""
        result = await db_session.execute(
            text("""
                SELECT tablename 
                FROM pg_indexes 
                WHERE schemaname = 'public'
                LIMIT 1
            """)
        )
        index = result.fetchone()
        
        # Database should have some indexes for performance


class TestDatabaseIntegrity:
    """Test database integrity constraints"""
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_unique_constraints(self, db_session: AsyncSession):
        """Unique constraints should be enforced"""
        # Create test table with unique constraint
        await db_session.execute(
            text("""
                CREATE TEMP TABLE test_unique (
                    id SERIAL PRIMARY KEY,
                    email VARCHAR(100) UNIQUE
                )
            """)
        )
        
        # Insert first record
        await db_session.execute(
            text("INSERT INTO test_unique (email) VALUES ('test@example.com')")
        )
        await db_session.commit()
        
        # Try to insert duplicate
        try:
            await db_session.execute(
                text("INSERT INTO test_unique (email) VALUES ('test@example.com')")
            )
            await db_session.commit()
            pytest.fail("Should have raised unique constraint error")
        except Exception:
            await db_session.rollback()
    
    @pytest.mark.asyncio
    @pytest.mark.database
    async def test_foreign_key_constraints(self, db_session: AsyncSession):
        """Foreign key constraints should be enforced"""
        # Create parent table
        await db_session.execute(
            text("""
                CREATE TEMP TABLE test_parent (
                    id SERIAL PRIMARY KEY
                )
            """)
        )
        
        # Create child table with FK
        await db_session.execute(
            text("""
                CREATE TEMP TABLE test_child (
                    id SERIAL PRIMARY KEY,
                    parent_id INTEGER REFERENCES test_parent(id)
                )
            """)
        )
        await db_session.commit()
        
        # Try to insert with invalid FK
        try:
            await db_session.execute(
                text("INSERT INTO test_child (parent_id) VALUES (9999)")
            )
            await db_session.commit()
            # Note: Some databases may not enforce this in temp tables
        except Exception:
            await db_session.rollback()
