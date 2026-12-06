from photolab.ml_population_compare import _representatives, _summary


def test_population_summary_deduplicates_shape_and_normalizes_manufacturer():
    rows = [(1, "a", "IES", "valid", " Maker "),
            (2, "a", "IES", "valid", "Maker"),
            (3, "b", "LDT", "valid with limitations", "maker"),
            (4, "c", "IES", "valid", None)]
    unique = _representatives(rows)
    assert [row[0] for row in unique] == [1, 3, 4]
    summary = _summary(unique)
    assert summary["shapes"] == 3
    assert summary["manufacturer_counts"] == {"maker": 2}
    assert summary["format"] == {"IES": 2, "LDT": 1}
