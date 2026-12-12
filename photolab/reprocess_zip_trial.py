"""Reprocess original ZIP members without extracting files; dry-run by default."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack, nullcontext
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
from zipfile import ZipFile, BadZipFile

import psycopg

from .database import database_url
from .reprocess import PROCESSING_VERSION, fetch_page, fetch_reverse_page, prepare_content, publish_record
from .bulk import MAX_FILE_BYTES, MAX_TOTAL_BYTES, MAX_FILES, validate_name


def resolve_archive(root: Path, description: str) -> Path | None:
    relative = description.rsplit(' / ', 1)[-1]
    path = (root / relative).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return None
    if path.suffix.lower() != '.zip' or not path.is_file():
        return None
    return path


def prepare_group(task):
    path, rows = task
    results = []
    try:
        if Path(path).stat().st_size > MAX_TOTAL_BYTES:
            raise ValueError('ZIP exceeds the 100 MB limit.')
        with ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_FILES or sum(info.file_size for info in infos) > MAX_TOTAL_BYTES:
                raise ValueError('ZIP exceeds entry or expanded size limit.')
            entries = defaultdict(list)
            for info in infos:
                entries[info.filename].append(info)
            for record, member in rows:
                try:
                    choices = entries[member]
                    if len(choices) != 1:
                        raise ValueError('ZIP member missing or duplicated.')
                    info = choices[0]
                    validate_name(info.orig_filename)
                    validate_name(info.filename)
                    if info.is_dir() or stat.S_ISLNK(info.external_attr >> 16) or info.flag_bits & 1:
                        raise ValueError('Unsupported encrypted, directory or symbolic-link member.')
                    if info.file_size > MAX_FILE_BYTES or info.file_size > max(info.compress_size, 1) * 200:
                        raise ValueError('ZIP member exceeds size or compression ratio limit.')
                    with archive.open(info) as stream:
                        content = stream.read(MAX_FILE_BYTES + 1)
                    if len(content) != record['size_bytes'] or sha256(content).hexdigest() != record['sha256']:
                        raise ValueError('Source integrity check failed (SHA-256 or size mismatch).')
                    result = prepare_content(record, content)
                    results.append((record, result))
                except (OSError, ValueError, KeyError, RuntimeError, BadZipFile) as error:
                    results.append((record, {'error': str(error)}))
    except (OSError, ValueError, RuntimeError, BadZipFile) as error:
        results.extend((record, {'error': str(error)}) for record, _ in rows)
    return results


def archive_links(connection, ids):
    rows = connection.execute('''SELECT a.photometry_file_id, a.original_filename, b.source_description
        FROM photolab.zip_bundle_assets a
        JOIN photolab.zip_product_bundles z ON z.id=a.bundle_id
        JOIN photolab.import_batches b ON b.id=z.import_batch_id
        WHERE a.photometry_file_id = ANY(%s) ORDER BY a.photometry_file_id, b.id DESC''', (ids,))
    result = defaultdict(list)
    for file_id, member, description in rows:
        if description:
            result[file_id].append((member, description))
    # Older or partially imported archives may have aliases but no ZIP asset
    # association.  Their source bytes still have to match the stored SHA-256.
    rows = connection.execute('''SELECT a.file_id, a.original_filename, b.source_description
        FROM photolab.file_aliases a JOIN photolab.import_batches b ON b.id=a.import_batch_id
        WHERE a.file_id = ANY(%s) ORDER BY a.file_id, b.id DESC''', (ids,))
    for file_id, member, description in rows:
        if description:
            result[file_id].append((member, description))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--zip-root', type=Path, required=True)
    parser.add_argument('--end-id', type=int, required=True)
    parser.add_argument('--start-after', type=int, default=0)
    parser.add_argument('--limit', type=int, default=1000)
    parser.add_argument('--batch-size', type=int, default=256)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--apply', action='store_true', help='Publish verified results; default is dry-run.')
    parser.add_argument('--reverse', action='store_true', help='Read IDs in descending order within the same bounds.')
    args = parser.parse_args()
    root = args.zip_root.resolve()
    if not root.is_dir() or args.start_after < 0 or args.end_id <= args.start_after:
        parser.error('Invalid ZIP directory or ID range.')
    if not 1 <= args.limit <= 10_000_000 or not 1 <= args.batch_size <= 1000 or not 1 <= args.workers <= 20:
        parser.error('Invalid limit, batch size or worker count.')
    for key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
        os.environ[key] = '1'
    count, last_id, totals = 0, args.end_id + 1 if args.reverse else args.start_after, Counter()
    url = database_url()
    with ExitStack() as stack:
        output = stack.enter_context(args.report.open('x', encoding='utf-8'))
        connection = stack.enter_context(psycopg.connect(url, autocommit=True, connect_timeout=10,
                                         options='-c default_transaction_read_only=on'))
        writer = None
        if args.apply:
            writer = stack.enter_context(psycopg.connect(url, autocommit=True, connect_timeout=10))
            if writer.execute("SELECT to_regclass('photolab.reprocessing_history')").fetchone()[0] is None:
                raise RuntimeError('Apply schema migration 007 before using --apply.')
        pool = stack.enter_context(ProcessPoolExecutor(max_workers=args.workers))
        while count < args.limit:
            page_size = min(args.batch_size, args.limit - count)
            records = (fetch_reverse_page(connection, last_id, args.start_after, page_size)
                       if args.reverse else fetch_page(connection, last_id, args.end_id, page_size))
            if not records:
                break
            links = archive_links(connection, [r['id'] for r in records])
            groups, results = defaultdict(list), []
            for record in records:
                for member, description in links[record['id']]:
                    path = resolve_archive(root, description)
                    if path:
                        groups[str(path)].append((record, member))
                        break
                else:
                    results.append((record, {'error': 'No matching ZIP archive was found in the linked import batches.'}))
            for group in pool.map(prepare_group, groups.items()):
                results.extend(group)
            by_id = {record['id']: (record, result) for record, result in results}
            entries = []
            # One durable commit per bounded page; publish_record uses a savepoint
            # so an individual database error cannot leave a partial record.
            with (writer.transaction() if writer is not None else nullcontext()):
                for original in records:
                    record, result = by_id[original['id']]
                    entry = {'file_id': record['id'], 'sha256': record['sha256'], 'processing_version': PROCESSING_VERSION}
                    if 'error' in result:
                        entry.update(status='error', error=result['error'])
                    else:
                        entry.update(status='dry_run', old_to_cd=record['data'].get('to_cd'),
                            new_to_cd=result['data'].get('to_cd'), old_quality=record['status'],
                            new_quality=result['quality']['status'], photometry_changed=record['data'] != result['data'],
                            comparison_ready=result['quality']['comparison_ready'], issues=result['quality']['issues'])
                        if writer is not None:
                            try:
                                entry['status'] = publish_record(writer, record, result)
                            except psycopg.Error as error:
                                entry.update(status='database_error', error=str(error))
                    entries.append((entry['status'], json.dumps(entry, ensure_ascii=False, allow_nan=False)))
            for status, serialized in entries:
                output.write(serialized + '\n')
                totals[status] += 1
                count += 1
            output.flush()
            last_id = records[-1]['id']
            if count % 4096 == 0:
                print(f'processed={count} last_id={last_id} statuses={dict(totals)}', flush=True)
    print(f'processed={count} last_id={last_id} statuses={dict(totals)} report={args.report}', flush=True)
    if totals['error'] or totals['database_error'] or totals['changed_concurrently']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
