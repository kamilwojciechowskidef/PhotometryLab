from contextlib import nullcontext

import pytest

from photolab.demo import make_ies
from photolab.analysis import compare_many
from photolab.indexing import candidate_file_ids, rank_catalogue
from photolab.parsers import load_photometry


class CandidateCursor:
    def __init__(self, rows):
        self.rows = rows
        self.statement = None
        self.parameters = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, statement, parameters):
        self.statement = statement
        self.parameters = parameters

    def fetchall(self):
        return self.rows


class CandidateConnection:
    def __init__(self, cursor):
        self.cursor_value = cursor

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return self.cursor_value


def test_candidate_lookup_uses_all_lsh_buckets_as_parameters(monkeypatch):
    cursor = CandidateCursor([(7,), (11,)])
    monkeypatch.setattr("photolab.indexing.psycopg.connect", lambda *args, **kwargs: CandidateConnection(cursor))
    reference = load_photometry("reference.ies", make_ies("Test", "oval"))
    feature, ids = candidate_file_ids("unused", reference, max_candidates=123)
    assert ids == [7, 11]
    assert cursor.parameters[0].startswith("shape-v2-")
    assert cursor.parameters[1:9] == feature.buckets
    assert cursor.parameters[9:11] == (None, None)
    assert cursor.parameters[11:19] == feature.buckets
    assert cursor.parameters[-1] == 123
    assert "bucket_0 = %s" in cursor.statement
    assert "ORDER BY" in cursor.statement


def test_candidate_lookup_excludes_reference_hash_before_limit(monkeypatch):
    cursor = CandidateCursor([])
    monkeypatch.setattr("photolab.indexing.psycopg.connect", lambda *args, **kwargs: CandidateConnection(cursor))
    reference = load_photometry("reference.ies", make_ies("Test", "oval"))
    candidate_file_ids("unused", reference, reference_sha256="abc")
    assert cursor.parameters[9:11] == ("abc", "abc")
    assert cursor.statement.index("sha256 = %s") < cursor.statement.index("LIMIT %s")


def test_candidate_lookup_rejects_unbounded_request():
    reference = load_photometry("reference.ies", make_ies("Test", "oval"))
    with pytest.raises(ValueError, match="20,000"):
        candidate_file_ids("unused", reference, max_candidates=20_001)


def test_unique_candidate_lookup_removes_reference_and_duplicate_shapes(monkeypatch):
    reference = load_photometry("reference.ies", make_ies("Test", "oval"))
    from photolab.features import build_feature
    digest = build_feature(reference).digest
    cursor = CandidateCursor([(1, digest), (2, "same"), (3, "same"),
                              (4, "other"), (5, "last")])
    monkeypatch.setattr("photolab.indexing.psycopg.connect", lambda *args, **kwargs: CandidateConnection(cursor))
    _, ids = candidate_file_ids("unused", reference, max_candidates=2, unique_shapes=True,
                                reference_sha256="reference-sha")
    assert ids == [2, 4]
    assert cursor.parameters[9:11] == ("reference-sha", "reference-sha")
    assert cursor.parameters[-1] == 20
    assert "feature_digest" in cursor.statement


def test_unique_candidate_lookup_retries_deep_duplicate_window(monkeypatch):
    reference = load_photometry("reference.ies", make_ies("Test", "oval"))

    class GrowingCursor(CandidateCursor):
        def __init__(self):
            super().__init__([])
            self.limits = []

        def execute(self, statement, parameters):
            super().execute(statement, parameters)
            self.limits.append(parameters[-1])

        def fetchall(self):
            if self.parameters[-1] == 20:
                return [(i, "repeated") for i in range(20)]
            return [(1, "repeated"), (2, "distinct")]

    cursor = GrowingCursor()
    monkeypatch.setattr("photolab.indexing.psycopg.connect", lambda *args, **kwargs: CandidateConnection(cursor))
    _, ids = candidate_file_ids("unused", reference, max_candidates=2, unique_shapes=True)
    assert ids == [1, 2]
    assert cursor.limits == [20, 20000]


def test_exact_ranking_keeps_same_filename_when_records_differ(monkeypatch):
    reference = load_photometry("same.ies", make_ies("Reference", "narrow"))
    candidate = load_photometry("same.ies", make_ies("Candidate", "wide"))
    monkeypatch.setattr("photolab.indexing.candidate_file_ids", lambda *args, **kwargs: (None, [44]))
    monkeypatch.setattr("photolab.indexing.load_stored_photometries", lambda *args: {44: candidate})
    result = rank_catalogue("unused", reference, result_limit=10)
    assert result.candidates_examined == 1
    assert result.results[0][0] == 44
    assert result.results[0][1].catalogue_number == 'Candidate'


def test_rank_catalogue_rejects_partial_candidate_reads(monkeypatch):
    from photolab.database import DatabaseError

    reference = load_photometry("ref.ies", make_ies("Ref", "narrow"))
    monkeypatch.setattr("photolab.indexing.candidate_file_ids", lambda *a, **k: (None, [14, 23]))
    monkeypatch.setattr("photolab.indexing.load_stored_photometries", lambda *a: {14: reference})
    with pytest.raises(DatabaseError, match="incomplete"):
        rank_catalogue("unused", reference)


def test_rank_catalogue_uses_optional_numeric_index(monkeypatch):
    reference = load_photometry("reference.ies", make_ies("Maker", "oval"))
    score = compare_many(reference, [reference])[0]
    monkeypatch.setattr("photolab.indexing.candidate_file_ids",
                        lambda *args, **kwargs: (None, [17]))
    class Numeric:
        def rank(self, url, reference, ids, *, allow_rotation):
            assert ids == [17] and allow_rotation
            return [(17, score)]
    monkeypatch.setattr("photolab.indexing.load_stored_photometries",
                        lambda *args: pytest.fail("numeric path should avoid JSONB loading"))
    result = rank_catalogue("unused", reference, numeric_index=Numeric())
    assert result.candidates_examined == 1
    assert result.results == [(17, score)]


def test_rank_catalogue_falls_back_to_jsonb_on_partial_numeric_index(monkeypatch):
    reference = load_photometry("reference.ies", make_ies("Maker", "oval"))
    candidate = load_photometry("candidate.ies", make_ies("Maker", "narrow"))
    monkeypatch.setattr("photolab.indexing.candidate_file_ids",
                        lambda *args, **kwargs: (None, [17]))
    monkeypatch.setattr("photolab.indexing.load_stored_photometries",
                        lambda *args: {17: candidate})
    class Partial:
        def rank(self, *args, **kwargs):
            return None
    result = rank_catalogue("unused", reference, numeric_index=Partial())
    assert result.candidates_examined == 1
    assert result.results[0][0] == 17
