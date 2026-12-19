from collections import OrderedDict

from photolab.ui_cache import session_table_payload


def test_table_payload_reuses_frame_and_csv_within_one_session():
    state = {}
    calls = []

    def rows():
        calls.append(1)
        return [{'name': 'oprawa', 'score': 0.25}]

    frame, csv = session_table_payload(state, 'tables', ('revision-a',), rows)
    reused_frame, reused_csv = session_table_payload(state, 'tables', ('revision-a',), rows)

    assert reused_frame is frame
    assert reused_csv == csv
    assert calls == [1]
    assert csv.startswith(b'\xef\xbb\xbf')
    assert 'oprawa'.encode('utf-8') in csv


def test_table_payload_invalidates_by_key_and_is_session_isolated():
    first, second = {}, {}
    first_frame, _ = session_table_payload(first, 'tables', 'v1', lambda: [{'value': 1}])
    second_frame, _ = session_table_payload(second, 'tables', 'v1', lambda: [{'value': 2}])
    updated_frame, _ = session_table_payload(first, 'tables', 'v2', lambda: [{'value': 3}])

    assert first_frame.iloc[0, 0] == 1
    assert second_frame.iloc[0, 0] == 2
    assert updated_frame.iloc[0, 0] == 3


def test_table_payload_is_bounded_and_lru():
    cache = OrderedDict()
    for value in range(3):
        session_table_payload({'tables': cache}, 'tables', value,
                              lambda value=value: [{'value': value}], maxsize=2)
    assert list(cache) == [1, 2]
