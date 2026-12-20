"""PostgreSQL configuration, health checks, and ordered SQL migrations."""

from __future__ import annotations

from dataclasses import dataclass
from contextlib import nullcontext
import argparse
import os
from pathlib import Path
from typing import Iterable, Mapping

import psycopg
from psycopg.types.json import Jsonb

from .identifiers import FileIdentifier, identify_file
from .quality import QualityReport
from .models import Photometry
from .storage import photometry_to_data, photometry_from_data
from .artifacts import save_source
from .features import FEATURE_DIMENSIONS, FEATURE_VERSION, FeatureSet, build_feature


class DatabaseError(RuntimeError):
    """Raised when the local database configuration or connection is invalid."""


@dataclass(frozen=True)
class DatabaseHealth:
    """Non-sensitive details returned by a successful connection check."""

    database: str
    user: str
    server_version: str


@dataclass(frozen=True)
class StoredImport:
    """Database references created when one uploaded file is registered."""

    file_id: int
    import_batch_id: int
    alias_id: int
    identifier: FileIdentifier
    duplicate: bool


def store_feature(cursor, file_id: int, feature: FeatureSet) -> None:
    """Write one immutable algorithm version; an existing version is preserved."""
    cursor.execute(
        """
        INSERT INTO photolab.feature_sets (
            file_id, algorithm_version, dimensions, vector, l2_norm,
            canonical_rotation, feature_digest,
            bucket_0, bucket_1, bucket_2, bucket_3,
            bucket_4, bucket_5, bucket_6, bucket_7
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s
        ) ON CONFLICT (file_id, algorithm_version) DO NOTHING
        """,
        (file_id, FEATURE_VERSION, FEATURE_DIMENSIONS, feature.vector.tolist(), feature.l2_norm,
         feature.canonical_rotation, feature.digest, *feature.buckets),
    )


def database_url(env_path: Path | str = ".env") -> str:
    """Return ``DATABASE_URL`` from the environment or a local dotenv file.

    Environment variables take precedence, which permits a dedicated test database
    without changing the developer's local ``.env`` file.
    """
    configured = os.environ.get("DATABASE_URL", "").strip()
    if configured:
        return configured

    path = Path(env_path)
    if path.is_file():
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == "DATABASE_URL":
                configured = value.strip().strip('"').strip("'")
                if configured:
                    return configured

    raise DatabaseError("DATABASE_URL is not configured.")


def catalogue_data_revision(url: str) -> str:
    """Return a conservative WAL position token for UI cache invalidation.

    This is cluster-wide rather than a per-table change sequence. Any logged
    write may invalidate a result; if the token cannot be read, callers should
    avoid reusing data-dependent cached results.
    """
    try:
        with psycopg.connect(url, connect_timeout=5,
                             options="-c default_transaction_read_only=on") as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_current_wal_insert_lsn()::text")
                return cursor.fetchone()[0]
    except psycopg.Error:
        raise DatabaseError("Cannot check the catalogue revision.") from None


def check_connection(url: str) -> DatabaseHealth:
    """Connect to PostgreSQL and return only non-sensitive server information."""
    try:
        with psycopg.connect(url, connect_timeout=5, autocommit=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_database(), current_user, version()")
                database, user, server_version = cursor.fetchone()
    except psycopg.Error as error:
        raise DatabaseError("PostgreSQL connection check failed.") from error

    return DatabaseHealth(database=database, user=user, server_version=server_version)


def migration_files(directory: Path | str) -> list[Path]:
    """Return numbered migration files in order and reject duplicate versions."""
    files = sorted(Path(directory).glob("[0-9][0-9][0-9]_*.sql"))
    versions = [path.name.split("_", 1)[0] for path in files]
    if len(versions) != len(set(versions)):
        raise DatabaseError("Migration versions must be unique.")
    return files


def manufacturer_search_migration_preflight(url: str) -> dict[str, object]:
    """Read cheap deployment facts without scanning photometries."""
    try:
        with psycopg.connect(url, connect_timeout=5,
                             options='-c default_transaction_read_only=on') as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_database(), current_user")
                database, user = cursor.fetchone()
                cursor.execute("""SELECT c.reltuples::bigint, pg_total_relation_size(c.oid)
                    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                    WHERE n.nspname='photolab' AND c.relname='photometries'
                      AND c.relkind='r'""")
                source = cursor.fetchone()
                if source is None:
                    raise DatabaseError('Preflight failed: photolab.photometries is missing.')
                cursor.execute("SELECT to_regclass('photolab.manufacturer_search_values')")
                metadata_exists = cursor.fetchone()[0] is not None
                cursor.execute("SELECT to_regclass('photolab.schema_migrations')")
                migrations_table_exists = cursor.fetchone()[0] is not None
                migration_applied = False
                if migrations_table_exists:
                    cursor.execute("SELECT EXISTS (SELECT 1 FROM photolab.schema_migrations WHERE version='008')")
                    migration_applied = bool(cursor.fetchone()[0])
                cursor.execute("""SELECT count(*) FROM pg_locks l
                    JOIN pg_class c ON c.oid=l.relation
                    JOIN pg_namespace n ON n.oid=c.relnamespace
                    WHERE n.nspname='photolab' AND c.relname='photometries'
                      AND l.granted AND l.pid <> pg_backend_pid()
                      AND l.mode IN ('RowExclusiveLock','ShareUpdateExclusiveLock',
                                     'ShareLock','ShareRowExclusiveLock',
                                     'ExclusiveLock','AccessExclusiveLock')""")
                conflicting_locks = int(cursor.fetchone()[0])
    except psycopg.Error as error:
        raise DatabaseError('Manufacturer metadata migration preflight failed.') from error
    if metadata_exists != migration_applied:
        raise DatabaseError('Preflight failed: migration 008 marker and metadata table disagree.')
    return {'database': database, 'user': user, 'estimated_source_rows': int(source[0]),
            'source_relation_bytes': int(source[1]), 'metadata_table_exists': metadata_exists,
            'migration_008_applied': migration_applied,
            'conflicting_relation_locks': conflicting_locks}


def apply_migrations(url: str, migrations: Iterable[Path], *,
                     allow_manufacturer_search_backfill: bool = False) -> list[str]:
    """Apply each trusted local migration once and return applied versions.

    Migration 008 is intentionally opt-in because it locks and scans the full
    photometry table. The consent flag must be passed explicitly by the operator.
    """
    applied: list[str] = []
    migrations = list(migrations)
    if allow_manufacturer_search_backfill and any(
            path.name.startswith('008_') for path in migrations):
        preflight = manufacturer_search_migration_preflight(url)
        if preflight['migration_008_applied'] or preflight['metadata_table_exists']:
            raise DatabaseError('Preflight failed: migration 008 is already present.')
    try:
        with psycopg.connect(url) as connection:
            with connection.cursor() as cursor:
                cursor.execute("CREATE SCHEMA IF NOT EXISTS photolab")
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS photolab.schema_migrations (
                        version varchar(3) PRIMARY KEY,
                        applied_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                for migration in migrations:
                    version = migration.name.split("_", 1)[0]
                    cursor.execute(
                        "SELECT 1 FROM photolab.schema_migrations WHERE version = %s",
                        (version,),
                    )
                    if cursor.fetchone() is not None:
                        continue
                    if version == '008' and not allow_manufacturer_search_backfill:
                        continue
                    cursor.execute(migration.read_text(encoding="utf-8"))
                    cursor.execute(
                        "INSERT INTO photolab.schema_migrations (version) VALUES (%s)",
                        (version,),
                    )
                    applied.append(version)
            connection.commit()
    except (OSError, psycopg.Error) as error:
        raise DatabaseError("PostgreSQL migration failed.") from error
    return applied


def register_file_import(
    url: str,
    *,
    original_filename: str,
    content: bytes,
    format_name: str | None,
    quality_report: QualityReport,
    application_version: str,
    source_description: str | None = None,
    private_artifact_path: str | None = None,
    provenance: Mapping[str, object] | None = None,
    photometry: Photometry | None = None,
    source_root: Path | None = None,
    batch_id: int | None = None,
    connection=None,
) -> StoredImport:
    """Register one imported file and its alias in a single database transaction.

    Stores metadata and optional native photometry, but not original file bytes.
    ``private_artifact_path`` can reference a separately managed artifact store.
    An existing SHA-256 record is retained and receives a new alias
    for this import, without deleting or overwriting prior provenance.
    """
    if not original_filename.strip():
        raise ValueError("The original filename must not be blank.")
    if not application_version.strip():
        raise ValueError("The application version must not be blank.")

    photometry_data = photometry_to_data(photometry) if photometry is not None else None
    if photometry is not None and photometry.format != format_name:
        raise ValueError("Photometry format does not match the file format.")
    feature = build_feature(photometry) if photometry is not None and quality_report.comparison_ready else None
    identifier = identify_file(content)
    if source_root is not None:
        private_artifact_path = save_source(source_root, content)
    report_payload = {
        "status": quality_report.status,
        "comparison_ready": quality_report.comparison_ready,
        "downward_flux_ready": quality_report.downward_flux_ready,
        "issues": list(quality_report.issues),
    }
    try:
        with (psycopg.connect(url) if connection is None else nullcontext(connection)) as active_connection:
            with active_connection.cursor() as cursor:
                if batch_id is None:
                    cursor.execute(
                        """INSERT INTO photolab.import_batches (source_description, application_version)
                           VALUES (%s, %s) RETURNING id""",
                        (source_description, application_version),
                    )
                    import_batch_id = cursor.fetchone()[0]
                else:
                    import_batch_id = batch_id

                cursor.execute(
                    """
                    INSERT INTO photolab.photometry_files
                        (sha256, size_bytes, format, quality_status, quality_report,
                         private_artifact_path, provenance)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (sha256) DO NOTHING
                    RETURNING id
                    """,
                    (
                        identifier.sha256,
                        identifier.size_bytes,
                        format_name,
                        quality_report.status,
                        Jsonb(report_payload),
                        private_artifact_path,
                        Jsonb(dict(provenance or {})),
                    ),
                )
                inserted = cursor.fetchone()
                duplicate = inserted is None
                if duplicate:
                    cursor.execute(
                        "SELECT id FROM photolab.photometry_files WHERE sha256 = %s",
                        (identifier.sha256,),
                    )
                    existing = cursor.fetchone()
                    if existing is None:
                        raise DatabaseError("The duplicate file record could not be retrieved.")
                    file_id = existing[0]
                else:
                    file_id = inserted[0]

                cursor.execute(
                    """
                    INSERT INTO photolab.file_aliases
                        (file_id, import_batch_id, original_filename)
                    VALUES (%s, %s, %s)
                    RETURNING id
                    """,
                    (file_id, import_batch_id, original_filename),
                )
                alias_id = cursor.fetchone()[0]
                if source_root is not None:
                    cursor.execute(
                        'UPDATE photolab.photometry_files SET private_artifact_path = %s WHERE id = %s',
                        (private_artifact_path, file_id),
                    )
                if photometry_data is not None:
                    if duplicate:
                        # A later parser may accept a previously rejected source.
                        # Never overwrite an already stored photometric result.
                        cursor.execute(
                            '''UPDATE photolab.photometry_files SET format = %s,
                               quality_status = %s, quality_report = %s
                               WHERE id = %s AND NOT EXISTS
                               (SELECT 1 FROM photolab.photometries WHERE file_id = %s)''',
                            (format_name, quality_report.status, Jsonb(report_payload), file_id, file_id),
                        )
                    cursor.execute(
                        """INSERT INTO photolab.photometries
                           (file_id, application_version, data) VALUES (%s, %s, %s)
                           ON CONFLICT (file_id) DO NOTHING""",
                        (file_id, application_version, Jsonb(photometry_data)),
                    )
                # On duplicate imports the persisted photometry may have been
                # produced by an older parser. Backfill from stored data instead.
                if feature is not None and not duplicate:
                    store_feature(cursor, file_id, feature)
            active_connection.commit()
    except psycopg.Error as error:
        if connection is not None:
            connection.rollback()
        raise DatabaseError("PostgreSQL file registration failed.") from error

    return StoredImport(
        file_id=file_id,
        import_batch_id=import_batch_id,
        alias_id=alias_id,
        identifier=identifier,
        duplicate=duplicate,
    )


def list_sources(url: str, offset: int = 0) -> list[dict]:
    """List source metadata including rejected and legacy imports."""
    if offset < 0:
        raise ValueError('Invalid page offset.')
    try:
        with psycopg.connect(url, connect_timeout=5) as connection:
            with connection.cursor() as cursor:
                cursor.execute('''SELECT f.id, f.sha256, f.size_bytes, f.private_artifact_path,
                    f.quality_status, (SELECT original_filename FROM photolab.file_aliases
                    WHERE file_id = f.id ORDER BY id LIMIT 1)
                    FROM photolab.photometry_files f ORDER BY f.id LIMIT 50 OFFSET %s''', (offset,))
                return [dict(zip(('file_id', 'sha256', 'size_bytes', 'path', 'status', 'filename'), row))
                        for row in cursor.fetchall()]
    except psycopg.Error:
        raise DatabaseError('Cannot read the source catalogue.') from None


def list_catalogue(url: str, *, manufacturer: str = "", model: str = "", manufacturer_exact: bool = False,
                   limit: int = 50, offset: int = 0, file_ids: Iterable[int] | None = None) -> list[dict]:
    """Read a bounded page of native photometry metadata, without its matrices."""
    if not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Invalid catalogue page bounds.")
    try:
        with psycopg.connect(url, connect_timeout=5) as connection:
            with connection.cursor() as cursor:
                conditions = []
                parameters = []
                if file_ids is not None:
                    conditions.append('p.file_id = ANY(%s)')
                    parameters.append(list(file_ids))
                if manufacturer.strip():
                    conditions.append(
                        "lower(trim(coalesce(p.data->>'manufacturer', ''))) = lower(%s)"
                        if manufacturer_exact else
                        "strpos(lower(coalesce(p.data->>'manufacturer', '')), lower(%s)) > 0"
                    )
                    parameters.append(manufacturer.strip())
                if model.strip():
                    conditions.append(
                        "strpos(lower(concat_ws(' ', p.data->>'luminaire', p.data->>'catalogue_number')), lower(%s)) > 0"
                    )
                    parameters.append(model.strip())
                where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
                cursor.execute(
                    f"""SELECT p.file_id, p.data->>'filename', p.data->>'manufacturer',
                              p.data->>'luminaire', p.data->>'format', f.sha256,
                              p.data->>'catalogue_number'
                       FROM photolab.photometries p
                       JOIN photolab.photometry_files f ON f.id = p.file_id
                       {where_clause}
                       ORDER BY p.file_id LIMIT %s OFFSET %s""",
                    (*parameters, limit, offset),
                )
                return [dict(zip(('file_id', 'filename', 'manufacturer', 'model', 'format', 'sha256', 'catalogue_number'), row))
                        for row in cursor.fetchall()]
    except psycopg.Error:
        raise DatabaseError("PostgreSQL catalogue read failed. Check the connection and migrations.") from None


def list_catalogue_manufacturers(url: str, *, search: str = '', limit: int = 500) -> list[str]:
    """Return a bounded, searchable list of exact manufacturer names."""
    if not 1 <= limit <= 500:
        raise ValueError('Invalid manufacturer limit.')
    try:
        with psycopg.connect(url, connect_timeout=5) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT to_regclass('photolab.manufacturer_search_values')")
                if cursor.fetchone()[0] is not None:
                    cursor.execute('''SELECT DISTINCT display_name AS brand
                        FROM photolab.manufacturer_search_values
                        WHERE strpos(search_value, lower(%s)) > 0
                        ORDER BY brand LIMIT %s''', (search.strip(), limit))
                else:
                    cursor.execute('''SELECT DISTINCT trim(data->>'manufacturer') AS brand
                        FROM photolab.photometries
                        WHERE trim(coalesce(data->>'manufacturer', '')) <> ''
                          AND strpos(lower(data->>'manufacturer'), lower(%s)) > 0
                        ORDER BY brand LIMIT %s''', (search.strip(), limit))
                return [row[0] for row in cursor.fetchall()]
    except psycopg.Error:
        raise DatabaseError('Cannot read catalogue manufacturers.') from None


def list_catalogue_manufacturer_search_index(url: str) -> list[tuple[str, str]]:
    """Read distinct display names and PostgreSQL-normalized source names.

    The process cache filters this compact list locally between keystrokes.
    Keeping lower(raw) as well as trim(raw) preserves the existing substring
    semantics for source values that contain leading or trailing whitespace.
    """
    try:
        with psycopg.connect(url, connect_timeout=5) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT to_regclass('photolab.manufacturer_search_values')")
                if cursor.fetchone()[0] is not None:
                    cursor.execute('''SELECT display_name AS brand, search_value
                        FROM photolab.manufacturer_search_values
                        ORDER BY brand, search_value''')
                else:
                    cursor.execute('''SELECT DISTINCT trim(data->>'manufacturer') AS brand,
                                             lower(data->>'manufacturer') AS search_value
                        FROM photolab.photometries
                        WHERE trim(coalesce(data->>'manufacturer', '')) <> ''
                        ORDER BY brand, search_value''')
                return [(brand, search_value) for brand, search_value in cursor.fetchall()]
    except psycopg.Error:
        raise DatabaseError('Cannot read catalogue manufacturers.') from None


def normalize_manufacturer_search(url: str, search: str) -> str:
    """Use PostgreSQL's own case conversion for an exact local substring filter."""
    try:
        with psycopg.connect(url, connect_timeout=5) as connection:
            with connection.cursor() as cursor:
                cursor.execute('SELECT lower(%s)', (search.strip(),))
                return cursor.fetchone()[0]
    except psycopg.Error:
        raise DatabaseError('Cannot normalize manufacturer search.') from None


def count_catalogue(url: str, *, manufacturer: str = '', model: str = '',
                    manufacturer_exact: bool = False) -> int:
    """Count records using the same filtering rules as list_catalogue."""
    conditions = []
    parameters = []
    if manufacturer.strip():
        conditions.append(
            "lower(trim(coalesce(p.data->>'manufacturer', ''))) = lower(%s)"
            if manufacturer_exact else
            "strpos(lower(coalesce(p.data->>'manufacturer', '')), lower(%s)) > 0"
        )
        parameters.append(manufacturer.strip())
    if model.strip():
        conditions.append(
            "strpos(lower(concat_ws(' ', p.data->>'luminaire', p.data->>'catalogue_number')), lower(%s)) > 0"
        )
        parameters.append(model.strip())
    where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
    try:
        with psycopg.connect(url, connect_timeout=5) as connection:
            with connection.cursor() as cursor:
                # Only this exact, non-empty manufacturer filter is equivalent
                # to summing 008's counts. Empty names are absent from 008 and
                # model/substring filters still require the original query.
                if manufacturer_exact and manufacturer.strip() and not model.strip():
                    cursor.execute("""SELECT to_regclass('photolab.manufacturer_search_values'),
                        row_security_active('photolab.photometries'),
                        row_security_active(to_regclass('photolab.manufacturer_search_values'))""")
                    relation, source_rls, metadata_rls = cursor.fetchone()
                    if relation is not None and not source_rls and not metadata_rls:
                        cursor.execute('''SELECT coalesce(sum(source_count), 0)
                            FROM photolab.manufacturer_search_values
                            WHERE lower(display_name) = lower(%s)''', (manufacturer.strip(),))
                        return int(cursor.fetchone()[0])
                # photometries.file_id is a foreign key to photometry_files.id, so
                # the join contributes no filtering and only adds work to this count.
                cursor.execute(f'SELECT count(*) FROM photolab.photometries p{where_clause}', tuple(parameters))
                return int(cursor.fetchone()[0])
    except psycopg.Error:
        raise DatabaseError('Cannot count catalogue records.') from None


def load_stored_photometry(url: str, file_id: int) -> Photometry | None:
    """Return validated native photometry, or None for a metadata-only record."""
    try:
        with psycopg.connect(url) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT schema_version, data FROM photolab.photometries WHERE file_id = %s",
                    (file_id,),
                )
                row = cursor.fetchone()
    except psycopg.Error:
        raise DatabaseError("PostgreSQL photometry read failed.") from None
    if row is None:
        return None
    if row[0] != 1:
        raise DatabaseError("Unsupported stored photometry schema version.")
    try:
        return photometry_from_data(row[1])
    except (TypeError, ValueError, KeyError, IndexError):
        raise DatabaseError("Stored photometry is invalid.") from None


def load_stored_photometries(url: str, file_ids: list[int]) -> dict[int, Photometry]:
    """Load a bounded candidate set in one query, preserving no implicit order."""
    unique_ids = list(dict.fromkeys(file_ids))
    if not unique_ids:
        return {}
    if len(unique_ids) > 20_000:
        raise ValueError("Candidate set exceeds the 20,000 record safety limit.")
    try:
        with psycopg.connect(url, connect_timeout=10) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT file_id, data FROM photolab.photometries WHERE file_id = ANY(%s)",
                    (unique_ids,),
                )
                rows = cursor.fetchall()
    except psycopg.Error:
        raise DatabaseError("PostgreSQL candidate read failed.") from None
    loaded: dict[int, Photometry] = {}
    for file_id, data in rows:
        try:
            loaded[file_id] = photometry_from_data(data)
        except (TypeError, ValueError, KeyError, IndexError):
            continue
    return loaded


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description='Apply PhotometryLab database migrations.')
    parser.add_argument('--allow-manufacturer-search-backfill', action='store_true',
                        help='Explicitly authorize migration 008 and its table lock/full scan.')
    parser.add_argument('--preflight-manufacturer-search', action='store_true',
                        help='Print read-only migration 008 preflight and exit.')
    args = parser.parse_args(argv)
    url = database_url(root / '.env')
    migrations = migration_files(root / 'database' / 'migrations')
    pending_008 = any(path.name.startswith('008_') for path in migrations)
    if args.preflight_manufacturer_search:
        print(manufacturer_search_migration_preflight(url))
        return 0
    if args.allow_manufacturer_search_backfill:
        print('Manufacturer migration 008 preflight:',
              manufacturer_search_migration_preflight(url))
    applied_versions = apply_migrations(
        url, migrations,
        allow_manufacturer_search_backfill=args.allow_manufacturer_search_backfill,
    )
    print("Applied migrations: " + (", ".join(applied_versions) or "none"))
    if pending_008 and not args.allow_manufacturer_search_backfill:
        print('No action requested for opt-in migration 008 (it remains unchanged if already applied). '
              'Review docs/MANUFACTURER_SEARCH_MIGRATION.md and pass '
              '--allow-manufacturer-search-backfill only in an approved maintenance window.')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
