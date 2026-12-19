import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from alembic import command
from alembic.config import Config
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
            "clip_candidates",
            "alembic_version",
        }.issubset(fresh_tables)
        assert "validation_warnings_json" in {
            row[1] for row in fresh.execute("PRAGMA table_info(transcripts)")
        }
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
        project = connection.execute(
            "SELECT name, status, updated_at FROM projects WHERE id=?",
            ("e591d7bd-b853-4d9a-96cf-85effd501337",),
        ).fetchone()
        assert {
            "projects",
            "processing_jobs",
            "source_videos",
            "transcripts",
            "clip_candidates",
            "alembic_version",
        }.issubset(names)
        assert "media_metadata_json" in {
            row[1] for row in connection.execute("PRAGMA table_info(source_videos)")
        }
        assert project == ("Existing", "ACTIVE", "2026-12-10 10:00:00")
        connection.close()


def test_phase3_database_and_phase4_candidate_rows_upgrade_without_loss() -> None:
    with TemporaryDirectory(prefix=".phase4-migration-", dir=Path.cwd()) as directory:
        database_path = Path(directory) / "phase4.db"
        database_url = f"sqlite:///{database_path.as_posix()}"
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
        command.upgrade(config, "0004_clip_candidates")

        project_id, source_id, job_id = str(uuid4()), str(uuid4()), str(uuid4())
        transcript_id, candidate_id = str(uuid4()), str(uuid4())
        connection = sqlite3.connect(database_path)
        try:
            connection.execute(
                "INSERT INTO projects (id, name, description, status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (project_id, "Existing Phase 3", "keep", "ACTIVE"),
            )
            connection.execute(
                "INSERT INTO source_videos "
                "(id, project_id, source_type, status, stored_path, duration_seconds, "
                "file_size, bytes_received, updated_at) "
                "VALUES (?, ?, 'UPLOAD', 'READY', 'sources/old.mp4', 120, "
                "100, 100, CURRENT_TIMESTAMP)",
                (source_id, project_id),
            )
            connection.execute(
                "INSERT INTO processing_jobs "
                "(id, project_id, source_id, status, progress, created_at, updated_at) "
                "VALUES (?, ?, ?, 'COMPLETED', 100, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (job_id, project_id, source_id),
            )
            connection.execute(
                "INSERT INTO transcripts (id, job_id, source_id, language, words_json) "
                "VALUES (?, ?, ?, 'en', ?)",
                (transcript_id, job_id, source_id, '[{"text":"preserved","start":1,"end":2}]'),
            )
            connection.execute(
                "INSERT INTO clip_candidates "
                "(id, job_id, source_id, start_seconds, end_seconds, transcript, "
                "discovery_source, score, score_signals_json) "
                "VALUES (?, ?, ?, 1, 21, 'old candidate', 'local-transcript', 0.7, '{}')",
                (candidate_id, job_id, source_id),
            )
            connection.commit()
        finally:
            connection.close()

        upgrade_database(database_url)
        connection = sqlite3.connect(database_path)
        try:
            assert connection.execute(
                "SELECT name FROM projects WHERE id=?", (project_id,)
            ).fetchone() == ("Existing Phase 3",)
            assert connection.execute(
                "SELECT words_json FROM transcripts WHERE id=?", (transcript_id,)
            ).fetchone() == ('[{"text":"preserved","start":1,"end":2}]',)
            row = connection.execute(
                "SELECT original_start_seconds, original_end_seconds, score_version, "
                "review_status, fingerprint "
                "FROM clip_candidates WHERE id=?",
                (candidate_id,),
            ).fetchone()
            assert row == (1.0, 21.0, "transcript-heuristics-v1", "PENDING", None)
            warnings = connection.execute(
                "SELECT validation_warnings_json FROM transcripts WHERE id=?", (transcript_id,)
            ).fetchone()
            assert warnings == ("[]",)
            assert connection.execute(
                "SELECT count(*) FROM sqlite_master WHERE type='trigger' "
                "AND name LIKE 'trg_clip_candidate_owner_%'"
            ).fetchone() == (2,)
            try:
                connection.execute(
                    "INSERT INTO clip_candidates "
                    "(id, job_id, source_id, start_seconds, end_seconds, transcript, "
                    "discovery_source, score, score_signals_json) "
                    "VALUES (?, ?, ?, 30, 50, 'wrong source', 'test', 0.5, '{}')",
                    (str(uuid4()), job_id, str(uuid4())),
                )
            except sqlite3.IntegrityError as error:
                assert "ownership mismatch" in str(error)
            else:
                raise AssertionError("candidate ownership trigger accepted a mismatched source")
        finally:
            connection.close()


def test_manual_clip_migration_backfills_existing_candidate_render_snapshots() -> None:
    with TemporaryDirectory(prefix=".manual-render-migration-", dir=Path.cwd()) as directory:
        database_path = Path(directory) / "manual-render.db"
        database_url = f"sqlite:///{database_path.as_posix()}"
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
        command.upgrade(config, "0007_clip_renders")

        project_id = str(uuid4())
        source_id = str(uuid4())
        job_id = str(uuid4())
        candidate_id = str(uuid4())
        render_id = str(uuid4())
        connection = sqlite3.connect(database_path)
        try:
            connection.execute(
                "INSERT INTO projects (id, name, status, created_at, updated_at) "
                "VALUES (?, 'Migration project', 'ACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (project_id,),
            )
            connection.execute(
                "INSERT INTO source_videos "
                "(id, project_id, source_type, status, stored_path, file_size, bytes_received, updated_at) "
                "VALUES (?, ?, 'UPLOAD', 'READY', 'sources/legacy.mp4', 10, 10, CURRENT_TIMESTAMP)",
                (source_id, project_id),
            )
            connection.execute(
                "INSERT INTO processing_jobs "
                "(id, project_id, source_id, status, progress, created_at, updated_at) "
                "VALUES (?, ?, ?, 'COMPLETED', 100, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (job_id, project_id, source_id),
            )
            connection.execute(
                "INSERT INTO clip_candidates "
                "(id, job_id, source_id, start_seconds, end_seconds, transcript, "
                "discovery_source, score, score_signals_json, score_explanations_json, "
                "score_version, diagnostics_json, review_status) "
                "VALUES (?, ?, ?, 13.25, 43.75, 'legacy candidate', 'test', 0.8, '{}', '{}', 'v1', '[]', 'KEEP')",
                (candidate_id, job_id, source_id),
            )
            connection.execute(
                "INSERT INTO clip_renders "
                "(id, candidate_id, status, preferences_json, progress) "
                "VALUES (?, ?, 'COMPLETED', '{}', 100)",
                (render_id, candidate_id),
            )
            connection.commit()
        finally:
            connection.close()

        command.upgrade(config, "head")
        connection = sqlite3.connect(database_path)
        try:
            row = connection.execute(
                "SELECT candidate_id, source_id, start_seconds, end_seconds "
                "FROM clip_renders WHERE id=?",
                (render_id,),
            ).fetchone()
            assert row == (candidate_id, source_id, 13.25, 43.75)
            columns = {
                item[1]: item for item in connection.execute("PRAGMA table_info(clip_renders)")
            }
            assert columns["candidate_id"][3] == 0
            assert columns["source_id"][3] == 1
        finally:
            connection.close()
