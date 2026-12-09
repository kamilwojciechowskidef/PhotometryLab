import pytest

from photolab.ml_full_photometry_pilot import run


def test_full_photometry_pilot_rejects_unbounded_batches_before_database(tmp_path, monkeypatch):
    monkeypatch.setattr('photolab.ml_full_photometry_pilot.read_query_file', lambda *_: [42])
    with pytest.raises(ValueError, match='bounds'):
        run(None, None, None, None, None, None, None, tmp_path/'sample', tmp_path/'out', batch_size=1001)
    assert not (tmp_path/'out').exists()
