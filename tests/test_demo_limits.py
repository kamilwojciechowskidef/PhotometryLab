from concurrent.futures import ThreadPoolExecutor
import pytest
from photolab.demo_limits import search_slot, validate_upload_sizes


def test_upload_limits_match_parser_and_reject_large_batches():
    validate_upload_sizes([5_000_000] * 5)
    with pytest.raises(ValueError):
        validate_upload_sizes([1] * 6)
    with pytest.raises(ValueError):
        validate_upload_sizes([5_000_001])


def test_search_slot_rejects_another_session_and_releases_after_failure():
    def try_search():
        with search_slot():
            return True
    with pytest.raises(RuntimeError):
        with search_slot():
            with ThreadPoolExecutor(max_workers=1) as pool:
                with pytest.raises(ValueError, match='busy'):
                    pool.submit(try_search).result()
            raise RuntimeError('simulated search failure')
    assert try_search()
    with search_slot():
        with search_slot(False):
            pass
