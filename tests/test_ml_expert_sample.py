import pytest

from photolab.ml_expert_sample import choose_orders


def test_method_union_and_controls_are_unique_and_counted():
    chosen = []
    def add(position, source):
        if int(position) in [p for p, _ in chosen]: return False
        chosen.append((int(position), source)); return True
    choose_orders(list(range(100)), list(range(100)), list(range(100)), add)
    assert len(chosen) == 10
    assert len({p for p, _ in chosen}) == 10
    assert sum(source.startswith('control_') for _, source in chosen) == 4


def test_selection_fails_closed_when_no_group_is_eligible():
    with pytest.raises(ValueError, match='Insufficient'):
        choose_orders(list(range(20)), [], [], lambda *_: False)
