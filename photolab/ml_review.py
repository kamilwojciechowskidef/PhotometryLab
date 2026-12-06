"""Local, append-safe review storage for the pilot comparison pairs."""

from __future__ import annotations

import csv
import os
from pathlib import Path
import tempfile


PAIR_COLUMNS = ("query_file_id", "candidate_file_id", "query_feature_digest",
                "candidate_feature_digest")
REVIEW_COLUMNS = (*PAIR_COLUMNS, "human_shape_rating", "review_notes")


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
