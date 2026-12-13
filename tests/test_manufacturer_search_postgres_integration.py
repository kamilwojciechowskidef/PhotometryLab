"""Destructive PostgreSQL tests, isolated to a fresh disposable database."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
import secrets
from pathlib import Path
from threading import Barrier
from time import monotonic

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.types.json import Jsonb
import pytest

from photolab.database import (DatabaseError, apply_migrations,
                               list_catalogue_manufacturers,
                               manufacturer_search_migration_preflight)


ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / 'database/migrations/008_manufacturer_search_values.sql'
ROLLBACK = ROOT / 'database/rollback/008_manufacturer_search_values.sql'


@pytest.fixture
def migrated_database():
    base_url = os.environ.get('PHOTOLAB_TEST_DATABASE_URL')
    if not base_url:
        pytest.skip('Set PHOTOLAB_TEST_DATABASE_URL to authorize disposable PostgreSQL integration tests.')
    parameters = conninfo_to_dict(base_url)
    database_name = 'photolab_m008_test_' + secrets.token_hex(5)
    test_url = make_conninfo(**dict(parameters, dbname=database_name))
    with psycopg.connect(base_url, autocommit=True, connect_timeout=5) as admin:
        with admin.cursor() as cursor:
            cursor.execute(sql.SQL('CREATE DATABASE {} TEMPLATE template1').format(
                sql.Identifier(database_name)))
    try:
        with psycopg.connect(test_url) as connection:
            with connection.cursor() as cursor:
                cursor.execute('CREATE SCHEMA photolab')
                cursor.execute('''CREATE TABLE photolab.schema_migrations (
                    version varchar(3) PRIMARY KEY,
                    applied_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
                cursor.execute('''CREATE TABLE photolab.photometries (
                    file_id bigint PRIMARY KEY,
                    data jsonb NOT NULL)''')
                rows = [
                    (1, {'manufacturer': 'Alpha'}),
                    (2, {'manufacturer': 'Alpha'}),
                    (3, {'manufacturer': 'Beta'}),
                    (4, {'manufacturer': '  Acme%_\\ Lights  '}),
                    (5, {'manufacturer': 'Acme Other'}),
                    (6, {'manufacturer': ''}),
                    (7, {}),
                    (8, {'manufacturer': 'Gamma'}),
                    (9, {'manufacturer': 'Gamma'}),
                ]
                cursor.executemany('INSERT INTO photolab.photometries VALUES (%s,%s)',
                                   [(file_id, Jsonb(data)) for file_id, data in rows])
            connection.commit()
        # Standard migration execution intentionally skips 008 without consent.
        assert '008' not in apply_migrations(test_url, [MIGRATION])
        with psycopg.connect(test_url) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT to_regclass('photolab.manufacturer_search_values')")
                assert cursor.fetchone()[0] is None
        assert '008' in apply_migrations(
            test_url, [MIGRATION], allow_manufacturer_search_backfill=True)
        yield test_url
    finally:
        with psycopg.connect(base_url, autocommit=True, connect_timeout=5) as admin:
            with admin.cursor() as cursor:
                cursor.execute(sql.SQL('DROP DATABASE IF EXISTS {}').format(
                    sql.Identifier(database_name)))


def _assert_counts_match_source(url):
    with psycopg.connect(url) as connection:
        with connection.cursor() as cursor:
            cursor.execute('''WITH expected AS (
                    SELECT trim(data->>'manufacturer') AS display_name,
                           lower(data->>'manufacturer') AS search_value,
                           count(*)::bigint AS source_count
                    FROM photolab.photometries
                    WHERE trim(coalesce(data->>'manufacturer', '')) <> ''
                    GROUP BY 1,2), differences AS (
                    (SELECT * FROM expected EXCEPT SELECT * FROM photolab.manufacturer_search_values)
                    UNION ALL
                    (SELECT * FROM photolab.manufacturer_search_values EXCEPT SELECT * FROM expected))
                SELECT count(*) FROM differences''')
            assert cursor.fetchone()[0] == 0


def _old_search(url, search, limit=500):
    with psycopg.connect(url) as connection:
        with connection.cursor() as cursor:
            cursor.execute('''SELECT DISTINCT trim(data->>'manufacturer') AS brand
                FROM photolab.photometries
                WHERE trim(coalesce(data->>'manufacturer', '')) <> ''
                  AND strpos(lower(data->>'manufacturer'), lower(%s)) > 0
                ORDER BY brand LIMIT %s''', (search.strip(), limit))
            return [row[0] for row in cursor.fetchall()]


def _concurrent(url, barrier, statement, parameters):
    with psycopg.connect(url, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            barrier.wait(timeout=10)
            cursor.execute(statement, parameters)
        connection.commit()


def test_migration_counts_and_search_are_exact_for_special_values(migrated_database):
    url = migrated_database
    preflight = manufacturer_search_migration_preflight(url)
    assert preflight['database']
    assert preflight['metadata_table_exists'] is True
    assert preflight['migration_008_applied'] is True
    _assert_counts_match_source(url)
    for search in ('', 'Alpha', 'acme', '%', '_', '\\', ' Acme', 'missing'):
        assert list_catalogue_manufacturers(url, search=search, limit=500) == _old_search(url, search)


def test_missing_wal_token_still_uses_compact_table(migrated_database, monkeypatch):
    import photolab.catalogue_controls as controls

    def no_revision(_url):
        raise DatabaseError('WAL revision unavailable')

    monkeypatch.setattr(controls, 'catalogue_data_revision', no_revision)
    expected = _old_search(migrated_database, '%')
    assert list(controls.get_brands(migrated_database, '%')) == expected


def test_insert_update_delete_duplicate_reprocess_and_truncate_policy(migrated_database):
    url = migrated_database
    with psycopg.connect(url) as connection:
        with connection.cursor() as cursor:
            cursor.execute('''INSERT INTO photolab.photometries VALUES (20,%s)
                ON CONFLICT (file_id) DO NOTHING''', (Jsonb({'manufacturer': 'Fresh'}),))
            cursor.execute('''INSERT INTO photolab.photometries VALUES (20,%s)
                ON CONFLICT (file_id) DO NOTHING''', (Jsonb({'manufacturer': 'Fresh'}),))
            cursor.execute("SELECT source_count FROM photolab.manufacturer_search_values WHERE display_name='Fresh'")
            assert cursor.fetchone()[0] == 1
            cursor.execute("UPDATE photolab.photometries SET data=data WHERE file_id=20")
            cursor.execute("UPDATE photolab.photometries SET data=jsonb_set(data,'{manufacturer}','\"Updated\"') WHERE file_id=20")
            cursor.execute("SELECT source_count FROM photolab.manufacturer_search_values WHERE display_name='Fresh'")
            assert cursor.fetchone() is None
            cursor.execute("DELETE FROM photolab.photometries WHERE file_id=20")
        connection.commit()
    with psycopg.connect(url, autocommit=True) as connection:
        with connection.cursor() as cursor:
            with pytest.raises(psycopg.Error, match='TRUNCATE photolab.photometries is disabled'):
                cursor.execute('TRUNCATE photolab.photometries')
    _assert_counts_match_source(url)


def test_source_transaction_rollback_restores_both_tables(migrated_database):
    url = migrated_database
    with pytest.raises(RuntimeError):
        with psycopg.connect(url) as connection:
            with connection.cursor() as cursor:
                cursor.execute("INSERT INTO photolab.photometries VALUES (30,%s)",
                               (Jsonb({'manufacturer': 'Rollback'}),))
                raise RuntimeError('force transaction rollback')
    _assert_counts_match_source(url)
    assert _old_search(url, 'Rollback') == []


def test_concurrent_insert_and_delete_of_same_pair_remain_consistent(migrated_database):
    url = migrated_database
    with psycopg.connect(url) as connection:
        with connection.cursor() as cursor:
            # Leave exactly one source row so the concurrent DELETE races the
            # last-reference removal against a new INSERT of the same pair.
            cursor.execute('DELETE FROM photolab.photometries WHERE file_id=2')
            cursor.execute('''CREATE FUNCTION photolab.test_pause_mutation() RETURNS trigger
                LANGUAGE plpgsql AS $$ BEGIN
                    PERFORM pg_sleep(0.1);
                    IF TG_OP='DELETE' THEN RETURN OLD; END IF;
                    RETURN NEW;
                END $$''')
            cursor.execute('''CREATE TRIGGER test_pause_mutation BEFORE INSERT OR DELETE
                ON photolab.photometries FOR EACH ROW
                EXECUTE FUNCTION photolab.test_pause_mutation()''')
        connection.commit()
    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(_concurrent, url, barrier,
                            'DELETE FROM photolab.photometries WHERE file_id=1', ())
        second = pool.submit(_concurrent, url, barrier,
                             'INSERT INTO photolab.photometries VALUES (40,%s)',
                             (Jsonb({'manufacturer': 'Alpha'}),))
        first.result(timeout=15)
        second.result(timeout=15)
    _assert_counts_match_source(url)


def test_migration_lock_timeout_leaves_no_partial_objects(migrated_database):
    url = migrated_database
    with psycopg.connect(url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(ROLLBACK.read_text(encoding='utf-8'))
        connection.commit()

    blocker = psycopg.connect(url)
    blocker.cursor().execute('UPDATE photolab.photometries SET data=data WHERE file_id=1')
    started = monotonic()
    try:
        with pytest.raises(DatabaseError, match='migration failed'):
            apply_migrations(url, [MIGRATION], allow_manufacturer_search_backfill=True)
    finally:
        blocker.rollback()
        blocker.close()
    assert monotonic() - started < 9
    with psycopg.connect(url) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass('photolab.manufacturer_search_values')")
            assert cursor.fetchone()[0] is None
            cursor.execute("SELECT version FROM photolab.schema_migrations WHERE version='008'")
            assert cursor.fetchone() is None
    assert '008' in apply_migrations(url, [MIGRATION], allow_manufacturer_search_backfill=True)
    _assert_counts_match_source(url)


def test_opposing_brand_updates_do_not_deadlock(migrated_database):
    url = migrated_database
    with psycopg.connect(url) as connection:
        with connection.cursor() as cursor:
            cursor.execute('''CREATE FUNCTION photolab.test_pause_update() RETURNS trigger
                LANGUAGE plpgsql AS $$ BEGIN PERFORM pg_sleep(0.1); RETURN NEW; END $$''')
            cursor.execute('''CREATE TRIGGER test_pause_update BEFORE UPDATE ON photolab.photometries
                FOR EACH ROW EXECUTE FUNCTION photolab.test_pause_update()''')
        connection.commit()
    barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(_concurrent, url, barrier,
                            "UPDATE photolab.photometries SET data=jsonb_set(data,'{manufacturer}','\"Beta\"') WHERE file_id=1", ())
        second = pool.submit(_concurrent, url, barrier,
                             "UPDATE photolab.photometries SET data=jsonb_set(data,'{manufacturer}','\"Alpha\"') WHERE file_id=3", ())
        first.result(timeout=15)
        second.result(timeout=15)
    _assert_counts_match_source(url)


def test_migration_rollback_and_redeploy_are_consistent(migrated_database):
    url = migrated_database
    with psycopg.connect(url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(ROLLBACK.read_text(encoding='utf-8'))
        connection.commit()
    with psycopg.connect(url) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass('photolab.manufacturer_search_values')")
            assert cursor.fetchone()[0] is None
            cursor.execute("SELECT version FROM photolab.schema_migrations WHERE version='008'")
            assert cursor.fetchone() is None
    assert '008' in apply_migrations(url, [MIGRATION], allow_manufacturer_search_backfill=True)
    _assert_counts_match_source(url)
