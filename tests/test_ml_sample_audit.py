import numpy as np
import pytest

from photolab.ml_sample_audit import summarize


def test_audit_reports_cross_split_neighbours_and_metadata():
    arrays = {
        "file_ids": np.array([1, 2, 3]),
        "training_ids": np.array([1, 2]),
        "validation_ids": np.array([3]),
        "vectors": np.array([[0, 0], [1, 1], [0, 0.001]], dtype=np.float32),
    }
    rows = [(1, "IES", "valid", "Maker", "A"),
            (2, "LDT", "valid", None, None),
            (3, "IES", "valid with limitations", "Maker", "A")]
    report = summarize(arrays, rows)
    assert report["sample"]["all"]["format"] == {"IES": 2, "LDT": 1}
    assert report["same_manufacturer_and_catalogue_number_across_split"] == 1
    assert report["closest_cross_split_pairs"][0]["training_file_id"] == 1


def test_audit_rejects_missing_database_rows():
    arrays = {"file_ids": np.array([1]), "training_ids": np.array([1]),
              "validation_ids": np.array([]), "vectors": np.zeros((1, 2))}
    with pytest.raises(ValueError, match="metadata"):
        summarize(arrays, [])
