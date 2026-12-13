"""Compare manufacturer metadata tables in an isolated disposable PostgreSQL DB.

Reads only grouped manufacturer metadata from the configured database. The source
database is queried but never written. The temporary database is unique and dropped
at exit; a failure to create a unique database aborts rather than reusing one.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import secrets
import statistics
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.types.json import Jsonb


def _percentile(samples, q=.95):
    ordered = sorted(samples)
    return ordered[max(0, int((len(ordered) * q + .999999999)) - 1)]


def _plan_nodes(plan):
    """Return every EXPLAIN node in stable pre-order, including nested scans."""
    nodes = []
    pending = [plan]
    while pending:
        node = pending.pop()
        nodes.append({'node_type': node.get('Node Type'),
                      'index_name': node.get('Index Name'),
                      'relation_name': node.get('Relation Name')})
        pending.extend(reversed(node.get('Plans', [])))
    return nodes


def _legacy_metadata_search(cursor, search):
    cursor.execute('''SELECT DISTINCT display_name AS brand FROM legacy_baseline
        WHERE strpos(search_value, lower(%s)) > 0 ORDER BY brand LIMIT 500''', (search.strip(),))
    return [row[0] for row in cursor.fetchall()]


def _live_legacy_search(cursor, search):
    cursor.execute('''SELECT DISTINCT trim(data->>'manufacturer') AS brand
        FROM photolab.photometries
        WHERE trim(coalesce(data->>'manufacturer', '')) <> ''
          AND strpos(lower(data->>'manufacturer'), lower(%s)) > 0
        ORDER BY brand LIMIT 500''', (search.strip(),))
    return [row[0] for row in cursor.fetchall()]


def _metadata_search(cursor, table, search, *, use_like=False):
    if use_like:
        cursor.execute(sql.SQL('''SELECT DISTINCT display_name AS brand
            FROM {} WHERE search_value LIKE
              ('%%' || replace(replace(replace(lower(%s), E'\\\\', E'\\\\\\\\'),
                                      '%%', E'\\\\%%'), '_', E'\\\\_') || '%%') ESCAPE E'\\\\'
            ORDER BY brand LIMIT 500''').format(sql.Identifier(table)), (search.strip(),))
    else:
        cursor.execute(sql.SQL('''SELECT DISTINCT display_name AS brand
            FROM {} WHERE strpos(search_value, lower(%s)) > 0
            ORDER BY brand LIMIT 500''').format(sql.Identifier(table)), (search.strip(),))
    return [row[0] for row in cursor.fetchall()]


def _timed(call):
    started = perf_counter()
    value = call()
    return perf_counter() - started, value


def _result_summary(values):
    return {'count': len(values), 'sha256': hashlib.sha256(
        json.dumps(values, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file', type=Path, default=Path('.env'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from photolab.database import database_url, list_catalogue_manufacturers

    source_url = database_url(args.env_file)
    old_sql = {}
    seconds, cold_empty = _timed(
        lambda: list_catalogue_manufacturers(source_url, search='', limit=500))
    old_sql['cold_empty_seconds'] = seconds
    old_sql['cold_empty_result'] = _result_summary(cold_empty)
    seconds, warm_empty = _timed(
        lambda: list_catalogue_manufacturers(source_url, search='', limit=500))
    old_sql['warm_empty_seconds'] = seconds
    old_sql['warm_empty_result'] = _result_summary(warm_empty)
    if warm_empty != cold_empty:
        raise AssertionError('The old SQL changed results between identical reads.')
    with psycopg.connect(source_url, connect_timeout=5,
                         options='-c statement_timeout=180000') as source:
        with source.cursor() as cursor:
            cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            group_started = perf_counter()
            cursor.execute('''CREATE TEMP TABLE stage4_manufacturer_metadata AS
                SELECT trim(data->>'manufacturer') AS display_name,
                       lower(data->>'manufacturer') AS search_value,
                       count(*)::bigint AS source_count
                FROM photolab.photometries
                WHERE trim(coalesce(data->>'manufacturer', '')) <> ''
                GROUP BY 1,2''')
            metadata_scan_seconds = perf_counter() - group_started
            cursor.execute('SELECT display_name,search_value,source_count FROM stage4_manufacturer_metadata '
                           'ORDER BY display_name,search_value')
            metadata = cursor.fetchall()
            snapshot_empty = _live_legacy_search(cursor, '')
            snapshot_ac_seconds, snapshot_ac = _timed(lambda: _live_legacy_search(cursor, 'Ac'))
            source_metadata_results = {}
            for search, legacy_result in (('', snapshot_empty), ('Ac', snapshot_ac)):
                cursor.execute('''SELECT DISTINCT display_name AS brand
                    FROM stage4_manufacturer_metadata
                    WHERE strpos(search_value, lower(%s)) > 0
                    ORDER BY brand LIMIT 500''', (search,))
                metadata_result = [row[0] for row in cursor.fetchall()]
                source_metadata_results[search] = _result_summary(metadata_result)
                if metadata_result != legacy_result:
                    raise AssertionError(f'Live SQL and same-session temporary metadata differ for {search!r}.')
            cursor.execute('SHOW server_version')
            postgres_version = cursor.fetchone()[0]
    old_sql['snapshot_filter_ac_seconds'] = snapshot_ac_seconds
    old_sql['snapshot_filter_ac_result'] = _result_summary(snapshot_ac)
    old_sql['snapshot_empty_result'] = _result_summary(snapshot_empty)

    suffix = secrets.token_hex(4)
    test_database = f'photolab_brand_probe_{suffix}'
    source_parameters = conninfo_to_dict(source_url)
    test_parameters = dict(source_parameters, dbname=test_database)
    test_url = make_conninfo(**test_parameters)
    with psycopg.connect(source_url, autocommit=True, connect_timeout=5) as admin:
        with admin.cursor() as cursor:
            cursor.execute('SELECT 1 FROM pg_database WHERE datname=%s', (test_database,))
            if cursor.fetchone() is not None:
                raise RuntimeError('Refusing to reuse an existing benchmark database.')
            cursor.execute(sql.SQL('CREATE DATABASE {} TEMPLATE template1').format(
                sql.Identifier(test_database)))

    try:
        report = {
            'source_data_mutations': 0,
            'source_test_object': 'session-local temporary table; removed on connection close',
            'live_sql_matches_temp_metadata': True,
            'live_semantics_result_sha256': source_metadata_results,
            'source_metadata_pairs': len(metadata),
            'source_count_sum': sum(int(row[2]) for row in metadata),
            'source_metadata_group_scan_seconds': metadata_scan_seconds,
            'legacy_full_table_sql': old_sql,
            'temporary_database': test_database,
            'environment': {'python': platform.python_version(),
                            'psycopg': psycopg.__version__,
                            'postgresql': postgres_version},
        }
        with psycopg.connect(test_url, connect_timeout=5) as test:
            with test.cursor() as cursor:
                cursor.execute('CREATE EXTENSION pg_trgm')
                cursor.execute('CREATE SCHEMA photolab')
                cursor.execute('''CREATE TABLE photolab.schema_migrations (
                    version varchar(3) PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
                cursor.execute('''CREATE TABLE photolab.photometries (
                    file_id bigint PRIMARY KEY, data jsonb NOT NULL)''')
                fixture = []
                file_id = 1
                edge_values = [
                    'Acme%Systems', 'Acme_Systems', r'Acme\Systems',
                    '  Edge %-Name  ', 'Repeated Trigger Name',
                    'Repeated Trigger Name', None, '', '   ',
                ]
                for value in edge_values:
                    fixture.append((file_id, Jsonb({'manufacturer': value})))
                    file_id += 1
                cursor.executemany('INSERT INTO photolab.photometries VALUES (%s,%s)', fixture)
                migration = Path(__file__).resolve().parents[1] / 'database/migrations/008_manufacturer_search_values.sql'
                migration_started = perf_counter()
                cursor.execute(migration.read_text(encoding='utf-8'))
                cursor.execute("INSERT INTO photolab.schema_migrations(version) VALUES ('008')")
                test.commit()
                migration_seconds = perf_counter() - migration_started

                variant_build = {}
                for variant in ('metadata_pk', 'metadata_btree', 'metadata_gin'):
                    build_started = perf_counter()
                    cursor.execute(sql.SQL('''CREATE TABLE {} (
                        display_name text NOT NULL,
                        search_value text NOT NULL,
                        source_count bigint NOT NULL CHECK (source_count > 0),
                        PRIMARY KEY(display_name, search_value))''').format(sql.Identifier(variant)))
                    cursor.executemany(sql.SQL('INSERT INTO {} VALUES (%s,%s,%s)').format(
                        sql.Identifier(variant)), metadata)
                    variant_build[variant] = perf_counter() - build_started

                cursor.execute('''CREATE TABLE legacy_baseline AS
                    SELECT display_name, search_value FROM metadata_pk''')

                for search, actual_old in (('', snapshot_empty), ('Ac', snapshot_ac)):
                    expected = _legacy_metadata_search(cursor, search)
                    if expected != actual_old:
                        raise AssertionError(f'Copied metadata differs from live legacy SQL for {search!r}.')

                for variant in ('metadata_pk', 'metadata_btree', 'metadata_gin'):
                    index_started = perf_counter()
                    cursor.execute(sql.SQL('''INSERT INTO {} (display_name,search_value,source_count)
                        SELECT trim(data->>'manufacturer'), lower(data->>'manufacturer'), count(*)::bigint
                        FROM photolab.photometries
                        WHERE trim(coalesce(data->>'manufacturer','')) <> ''
                        GROUP BY 1,2
                        ON CONFLICT (display_name,search_value) DO UPDATE
                        SET source_count={}.source_count+EXCLUDED.source_count''').format(
                            sql.Identifier(variant), sql.Identifier(variant)))
                    if variant == 'metadata_btree':
                        cursor.execute('CREATE INDEX metadata_btree_search_idx ON metadata_btree(search_value)')
                    elif variant == 'metadata_gin':
                        cursor.execute('''CREATE INDEX metadata_gin_trgm_idx ON metadata_gin
                                          USING gin(search_value gin_trgm_ops)''')
                    cursor.execute(sql.SQL('ANALYZE {}').format(sql.Identifier(variant)))
                    variant_build[variant] += perf_counter() - index_started

                cursor.execute('''INSERT INTO legacy_baseline
                    SELECT trim(data->>'manufacturer'), lower(data->>'manufacturer')
                    FROM photolab.photometries
                    WHERE trim(coalesce(data->>'manufacturer','')) <> ''
                    ON CONFLICT DO NOTHING''')

                searches = ['', 'Ac', 'ac', 'systems', 'missing-stage4-value', '%', '_', '\\', '%_', ' %-']
                parity = {}
                for search in searches:
                    expected = _legacy_metadata_search(cursor, search)
                    for table, use_like in (('metadata_pk', False), ('metadata_btree', False),
                                            ('metadata_gin', True)):
                        got = _metadata_search(cursor, table, search, use_like=use_like)
                        if got != expected:
                            raise AssertionError(f'Legacy and {table} differ for search={search!r}.')
                    parity[repr(search)] = hashlib.sha256(
                        json.dumps(expected, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
                    ).hexdigest()

                metadata_metrics = {}
                for table in ('metadata_pk', 'metadata_btree', 'metadata_gin'):
                    cursor.execute('SELECT pg_relation_size(%s::regclass), pg_total_relation_size(%s::regclass)',
                                   (table, table))
                    relation_bytes, total_bytes = cursor.fetchone()
                    cold, _ = _timed(lambda: _metadata_search(cursor, table, 'Ac'))
                    warm = [_timed(lambda: _metadata_search(cursor, table, 'Ac'))[0] for _ in range(25)]
                    explain_like = table == 'metadata_gin'
                    if explain_like:
                        cursor.execute(sql.SQL('EXPLAIN (FORMAT JSON) SELECT DISTINCT display_name FROM {} '
                                               'WHERE search_value LIKE (\'%%\' || lower(%s) || \'%%\') ESCAPE E\'\\\\\' '
                                               'ORDER BY display_name LIMIT 500').format(sql.Identifier(table)), ('Ac',))
                    else:
                        cursor.execute(sql.SQL('EXPLAIN (FORMAT JSON) SELECT DISTINCT display_name FROM {} '
                                               'WHERE strpos(search_value, lower(%s))>0 ORDER BY display_name LIMIT 500'
                                               ).format(sql.Identifier(table)), ('Ac',))
                    plan = cursor.fetchone()[0][0]['Plan']
                    plan_nodes = _plan_nodes(plan)
                    metadata_metrics[table] = {
                        'build_seconds': variant_build[table],
                        'first_after_build_seconds': cold,
                        'warm_median_seconds': statistics.median(warm),
                        'warm_p95_seconds': _percentile(warm),
                        'relation_bytes': relation_bytes,
                        'total_bytes_with_indexes': total_bytes,
                        'plan_nodes': plan_nodes,
                        'index_names': [node['index_name'] for node in plan_nodes
                                        if node['index_name'] is not None],
                    }

                # Check trigger accounting for an update, same-value reprocess,
                # duplicate import, delete-to-zero, and missing/blank metadata.
                trigger_probe_id = file_id + 100
                cursor.execute("SELECT file_id FROM photolab.photometries "
                               "WHERE data->>'manufacturer'='Repeated Trigger Name' ORDER BY file_id LIMIT 1")
                duplicate_id = cursor.fetchone()[0]
                cursor.execute('''INSERT INTO photolab.photometries(file_id,data)
                    VALUES (%s,%s) ON CONFLICT (file_id) DO NOTHING''',
                               (duplicate_id, Jsonb({'manufacturer': 'Repeated Trigger Name'})))
                cursor.execute("SELECT source_count FROM photolab.manufacturer_search_values "
                               "WHERE display_name='Repeated Trigger Name'")
                if cursor.fetchone()[0] != 2:
                    raise AssertionError('Duplicate-file reimport changed source_count.')
                cursor.execute('INSERT INTO photolab.photometries VALUES (%s,%s)',
                               (trigger_probe_id, Jsonb({'manufacturer': 'Repeated Trigger Name'})))
                cursor.execute("SELECT source_count FROM photolab.manufacturer_search_values "
                               "WHERE display_name='Repeated Trigger Name'")
                if cursor.fetchone()[0] != 3:
                    raise AssertionError('INSERT did not increment source_count.')
                cursor.execute('UPDATE photolab.photometries SET data=data WHERE file_id=%s', (trigger_probe_id,))
                cursor.execute("SELECT source_count FROM photolab.manufacturer_search_values "
                               "WHERE display_name='Repeated Trigger Name'")
                if cursor.fetchone()[0] != 3:
                    raise AssertionError('No-op reprocessing changed source_count.')
                cursor.execute('UPDATE photolab.photometries SET data=%s WHERE file_id=%s',
                               (Jsonb({'manufacturer': 'Moved Trigger Name'}), trigger_probe_id))
                cursor.execute("SELECT source_count FROM photolab.manufacturer_search_values "
                               "WHERE display_name='Repeated Trigger Name'")
                if cursor.fetchone()[0] != 2:
                    raise AssertionError('UPDATE did not decrement the old value.')
                cursor.execute('DELETE FROM photolab.photometries WHERE file_id=%s', (trigger_probe_id,))
                cursor.execute("SELECT count(*) FROM photolab.manufacturer_search_values "
                               "WHERE display_name='Moved Trigger Name'")
                if cursor.fetchone()[0] != 0:
                    raise AssertionError('DELETE-to-zero did not remove the metadata row.')

                # Measure the exact trigger cost on a controlled 1,000-row batch.
                cursor.execute('''CREATE TABLE photolab.photometries_no_trigger (
                    file_id bigint PRIMARY KEY, data jsonb NOT NULL)''')
                probe_start = file_id + 1000
                write_metrics = {}
                for operation in ('insert', 'update', 'reprocess', 'delete'):
                    timings = {'trigger': None, 'no_trigger': None}
                    for label, relation in (('trigger', 'photometries'),
                                            ('no_trigger', 'photometries_no_trigger')):
                        if operation == 'insert':
                            statement = sql.SQL('''INSERT INTO {} (file_id,data)
                                SELECT %s + n, jsonb_build_object('manufacturer', 'Bench Trigger ' || (n %% 20)::text)
                                FROM generate_series(1,1000) n''').format(sql.Identifier('photolab', relation))
                        elif operation == 'update':
                            statement = sql.SQL('''UPDATE {} SET data=jsonb_build_object('manufacturer',
                                'Bench Updated ' || ((file_id- %s) %% 20)::text) WHERE file_id > %s''').format(
                                    sql.Identifier('photolab', relation))
                        elif operation == 'reprocess':
                            statement = sql.SQL('UPDATE {} SET data=data WHERE file_id > %s').format(
                                sql.Identifier('photolab', relation))
                        else:
                            statement = sql.SQL('DELETE FROM {} WHERE file_id > %s').format(
                                sql.Identifier('photolab', relation))
                        started = perf_counter()
                        if operation == 'insert':
                            cursor.execute(statement, (probe_start,))
                        elif operation == 'update':
                            cursor.execute(statement, (probe_start, probe_start))
                        else:
                            cursor.execute(statement, (probe_start,))
                        timings[label] = perf_counter() - started
                    write_metrics[operation] = timings
                cursor.execute('''WITH source_rows AS (
                    SELECT trim(data->>'manufacturer') AS display_name,
                           lower(data->>'manufacturer') AS search_value, count(*)::bigint AS source_count
                    FROM photolab.photometries WHERE trim(coalesce(data->>'manufacturer',''))<>''
                    GROUP BY 1,2
                ), metadata_rows AS (
                    SELECT display_name, search_value, source_count
                    FROM photolab.manufacturer_search_values
                ), missing AS (
                    SELECT * FROM source_rows EXCEPT SELECT * FROM metadata_rows
                ), extra AS (
                    SELECT * FROM metadata_rows EXCEPT SELECT * FROM source_rows
                )
                SELECT (SELECT count(*) FROM missing)+(SELECT count(*) FROM extra)''')
                consistency_mismatches = cursor.fetchone()[0]
                if consistency_mismatches:
                    raise AssertionError(f'Consistency check found {consistency_mismatches} mismatches.')

                rollback = Path(__file__).resolve().parents[1] / 'database/rollback/008_manufacturer_search_values.sql'
                test.commit()
                cursor.execute(rollback.read_text(encoding='utf-8'))
                cursor.execute('''SELECT to_regclass('photolab.manufacturer_search_values'),
                    to_regprocedure('photolab.maintain_manufacturer_search_values()'),
                    (SELECT count(*) FROM photolab.schema_migrations WHERE version='008')''')
                rollback_state = cursor.fetchone()
                rollback_passed = rollback_state == (None, None, 0)
                if not rollback_passed:
                    raise AssertionError('Rollback did not remove the table, trigger function, and version marker.')

                report.update({
                    'migration_backfill_fixture_seconds': migration_seconds,
                    'migration_fixture_rows': len(fixture),
                    'metadata_query_result_sha256_by_search': parity,
                    'table_variants': metadata_metrics,
                    'update_overhead_seconds_per_1000_rows': write_metrics,
                    'trigger_operations_passed': ['INSERT', 'UPDATE', 'DELETE-to-zero',
                                                  'duplicate-import', 'same-value-reprocess',
                                                  'blank-and-missing-manufacturer'],
                    'consistency_mismatches': consistency_mismatches,
                    'rollback_passed': rollback_passed,
                    'temporary_extension': 'pg_trgm (test database only)',
                })
                test.commit()

        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        print(json.dumps(report, indent=2, ensure_ascii=False))
    finally:
        with psycopg.connect(source_url, autocommit=True, connect_timeout=5) as admin:
            with admin.cursor() as cursor:
                cursor.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(test_database)))


if __name__ == '__main__':
    main()
