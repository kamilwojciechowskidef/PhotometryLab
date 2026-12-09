"""Local, append-safe review storage for the pilot comparison pairs."""

from __future__ import annotations

import csv
import os
from pathlib import Path
import re
import tempfile


PAIR_COLUMNS = ("query_file_id", "candidate_file_id", "query_feature_digest",
                "candidate_feature_digest")
REVIEW_COLUMNS = (*PAIR_COLUMNS, "human_shape_rating", "review_notes")


def expert_review_path(directory: Path, reviewer: str) -> Path:
    """Use separate, safe directories for independent assessors."""
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,32}', reviewer or ''):
        raise ValueError('Identyfikator oceniającego: 1–32 litery ASCII, cyfry, _ lub -.')
    return directory / f'ratings_{reviewer.lower()}'


def latest_expert_review_path(directory: Path, reviewer: str) -> Path:
    profile = expert_review_path(directory, reviewer)
    versions = sorted(p for p in profile.glob('v[0-9][0-9][0-9][0-9][0-9][0-9].csv') if p.is_file())
    return versions[-1] if versions else profile/'v000000.csv'


def save_expert_review(directory: Path, reviewer: str, pairs, row, rating: int, notes: str) -> Path:
    """Publish an immutable complete ratings snapshot, refusing concurrent overwrite."""
    profile = expert_review_path(directory, reviewer)
    profile.mkdir(parents=True, exist_ok=True)
    previous = latest_expert_review_path(directory, reviewer)
    sequence = int(previous.stem[1:]) + 1
    if sequence > 999999:
        raise ValueError('Wyczerpano numerację wersji ocen.')
    target = profile / f'v{sequence:06d}.csv'
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=profile, prefix='.pending_', suffix='.csv', delete=False) as handle:
            temporary = Path(handle.name)
            if previous.exists(): handle.write(previous.read_bytes())
        if not previous.exists(): temporary.unlink()
        save_review(temporary, pairs, row, rating, notes)
        # Hard-link publication is atomic and never replaces an existing version.
        os.link(temporary, target)
        return target
    finally:
        if temporary is not None and temporary.exists(): temporary.unlink()


def load_verified_pair(connection, file_ids, snapshot):
    """Reject changed photometry or features before displaying an expert pair."""
    from .ml_snapshot import read_records
    from .ml_candidate_policy import product_key
    from .ml_groups import load_product_keys
    from .storage import photometry_from_data
    current = read_records(connection, file_ids)
    current_keys = load_product_keys(connection, file_ids)
    result = {}
    for file_id, key in zip(file_ids, current_keys):
        saved = snapshot['records'].get(str(file_id))
        now = current.get(file_id)
        if saved is None or now is None or any(saved.get(field) != now.get(field) for field in
            ('sha256', 'quality_status', 'photometry_schema_version', 'photometry_application_version',
             'photometry_sha256', 'feature_version', 'feature_digest', 'feature_vector_sha256')):
            raise ValueError('Fotometria lub cechy pary zmieniły się względem zamrożonej migawki.')
        frozen_key = snapshot.get('product_keys', {}).get(str(file_id))
        if (frozen_key is None or
                tuple(frozen_key) != product_key({'manufacturer': key[0], 'catalogue_number': key[1]})):
            raise ValueError('Metadane produktu zmieniły się względem zamrożonej migawki.')
        result[file_id] = photometry_from_data(now['photometry'])
    return result


def load_pairs(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not set(PAIR_COLUMNS).issubset(reader.fieldnames or []):
            raise ValueError("Plik par nie zawiera wymaganych identyfikatorów.")
        rows = list(reader)
    keys = [pair_key(row) for row in rows]
    if not rows or len(keys) != len(set(keys)):
        raise ValueError("Plik par jest pusty lub zawiera powtórzone pary.")
    return rows


def pair_key(row: dict[str, str]) -> tuple[str, str]:
    return row["query_file_id"], row["candidate_file_id"]


def load_reviews(path: Path, pairs: list[dict[str, str]]) -> dict[tuple[str, str], dict[str, str]]:
    if not path.exists():
        return {}
    allowed = {pair_key(row): row for row in pairs}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not set(REVIEW_COLUMNS).issubset(reader.fieldnames or []):
            raise ValueError("Plik ocen ma niezgodną strukturę.")
        rows = list(reader)
    reviews = {}
    for row in rows:
        key = pair_key(row)
        if key not in allowed or key in reviews:
            raise ValueError("Plik ocen zawiera obcą lub powtórzoną parę.")
        if any(row[column] != allowed[key][column] for column in PAIR_COLUMNS):
            raise ValueError("Identyfikatory kształtu w pliku ocen nie pasują do próbki.")
        if row["human_shape_rating"] not in ("0", "1", "2", "3"):
            raise ValueError("Plik ocen zawiera ocenę spoza skali 0–3.")
        reviews[key] = row
    return reviews


def save_review(path: Path, pairs: list[dict[str, str]], row: dict[str, str],
                rating: int, notes: str) -> None:
    """Atomically replace only the requested review, preserving other ratings."""
    if rating not in range(4):
        raise ValueError("Ocena musi należeć do skali 0–3.")
    allowed = {pair_key(item): item for item in pairs}
    key = pair_key(row)
    if key not in allowed or any(row[column] != allowed[key][column] for column in PAIR_COLUMNS):
        raise ValueError("Para nie należy do aktualnej próbki.")
    reviews = load_reviews(path, pairs)
    reviews[key] = {**{column: row[column] for column in PAIR_COLUMNS},
                    "human_shape_rating": str(rating), "review_notes": notes.strip()}
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8-sig", newline="",
                                         dir=path.parent, prefix=".review_", suffix=".csv",
                                         delete=False) as handle:
            temporary = Path(handle.name)
            writer = csv.DictWriter(handle, fieldnames=REVIEW_COLUMNS)
            writer.writeheader()
            for item in pairs:
                if pair_key(item) in reviews:
                    writer.writerow(reviews[pair_key(item)])
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
