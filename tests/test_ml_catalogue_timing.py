import pytest

from photolab.demo import make_ies
from photolab.ml_catalogue_timing import measure_query
from photolab.parsers import load_photometry


def test_timing_pipeline_loads_and_ranks_requested_candidates(monkeypatch):
    reference = load_photometry("query.ies", make_ies("Query", "narrow"))
    near = load_photometry("near.ies", make_ies("Near", "narrow_similar"))
    far = load_photometry("far.ies", make_ies("Far", "wide"))
    seen = []

    def load(_url, ids):
        seen.append(ids)
        return {key: {1: reference, 2: near, 3: far}[key] for key in ids}

    monkeypatch.setattr("photolab.ml_catalogue_timing.load_stored_photometries", load)
    monkeypatch.setattr("photolab.ml_catalogue_timing.candidate_file_ids",
                        lambda _url, _item, **kwargs: (None, [2, 3]))
    result = measure_query("unused", 1, candidates=2, result_limit=1)
    assert seen == [[1], [2, 3]]
    assert result["loaded_photometries"] == 2
    assert result["result_count"] == 1
    assert result["total_seconds"] >= result["rerank_seconds"] >= 0
    with pytest.raises(ValueError):
        measure_query("unused", 1, candidates=1, result_limit=2)
