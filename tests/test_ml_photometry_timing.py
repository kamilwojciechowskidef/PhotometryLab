import numpy as np
import pytest

from photolab.ml_photometry_timing import run


def test_timing_rejects_nonvalidation_query_before_database_access(tmp_path, monkeypatch):
    monkeypatch.setattr('photolab.ml_photometry_timing.read_query_file', lambda *_: [42])
    monkeypatch.setattr('photolab.ml_photometry_timing.load_inputs',
                        lambda *_: ([], {'validation_ids': np.array([43])}, {}))
    with pytest.raises(ValueError, match='validation'):
        run(None, None, None, None, None, None, None, tmp_path/'sample', tmp_path/'out')
    assert not (tmp_path/'out').exists()
