"""Read-only catalogue-page EXPLAIN and alternating SQL A/B; never runs DDL."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import psycopg
from psycopg.conninfo import make_conninfo
from photolab.database import database_url

BRANDS = ('Gotham Architectural Lighting',
          'COOPER LIGHTING SOLUTIONS - STREETWORKS (FORMERLY EATON)',
          'XAL', 'TRILUX', 'Soraa Inc.')
PREDICATE = "lower(trim(coalesce(p.data->>'manufacturer', ''))) = lower(%s)"
COLUMNS = """p.file_id, p.data->>'filename', p.data->>'manufacturer',
    p.data->>'luminaire', p.data->>'format', f.sha256, p.data->>'catalogue_number'"""


def queries():
    original = f"""SELECT {COLUMNS} FROM photolab.photometries p
        JOIN photolab.photometry_files f ON f.id=p.file_id
        WHERE {PREDICATE} ORDER BY p.file_id LIMIT %s OFFSET %s"""
    ids_first = f"""WITH page_ids AS MATERIALIZED (
        SELECT p.file_id FROM photolab.photometries p WHERE {PREDICATE}
        ORDER BY p.file_id LIMIT %s OFFSET %s)
        SELECT {COLUMNS} FROM page_ids page
        JOIN photolab.photometries p ON p.file_id=page.file_id
        JOIN photolab.photometry_files f ON f.id=p.file_id ORDER BY p.file_id"""
    return {'original': original, 'ids_first': ids_first,
            'heap_top_n': original.replace('ORDER BY p.file_id', 'ORDER BY (p.file_id + 0)')}


def plan_nodes(plan):
    yield {key: value for key, value in plan.items() if key != 'Plans'}
    for child in plan.get('Plans', []):
        yield from plan_nodes(child)


def digest(rows):
    return hashlib.sha256(json.dumps(rows, ensure_ascii=True, separators=(',', ':')).encode()).hexdigest()


def run(args):
    url = args.url_file.read_text(encoding='utf-8-sig').strip() if args.url_file else database_url(args.env_file)
    if args.host:
        url = make_conninfo(url, host=args.host)
    report = {'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'database_module_sha256': hashlib.sha256((ROOT/'photolab/database.py').read_bytes()).hexdigest(),
              'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'plans': [], 'ab': [], 'sql': queries(),
              'note': 'No cache flush. EXPLAIN has instrumentation overhead; A/B uses plain SELECT. No DDL.'}

    def save():
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, default=str), encoding='utf-8')

    # Each statement is a fresh read-only transaction. No planner/settings changes.
    with psycopg.connect(url, connect_timeout=5, autocommit=True,
                         options=f'-c default_transaction_read_only=on -c statement_timeout={args.timeout_ms}') as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(),current_user,version(),current_setting('transaction_read_only'),current_setting('track_io_timing'),row_security_active('photolab.photometry_files')")
            report['environment'] = cursor.fetchone()
            assert report['environment'][3] == 'on'
            # Moving LIMIT before JOIN needs a validated FK and unrestricted files.
            cursor.execute("SELECT convalidated FROM pg_constraint WHERE conrelid='photolab.photometries'::regclass AND conname='photometries_file_id_fkey'")
            assert cursor.fetchone() == (True,) and report['environment'][5] is False
            statements = queries()
            for brand in args.manufacturer or BRANDS:
                cursor.execute("SELECT coalesce(sum(source_count),0) FROM photolab.manufacturer_search_values WHERE lower(display_name)=lower(%s)", (brand.strip(),))
                count = int(cursor.fetchone()[0])
                for variant in (statements if brand in BRANDS[:2] else ('original',)):
                    started = perf_counter()
                    try:
                        cursor.execute('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) ' + statements[variant],
                                       (brand.strip(), 50, 0))
                        plan = cursor.fetchone()[0][0]
                        entry = {'brand': brand, 'count': count, 'variant': variant,
                                 'wall_s': perf_counter()-started, 'plan': plan,
                                 'nodes': list(plan_nodes(plan['Plan']))}
                        report['plans'].append(entry)
                        print(json.dumps({'brand': brand, 'variant': variant,
                                          'execution_ms': plan['Execution Time']}), flush=True)
                    except psycopg.errors.QueryCanceled:
                        report['plans'].append({'brand': brand, 'variant': variant, 'timeout_ms': args.timeout_ms})
                        print(json.dumps({'brand': brand, 'variant': variant, 'timeout_ms': args.timeout_ms}), flush=True)
                    save()
            # Alternate and reverse order; compare every returned field, not IDs only.
            for brand in BRANDS[:2]:
                reference = None
                failed = set()
                for iteration in range(args.iterations):
                    order = list(statements)
                    if iteration % 2:
                        order.reverse()
                    for variant in order:
                        if variant in failed:
                            continue
                        started = perf_counter()
                        try:
                            cursor.execute(statements[variant], (brand.strip(), 50, 0))
                            rows = cursor.fetchall()
                            elapsed = perf_counter()-started
                            if reference is None:
                                reference = rows
                            assert rows == reference, 'Catalogue rows/order changed'
                            report['ab'].append({'brand': brand, 'variant': variant,
                                                 'iteration': iteration, 'seconds': elapsed,
                                                 'rows': len(rows), 'sha256': digest(rows)})
                            print(json.dumps({'ab': brand, 'variant': variant, 'seconds': elapsed}), flush=True)
                        except psycopg.errors.QueryCanceled:
                            failed.add(variant)
                            report['ab'].append({'brand': brand, 'variant': variant, 'timeout_ms': args.timeout_ms})
                        save()
    report['summary'] = []
    for brand in BRANDS[:2]:
        for variant in queries():
            samples = [r['seconds'] for r in report['ab'] if r['brand'] == brand and r['variant'] == variant and 'seconds' in r]
            if samples:
                report['summary'].append({'brand': brand, 'variant': variant, 'n': len(samples),
                                           'median_s': statistics.median(samples), 'max_s': max(samples)})
    save()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url-file', type=Path, help='Private connection URL file; never printed')
    parser.add_argument('--env-file', default='.env')
    parser.add_argument('--host', help='Connection host override, e.g. native localhost instead of Docker DNS')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--manufacturer', action='append')
    parser.add_argument('--iterations', type=int, default=3)
    parser.add_argument('--timeout-ms', type=int, default=90000)
    run(parser.parse_args())
