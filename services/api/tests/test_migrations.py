import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from app.migrations import upgrade_database


def test_migration_creates_schema_and_preserves_legacy_projects() -> None:
    with TemporaryDirectory(prefix=".phase1-test-", dir=Path.cwd()) as directory:
        fresh_path = Path(directory) / "fresh.db"
        upgrade_database(f"sqlite:///{fresh_path.as_posix()}")
        fresh = sqlite3.connect(fresh_path)
        fresh_tables = {
            row[0] for row in fresh.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {
            "projects",
            "processing_jobs",
            "source_videos",
            "transcripts",
            "alembic_version",
        }.issubset(fresh_tables)
        fresh.close()

        database_path = Path(directory) / "legacy.db"
        connection = sqlite3.connect(database_path)
        connection.executescript(
            "CREATE TABLE projects (id VARCHAR(36) PRIMARY KEY, name VARCHAR(120) NOT NULL, "
            "created_at DATETIME NOT NULL);"
            "CREATE INDEX ix_projects_name ON projects (name);"
            "INSERT INTO projects (id, name, created_at) "
            "VALUES ('e591d7bd-b853-4d9a-96cf-85effd501337', 'Existing', '2026-12-10 10:00:00');"
        )
        connection.close()

        upgrade_database(f"sqlite:///{database_path.as_posix()}")

        connection = sqlite3.connect(database_path)
        names = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        row = connection.execute(
            "SELECT name, status, updated_at FROM projects WHERE id=?",
            ("e591d7bd-b853-4d9a-96cf-85effd501337",),
        ).fetchone()
        assert {
            "projects",
            "processing_jobs",
            "source_videos",
            "transcripts",
            "alembic_version",
        }.issubset(names)
        assert "media_metadata_json" in {
            row[1] for row in connection.execute("PRAGMA table_info(source_videos)")
        }
        assert row == ("Existing", "ACTIVE", "2026-12-10 10:00:00")
        connection.close()
