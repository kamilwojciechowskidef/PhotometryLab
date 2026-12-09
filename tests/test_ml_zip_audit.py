from photolab.ml_zip_audit import choose_ids


def test_sample_includes_changed_and_distributed_without_duplicates():
    rows = [{'file_id': n} for n in range(1, 21)]
    changed, distributed = choose_ids(rows, {2, 4, 6, 22}, 2, 5)
    assert changed == [2, 4]
    assert len(distributed) == 5
    assert len(set(changed + distributed)) == 7
    assert distributed[0] == 1 and distributed[-1] == 20
